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


def demo_league(book: dict, season: int, n_teams: int = 8, reg_weeks: int = 16,
                playoff_teams: int = 4, seed: int = 7) -> League:
    """A fake 8-team league for demos/screenshots (LEAGUE_PLATFORM=demo).

    Teams snake-draft real players by projection; past results are random but seeded.
    """
    import numpy as np
    rng = np.random.default_rng(seed)
    current = min(book)
    pool = book[current].sort_values("mean", ascending=False)
    need = {"QB": 2, "RB": 5, "WR": 5, "TE": 2}
    rosters: list[list[str]] = [[] for _ in range(n_teams)]
    counts = [dict.fromkeys(need, 0) for _ in range(n_teams)]
    order = list(range(n_teams))
    rnd = 0
    while any(sum(c.values()) < sum(need.values()) for c in counts) and len(pool):
        for t in (order if rnd % 2 == 0 else order[::-1]):
            for pid, row in pool.iterrows():
                if counts[t][row["position"]] < need[row["position"]]:
                    rosters[t].append(pid)
                    counts[t][row["position"]] += 1
                    pool = pool.drop(pid)
                    break
        rnd += 1
    names = ["Gridiron Gurus", "Fourth & Long", "Hail Mary Heroes", "Blitz Brigade",
             "The Audibles", "End Zone Elite", "Pick Six Pack", "Red Zone Rebels"]
    ids = [str(i + 1) for i in range(n_teams)]
    schedule = []
    for w in range(1, reg_weeks + 1):  # circle-method round robin, repeated
        r = (w - 1) % (n_teams - 1)
        rot = [ids[0]] + ids[1:][r:] + ids[1:][:r]
        schedule += [Matchup(w, rot[i], rot[n_teams - 1 - i]) for i in range(n_teams // 2)]
    played = current - 1
    wins = dict.fromkeys(ids, 0)
    pf = dict.fromkeys(ids, 0.0)
    for m in schedule:
        if m.week <= played:
            sa, sb = rng.normal(115, 22), rng.normal(115, 22)
            pf[m.team_a] += sa
            pf[m.team_b] += sb
            wins[m.team_a if sa > sb else m.team_b] += 1
    teams = [Team(ids[i], names[i % len(names)], rosters[i], wins=wins[ids[i]],
                  losses=played - wins[ids[i]], points_for=round(pf[ids[i]], 1))
             for i in range(n_teams)]
    return League(name="Demo League", season=season, current_week=current,
                  regular_season_weeks=max(reg_weeks, current), playoff_teams=playoff_teams,
                  teams=teams, schedule=schedule)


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
