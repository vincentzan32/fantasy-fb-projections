"""Load the fantasy league (teams, rosters, schedule, standings) from Sleeper or ESPN.

`fetch_league()` dispatches on LEAGUE_PLATFORM. Each platform has a pure conversion function
(`league_from_sleeper`, `league_from_espn`) into our platform-agnostic `League`, unit-tested
with fake API responses.

Sleeper's API is public (league ID only). Private ESPN leagues also need the `espn_s2` and
`SWID` cookies from a logged-in browser (see README).
"""

import logging
import re
import time

import pandas as pd

from ffproj.config import ALL_POSITIONS, Settings, get_settings
from ffproj.simulate.league import DEFAULT_SLOTS, League, Matchup, Team

log = logging.getLogger(__name__)

# ESPN lineup-slot label -> our slot name. Bench / IR slots are ignored.
ESPN_SLOT_MAP = {
    "QB": "QB", "RB": "RB", "WR": "WR", "TE": "TE",
    "RB/WR/TE": "FLEX", "RB/WR": "WRRB_FLEX", "WR/TE": "REC_FLEX", "OP": "SUPER_FLEX",
    "K": "K", "D/ST": "DEF",
}
UNAVAILABLE_STATUSES = {"OUT", "INJURY_RESERVE", "SUSPENSION"}
# ESPN team abbreviations that differ from nflverse's (used to match D/ST to a team code).
ESPN_TEAM_CODES = {"WSH": "WAS", "LAR": "LA"}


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
            if pl.position == "D/ST":  # a team defense: our id is the team code
                team = str(getattr(pl, "proTeam", "") or "").upper()
                pids.append(ESPN_TEAM_CODES.get(team, team))
                continue
            if pl.position not in ALL_POSITIONS:
                continue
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

    Teams snake-draft real players by their average projection over the remaining weeks,
    the way a manager values players, and start the best lineup by that same average ("set
    it and forget it"). So this week's matchups and byes give the Advisor real start/sit
    swaps, as in a real league. Roster rules match a typical Sleeper league (7 bench spots,
    1 IR spot). Past results are random but seeded.
    """
    import numpy as np

    from ffproj.simulate.engine import assign_slots
    rng = np.random.default_rng(seed)
    current = min(book)
    # Everyone with a remaining game (a player on bye this week still gets drafted).
    value = pd.concat([df["mean"] for df in book.values()], axis=1).mean(axis=1)
    position = pd.concat([df["position"] for df in book.values()]).groupby(level=0).first()
    pool = pd.DataFrame({"position": position, "value": value}).sort_values(
        "value", ascending=False, kind="stable")
    need = {"QB": 2, "RB": 5, "WR": 5, "TE": 2, "K": 1, "DEF": 1}
    rosters: list[list[str]] = [[] for _ in range(n_teams)]
    counts = [dict.fromkeys(need, 0) for _ in range(n_teams)]
    order = list(range(n_teams))
    rnd = 0
    picked_any = True
    # Stop once a whole round drafts nobody (e.g. the book has no kickers to fill K).
    while picked_any and any(sum(c.values()) < sum(need.values()) for c in counts):
        picked_any = False
        for t in (order if rnd % 2 == 0 else order[::-1]):
            for pid, row in pool.iterrows():
                pos = row["position"]
                if counts[t].get(pos, need.get(pos, 0)) < need.get(pos, 0):
                    rosters[t].append(pid)
                    counts[t][pos] += 1
                    pool = pool.drop(pid)
                    picked_any = True
                    break
        rnd += 1
    names = ["Gridiron Gurus", "Fourth & Long", "Hail Mary Heroes", "Blitz Brigade",
             "The Audibles", "End Zone Elite", "Pick Six Pack", "Red Zone Rebels"]
    managers = ["gurus_gm", "longshot", "hailmary22", "blitzer", "audible_al", "endzone",
                "pick6pat", "redzone_rx"]
    starter_slots = [s for s, n in DEFAULT_SLOTS.items() for _ in range(n)]

    def lineup(roster: list[str]) -> list:
        """Starters in starter_slots order, picked by season-long value."""
        assigned = assign_slots([(float(value[p]), position[p], p) for p in roster],
                                DEFAULT_SLOTS)
        by_slot: dict[str, list[str]] = {}
        for slot, pid in assigned:
            by_slot.setdefault(slot, []).append(pid)
        return [by_slot[s].pop(0) if by_slot.get(s) else None for s in starter_slots]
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
                  losses=played - wins[ids[i]], points_for=round(pf[ids[i]], 1),
                  owner=managers[i % len(managers)], starters=lineup(rosters[i]),
                  roster_size=len(rosters[i]))
             for i in range(n_teams)]
    return League(name="Demo League", season=season, current_week=current,
                  regular_season_weeks=max(reg_weeks, current), playoff_teams=playoff_teams,
                  teams=teams, schedule=schedule,
                  playoff_weeks=[max(reg_weeks, current) + 1, max(reg_weeks, current) + 2],
                  starter_slots=starter_slots, bench_slots=7, ir_slots=1)


# ----------------------------------------------------------------------------- Sleeper

SLEEPER_API = "https://api.sleeper.app/v1"
# Sleeper's roster_positions labels already match our slot names; bench/IR/taxi/IDP ignored.
SLEEPER_SLOTS = {"QB", "RB", "WR", "TE", "FLEX", "WRRB_FLEX", "REC_FLEX", "SUPER_FLEX",
                 "K", "DEF"}
# Sleeper scoring key -> our ScoringRules field, for checking the league matches config.
SLEEPER_SCORING_KEYS = {
    "rec": "receptions", "pass_td": "passing_tds", "rush_td": "rushing_tds",
    "rec_td": "receiving_tds", "pass_yd": "passing_yards", "rush_yd": "rushing_yards",
    "rec_yd": "receiving_yards", "pass_int": "passing_interceptions",
    "fum_lost": "fumbles_lost", "pass_2pt": "passing_2pt_conversions",
    "rush_2pt": "rushing_2pt_conversions", "rec_2pt": "receiving_2pt_conversions",
}


def sleeper_playoff_weeks(league: dict) -> list[int]:
    """One week per bracket round, starting at playoff_week_start ([] if unsupported)."""
    s = league.get("settings") or {}
    rounds = {4: 2, 6: 3, 8: 3}.get(int(s.get("playoff_teams") or 0))
    if rounds is None or int(s.get("playoff_round_type") or 0) != 0:
        return []  # two-week rounds/championships aren't modelled
    start = int(s.get("playoff_week_start") or 15)
    return list(range(start, start + rounds))


def league_from_sleeper(league: dict, rosters: list[dict], users: list[dict],
                        matchups: dict[int, list[dict]], nfl_week: int,
                        players: pd.DataFrame, directory_gsis: dict[str, str] | None = None,
                        ) -> tuple[League, list[dict]]:
    """Convert raw Sleeper API JSON into our League. Pure function (no network).

    `matchups` maps week -> the /matchups/{week} response for every week we need:
    remaining regular-season weeks (teams sharing a `matchup_id` play each other) and
    completed playoff weeks (their `points` become actual scores in the bracket sim).
    `directory_gsis` (Sleeper id -> gsis id, from Sleeper's player directory) is a fallback
    for players the nflverse roster data has no Sleeper id for.
    """
    by_sleeper = {str(s): g for s, g in zip(players["sleeper_id"], players["gsis_id"],
                                            strict=True)
                  if s is not None and not pd.isna(s)}
    gsis_pos = dict(zip(players["gsis_id"], players["position"], strict=True))
    fallback = directory_gsis or {}

    def to_gsis(sid) -> str | None:
        g = by_sleeper.get(str(sid)) or fallback.get(str(sid))
        return g if g in gsis_pos else None

    users_by_id = {u["user_id"]: u for u in users}
    unmatched: list[dict] = []
    out_now: set[str] = set()
    teams = []
    for r in rosters:
        tid = str(r["roster_id"])
        user = users_by_id.get(r.get("owner_id")) or {}
        owner = user.get("display_name") or ""
        name = (user.get("metadata") or {}).get("team_name") or owner or f"Team {tid}"
        reserve = {str(x) for x in r.get("reserve") or []}  # players in IR slots
        taxi = {str(x) for x in r.get("taxi") or []}
        pids, reserve_ids = [], []
        for sid in r.get("players") or []:
            # Team defenses are in the players table too, keyed by Sleeper's team code ("DET").
            gsis = to_gsis(sid)
            if gsis is None:
                unmatched.append({"team": name, "sleeper_id": str(sid)})
                continue
            if gsis_pos.get(gsis) not in ALL_POSITIONS:
                continue
            pids.append(gsis)
            if str(sid) in reserve:
                out_now.add(gsis)
                reserve_ids.append(gsis)
        starters = [None if str(sid) == "0" else to_gsis(sid) for sid in r.get("starters") or []]
        n_players = len(r.get("players") or [])
        st = r.get("settings") or {}
        pf = float(st.get("fpts", 0)) + float(st.get("fpts_decimal", 0)) / 100
        teams.append(Team(tid, name, pids, wins=int(st.get("wins", 0)),
                          losses=int(st.get("losses", 0)), ties=int(st.get("ties", 0)),
                          points_for=round(pf, 2), owner=owner, starters=starters,
                          reserve=reserve_ids,
                          roster_size=n_players - len(reserve) - len(taxi)))

    s = league.get("settings") or {}
    reg_end = int(s.get("playoff_week_start") or 15) - 1
    playoff_weeks = sleeper_playoff_weeks(league)
    actual = {(str(m["roster_id"]), w): float(m.get("points") or 0.0)
              for w in playoff_weeks if w < nfl_week for m in matchups.get(w, [])}

    schedule = []
    for week in sorted(w for w in matchups if w <= reg_end):
        pairs: dict[int, list[str]] = {}
        for m in matchups[week]:
            if m.get("matchup_id") is not None:
                pairs.setdefault(m["matchup_id"], []).append(str(m["roster_id"]))
        for ids in pairs.values():
            if len(ids) == 2:
                schedule.append(Matchup(week, *sorted(ids)))

    slots: dict[str, int] = {}
    positions = league.get("roster_positions") or []
    for pos in positions:
        if pos in SLEEPER_SLOTS:
            slots[pos] = slots.get(pos, 0) + 1
    deadline = s.get("trade_deadline")

    lg = League(
        name=league.get("name", "Sleeper league"), season=int(league.get("season", 0)),
        current_week=max(1, nfl_week), regular_season_weeks=reg_end,
        playoff_teams=int(s.get("playoff_teams") or 4), teams=teams, schedule=schedule,
        slots=slots or dict(DEFAULT_SLOTS), tiebreaker="points_for", unavailable_now=out_now,
        playoff_weeks=playoff_weeks, actual_scores=actual,
        starter_slots=[p for p in positions if p in SLEEPER_SLOTS],
        bench_slots=sum(p == "BN" for p in positions) if positions else None,
        ir_slots=int(s.get("reserve_slots") or 0),
        ir_rules={k: v for k, v in s.items() if k.startswith("reserve_allow_")},
        # Sleeper uses 99 for "no deadline".
        trade_deadline=None if deadline in (None, 0, 99) else int(deadline),
    )
    scoring = league.get("scoring_settings") or {}
    rules = get_settings().scoring
    lg.notes = []
    for key, field_name in SLEEPER_SCORING_KEYS.items():
        ours = getattr(rules, field_name)
        if key in scoring and abs(float(scoring[key]) - ours) > 1e-9:
            lg.notes.append(f"League scores {key}={scoring[key]} but projections assume {ours}")
    return lg, unmatched


def fetch_sleeper(league_id: str, players: pd.DataFrame) -> tuple[League, list[dict]]:
    import httpx
    with httpx.Client(base_url=SLEEPER_API, timeout=15) as c:
        def get(path):
            r = c.get(path)
            r.raise_for_status()
            return r.json()
        league = get(f"/league/{league_id}")
        if league is None:
            raise RuntimeError(f"Sleeper league {league_id} not found")
        rosters = get(f"/league/{league_id}/rosters")
        users = get(f"/league/{league_id}/users")
        state = get("/state/nfl")
        reg_end = int((league.get("settings") or {}).get("playoff_week_start") or 15) - 1
        same_season = str(state.get("season")) == str(league.get("season"))
        nfl_week = int(state.get("week") or 1) if same_season else reg_end + 1
        weeks = list(range(max(1, nfl_week), reg_end + 1))
        weeks += [w for w in sleeper_playoff_weeks(league) if w < nfl_week]  # finished rounds
        matchups = {w: get(f"/league/{league_id}/matchups/{w}") or [] for w in weeks}
    return league_from_sleeper(league, rosters, users, matchups, nfl_week, players,
                               directory_gsis=_directory_gsis())


def _directory_gsis() -> dict[str, str]:
    """Sleeper id -> gsis id from the cached Sleeper directory ({} if it can't be loaded)."""
    from ffproj.ingest.sleeper_players import load_directory
    try:
        d = load_directory()
    except Exception as e:  # the league still loads, just without the fallback
        log.warning("Sleeper directory unavailable (%s); skipping the id fallback", e)
        return {}
    d = d[d["gsis_id"].notna()]
    return dict(zip(d["sleeper_id"], d["gsis_id"], strict=True))


# ----------------------------------------------------------------------------- dispatch

_cache: dict = {}


def fetch_league(players: pd.DataFrame, settings: Settings | None = None,
                 season: int | None = None, ttl_seconds: int = 600) -> tuple[League, list]:
    """Fetch the configured league, cached in memory for `ttl_seconds`."""
    settings = settings or get_settings()
    if not settings.league_id:
        raise RuntimeError("LEAGUE_ID is not set (see .env.example)")
    if season is None:
        import nflreadpy as nfl
        season = nfl.get_current_season()
    key = (settings.league_platform, settings.league_id, season)
    if key in _cache and time.time() - _cache[key][0] < ttl_seconds:
        return _cache[key][1]

    if settings.league_platform == "sleeper":
        result = fetch_sleeper(settings.league_id, players)
    elif settings.league_platform == "espn":
        from espn_api.football import League as EspnLeague
        espn = EspnLeague(league_id=int(settings.league_id), year=season,
                          espn_s2=settings.espn_s2 or None, swid=settings.espn_swid or None)
        result = league_from_espn(espn, players, season)
    else:
        raise RuntimeError(f"unsupported LEAGUE_PLATFORM {settings.league_platform!r}")
    _cache[key] = (time.time(), result)
    return result
