"""Load the fantasy league (teams, rosters, schedule, standings) from ESPN.

`fetch_league()` talks to ESPN via the `espn-api` package; `league_from_espn()` is the pure
conversion into our platform-agnostic `League`, unit-tested with fake ESPN objects.

Private leagues need the `espn_s2` and `SWID` cookies from a logged-in browser (see README).
"""

import re
import time

import pandas as pd

from ffproj.config import Settings, get_settings
from ffproj.simulate.league import League, Matchup, Team

# ESPN lineup-slot label -> our slot name. Bench / IR slots are ignored.
ESPN_SLOT_MAP = {
    "QB": "QB", "RB": "RB", "WR": "WR", "TE": "TE",
    "RB/WR/TE": "FLEX", "RB/WR": "WRRB_FLEX", "WR/TE": "REC_FLEX", "OP": "SUPER_FLEX",
    "K": "K", "D/ST": "DEF",
}
UNAVAILABLE_STATUSES = {"OUT", "INJURY_RESERVE", "SUSPENSION"}


def _norm_name(name: str) -> str:
    """'Amon-Ra St. Brown Jr.' -> 'amonrastbrown' for fallback name matching."""
    name = re.sub(r"\b(jr|sr|ii|iii|iv|v)\b\.?", "", name.lower())
    return re.sub(r"[^a-z]", "", name)


def build_id_map(players: pd.DataFrame) -> tuple[dict, dict]:
    """(espn_id -> gsis_id, (normalized name, position) -> gsis_id) from the players table."""
    by_espn = {str(e): g for e, g in zip(players["espn_id"], players["gsis_id"], strict=True)
               if e is not None and not pd.isna(e)}
    by_name = {}
    for g, n, p in zip(players["gsis_id"], players["name"], players["position"], strict=True):
        if isinstance(n, str):
            by_name.setdefault((_norm_name(n), p), g)
    return by_espn, by_name


def league_from_espn(espn, players: pd.DataFrame, season: int) -> tuple[League, list[dict]]:
    """Convert an espn_api League. Returns (league, unmatched players) for reporting."""
    by_espn, by_name = build_id_map(players)
    s = espn.settings
    unmatched: list[dict] = []
    out_now: set[str] = set()

    # Matchup period -> NFL weeks (usually 1:1, but leagues can have 2-week periods).
    periods = {int(k): v for k, v in (getattr(s, "matchup_periods", None) or {}).items()}
    period_week = {p: weeks[0] for p, weeks in periods.items()} or None

    def to_week(period: int) -> int:
        return period_week.get(period, period) if period_week else period

    teams = []
    for t in espn.teams:
        pids = []
        for pl in t.roster:
            if pl.position not in ("QB", "RB", "WR", "TE"):
                continue  # K and D/ST are modelled as league-average noise
            gsis = by_espn.get(str(pl.playerId)) or by_name.get((_norm_name(pl.name),
                                                                  pl.position))
            if gsis is None:
                unmatched.append({"team": t.team_name, "name": pl.name,
                                  "position": pl.position})
                continue
            pids.append(gsis)
            if (getattr(pl, "injuryStatus", None) or "") in UNAVAILABLE_STATUSES:
                out_now.add(gsis)
        teams.append(Team(team_id=str(t.team_id), name=t.team_name, player_ids=pids,
                          wins=t.wins, losses=t.losses, ties=t.ties,
                          points_for=float(t.points_for)))

    # Each team's schedule lists its opponent per matchup period; dedupe pairs.
    schedule, seen = [], set()
    for t in espn.teams:
        for period, opp in enumerate(t.schedule, start=1):
            if period > s.reg_season_count:
                break
            pair = (period, *sorted([str(t.team_id), str(opp.team_id)]))
            if pair[1] != pair[2] and pair not in seen:
                seen.add(pair)
                schedule.append(Matchup(to_week(period), pair[1], pair[2]))

    slots = {}
    for label, count in s.position_slot_counts.items():
        if count and label in ESPN_SLOT_MAP:
            slots[ESPN_SLOT_MAP[label]] = slots.get(ESPN_SLOT_MAP[label], 0) + count

    tiebreak = "head_to_head" if "H2H" in str(s.playoff_seed_tie_rule).upper() \
        else "points_for"
    league = League(
        name=s.name, season=season,
        current_week=to_week(espn.current_week),
        regular_season_weeks=to_week(s.reg_season_count),
        playoff_teams=s.playoff_team_count, teams=teams, schedule=schedule, slots=slots,
        tiebreaker=tiebreak, unavailable_now=out_now,
    )
    return league, unmatched


_cache: dict = {}


def fetch_league(players: pd.DataFrame, settings: Settings | None = None,
                 season: int | None = None, ttl_seconds: int = 600) -> tuple[League, list]:
    """Fetch from ESPN, cached in memory for `ttl_seconds` (ESPN calls take ~1-2s)."""
    settings = settings or get_settings()
    if not settings.league_id:
        raise RuntimeError("LEAGUE_ID is not set (see .env.example)")
    if settings.league_platform != "espn":
        raise RuntimeError(f"unsupported LEAGUE_PLATFORM {settings.league_platform!r}")
    if season is None:
        import nflreadpy as nfl
        season = nfl.get_current_season()
    key = (settings.league_id, season)
    if key in _cache and time.time() - _cache[key][0] < ttl_seconds:
        return _cache[key][1]

    from espn_api.football import League as EspnLeague
    espn = EspnLeague(league_id=int(settings.league_id), year=season,
                      espn_s2=settings.espn_s2 or None, swid=settings.espn_swid or None)
    result = league_from_espn(espn, players, season)
    _cache[key] = (time.time(), result)
    return result
