from types import SimpleNamespace as NS

import pandas as pd
import pytest

from ffproj.ingest.league import _norm_name, league_from_espn

PLAYERS = pd.DataFrame({
    "gsis_id": ["g-qb", "g-wr", "g-rb"],
    "name": ["Josh Allen", "Amon-Ra St. Brown", "Bijan Robinson"],
    "position": ["QB", "WR", "RB"],
    "espn_id": ["3918298", None, "4430807"],
})


def _player(pid, name, pos, injury="ACTIVE"):
    return NS(playerId=pid, name=name, position=pos, injuryStatus=injury)


def _espn():
    t1 = NS(team_id=1, team_name="Alpha", wins=8, losses=5, ties=0, points_for=1500.5,
            roster=[_player(3918298, "Josh Allen", "QB"),
                    _player(999, "Amon-Ra St. Brown", "WR"),        # matched by name
                    _player(1, "Justin Tucker", "K"),               # K: skipped
                    _player(5, "Mystery Rookie", "RB")])            # unmatched
    t2 = NS(team_id=2, team_name="Bravo", wins=5, losses=8, ties=0, points_for=1300.0,
            roster=[_player(4430807, "Bijan Robinson", "RB", injury="OUT")])
    t1.schedule = [t2, t2, t2]
    t2.schedule = [t1, t1, t1]
    settings = NS(name="Test League", reg_season_count=2, playoff_team_count=1,
                  matchup_periods={"1": [1], "2": [2], "3": [3]},
                  position_slot_counts={"QB": 1, "RB": 2, "WR": 2, "TE": 1, "RB/WR/TE": 1,
                                        "D/ST": 1, "K": 1, "BE": 7, "IR": 1, "OP": 0},
                  playoff_seed_tie_rule="TOTAL_POINTS_SCORED")
    return NS(teams=[t1, t2], settings=settings, current_week=2)


def test_league_conversion():
    league, unmatched = league_from_espn(_espn(), PLAYERS, 2026)
    a = league.team("1")
    assert a.player_ids == ["g-qb", "g-wr"]
    assert a.wins == 8 and a.points_for == 1500.5
    assert unmatched == [{"team": "Alpha", "name": "Mystery Rookie", "position": "RB"}]
    assert league.unavailable_now == {"g-rb"}
    # 2 regular-season periods, one matchup each, no duplicates from both teams' schedules
    assert [(m.week, m.team_a, m.team_b) for m in league.schedule] == [(1, "1", "2"),
                                                                       (2, "1", "2")]
    assert league.slots == {"QB": 1, "RB": 2, "WR": 2, "TE": 1, "FLEX": 1, "DEF": 1, "K": 1}
    assert league.tiebreaker == "points_for"
    assert league.remaining_weeks == [2]


def test_h2h_tiebreak_detected():
    espn = _espn()
    espn.settings.playoff_seed_tie_rule = "H2H_RECORD"
    league, _ = league_from_espn(espn, PLAYERS, 2026)
    assert league.tiebreaker == "head_to_head"


def test_name_normalization():
    assert _norm_name("Amon-Ra St. Brown") == _norm_name("Amon-Ra St Brown")
    assert _norm_name("Kenneth Walker III") == _norm_name("Kenneth Walker")
    assert _norm_name("Marvin Harrison Jr.") == "marvinharrison"


def test_demo_league_is_valid_and_deterministic():
    from ffproj.ingest.league import demo_league
    from ffproj.simulate.engine import playoff_odds
    from tests.test_simulate import _proj

    rows = [_proj(20 - i * 0.1, pos=pos).rename(f"{pos}{i}")
            for pos in ("QB", "RB", "WR", "TE") for i in range(60)]
    book = {w: pd.DataFrame(rows) for w in (14, 15, 16)}
    a, b = demo_league(book, 2026), demo_league(book, 2026)
    assert len(a.teams) == 8
    assert all(len(t.player_ids) == 14 for t in a.teams)
    assert len({p for t in a.teams for p in t.player_ids}) == 8 * 14  # nobody drafted twice
    assert [t.wins for t in a.teams] == [t.wins for t in b.teams]
    assert all(t.wins + t.losses == 13 for t in a.teams)
    odds = playoff_odds(a, book, n_sims=500, seed=0)
    assert odds["playoff_prob"].sum() == pytest.approx(4)


def test_sleeper_conversion():
    from ffproj.ingest.league import league_from_sleeper

    players = PLAYERS.assign(sleeper_id=["4984", "7547", "9509"])
    league = {"name": "Sleeper Test", "season": "2026",
              "settings": {"playoff_week_start": 15, "playoff_teams": 4},
              "roster_positions": ["QB", "RB", "RB", "WR", "WR", "TE", "FLEX", "SUPER_FLEX",
                                   "K", "DEF", "BN", "BN", "IR"],
              "scoring_settings": {"rec": 0.5, "pass_td": 4.0, "pass_int": -1.0}}
    rosters = [
        {"roster_id": 1, "owner_id": "u1", "players": ["4984", "7547", "DET", "1234"],
         "reserve": ["7547"], "settings": {"wins": 9, "losses": 4, "ties": 0,
                                           "fpts": 1500, "fpts_decimal": 25}},
        {"roster_id": 2, "owner_id": "u2", "players": ["9509"], "reserve": None,
         "settings": {"wins": 4, "losses": 9, "ties": 0, "fpts": 1200, "fpts_decimal": 5}},
    ]
    users = [{"user_id": "u1", "display_name": "vince", "metadata": {"team_name": "Alpha"}},
             {"user_id": "u2", "display_name": "bob", "metadata": {}}]
    matchups = {14: [{"roster_id": 1, "matchup_id": 1}, {"roster_id": 2, "matchup_id": 1}],
                15: []}
    lg, unmatched = league_from_sleeper(league, rosters, users, matchups, 14, players)

    a, b = lg.team("1"), lg.team("2")
    assert (a.name, b.name) == ("Alpha", "bob")  # team name, else display name
    assert a.player_ids == ["g-qb", "g-wr"] and a.points_for == 1500.25
    assert lg.unavailable_now == {"g-wr"}        # in an IR slot
    assert unmatched == [{"team": "Alpha", "sleeper_id": "1234"}]  # "DET" defense ignored
    assert [(m.week, m.team_a, m.team_b) for m in lg.schedule] == [(14, "1", "2")]
    assert lg.slots == {"QB": 1, "RB": 2, "WR": 2, "TE": 1, "FLEX": 1, "SUPER_FLEX": 1,
                        "K": 1, "DEF": 1}
    assert lg.regular_season_weeks == 14 and lg.remaining_weeks == [14]
    # pass_int=-1 matches the configured league scoring, so only the half-PPR is flagged
    assert lg.notes == ["League scores rec=0.5 but projections assume 1.0"]
