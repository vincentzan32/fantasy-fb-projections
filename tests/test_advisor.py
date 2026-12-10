"""Advisor engine: determinism and legality on a small hand-built league.

The league: 4 teams, slots QB/RB/RB/WR/WR/TE/FLEX (+K/DEF in the streaming test), bench of
2 (max 9 active), 1 IR slot, everyone makes a 4-team bracket in weeks 4-5, and week 3 is the
last regular-season week. My team ("T0") is deep at RB and thin at WR; T1 is the reverse,
so an RB-for-WR trade should help both.
"""

import json

import numpy as np
import pandas as pd
import pytest

from ffproj.advisor import ir, lineup, trades, waivers
from ffproj.advisor.context import build_context, mask_book
from ffproj.advisor.report import advise
from ffproj.advisor.sim import Evaluator
from ffproj.simulate.engine import QCOLS, apply_moves
from ffproj.simulate.league import SLOT_ELIGIBILITY, League, Matchup, Team

WEEKS = [3, 4, 5]
SLOTS = {"QB": 1, "RB": 2, "WR": 2, "TE": 1, "FLEX": 1}
STARTER_SLOTS = ["QB", "RB", "RB", "WR", "WR", "TE", "FLEX"]

ROSTERS = {  # team -> [(player_id, position, mean)]
    "T0": [("a_qb", "QB", 18), ("a_rb1", "RB", 16), ("a_rb2", "RB", 15), ("a_rb3", "RB", 14),
           ("a_wr1", "WR", 8), ("a_wr2", "WR", 7), ("a_te", "TE", 8), ("a_wr3", "WR", 4),
           ("a_inj", "RB", 9)],
    "T1": [("b_qb", "QB", 17), ("b_rb1", "RB", 7), ("b_rb2", "RB", 6), ("b_wr1", "WR", 16),
           ("b_wr2", "WR", 15), ("b_wr3", "WR", 14), ("b_te", "TE", 8), ("b_rb3", "RB", 4)],
    "T2": [("c_qb", "QB", 16), ("c_rb1", "RB", 12), ("c_rb2", "RB", 11), ("c_wr1", "WR", 12),
           ("c_wr2", "WR", 11), ("c_te", "TE", 9), ("c_rb3", "RB", 5), ("c_wr3", "WR", 5)],
    "T3": [("d_qb", "QB", 15), ("d_rb1", "RB", 11), ("d_rb2", "RB", 10), ("d_wr1", "WR", 11),
           ("d_wr2", "WR", 10), ("d_te", "TE", 7), ("d_rb3", "RB", 3), ("d_wr3", "WR", 3)],
}
FREE_AGENTS = [("f_rb", "RB", 13), ("f_wr", "WR", 9), ("f_te", "TE", 3), ("f_qb", "QB", 10),
               ("f_k", "K", 9), ("f_def", "DEF", 9)]
INJURED_FA = ("f_star", "WR")  # on IR, no projection; scored 20 a game before


def _rows(players, week):
    out = []
    for pid, pos, mean in players:
        qs = mean + max(1.0, mean / 4) * np.array([-1.6, -1.2, -0.6, 0, 0.6, 1.2, 1.6])
        out.append({"player_id": pid, "position": pos, "team": pid.split("_")[0].upper(),
                    "opponent": "OPP", "mean": float(mean), "player_name": pid,
                    **dict(zip(QCOLS, qs, strict=True))})
    return pd.DataFrame(out).set_index("player_id")


def make_book(extra=()):
    players = [p for r in ROSTERS.values() for p in r] + FREE_AGENTS + list(extra)
    return {w: _rows(players, w) for w in WEEKS}


def make_league(starters=None, slots=None, reserve=None, rosters=None):
    rosters = rosters or ROSTERS
    teams = []
    for i, (tid, players) in enumerate(rosters.items()):
        ids = [p for p, _, _ in players]
        res = (reserve or {}).get(tid, [])
        teams.append(Team(tid, f"Team {tid}", ids, wins=1, losses=1, owner=f"owner{i}",
                          starters=(starters or {}).get(tid, []), reserve=res,
                          roster_size=len(ids) - len(res)))
    schedule = [Matchup(1, "T0", "T1"), Matchup(1, "T2", "T3"),
                Matchup(2, "T0", "T2"), Matchup(2, "T1", "T3"),
                Matchup(3, "T0", "T3"), Matchup(3, "T1", "T2")]
    slots = slots or dict(SLOTS)
    order = [s for s, n in slots.items() for _ in range(n)]
    return League(name="test", season=2026, current_week=3, regular_season_weeks=3,
                  playoff_teams=4, teams=teams, schedule=schedule, slots=slots,
                  playoff_weeks=[4, 5], starter_slots=order, bench_slots=2, ir_slots=1,
                  ir_rules={"reserve_allow_out": 1}, trade_deadline=None)


def players_table():
    rows = [{"gsis_id": p, "name": p, "position": pos, "sleeper_id": f"s_{p}"}
            for r in list(ROSTERS.values()) + [FREE_AGENTS] for p, pos, _ in r]
    rows.append({"gsis_id": INJURED_FA[0], "name": "Star", "position": INJURED_FA[1],
                 "sleeper_id": f"s_{INJURED_FA[0]}"})
    return pd.DataFrame(rows)


def directory(statuses):
    return pd.DataFrame([{"sleeper_id": f"s_{p}", "name": p, "position": "", "team": "XX",
                          "status": "Active", "injury_status": st, "injury_body_part": "Knee",
                          "injury_notes": None, "gsis_id": None, "news_updated": None}
                         for p, st in statuses.items()])


def form_table():
    return pd.DataFrame([{"player_id": INJURED_FA[0], "season": 2026, "games": 6,
                          "ppg": 20.0, "last_week": 6}])


def make_ctx(starters=None, statuses=None, slots=None, reserve=None, book=None, n_sims=4000):
    lg = make_league(starters=starters, slots=slots, reserve=reserve)
    st = {"a_inj": "IR", INJURED_FA[0]: "IR"} if statuses is None else statuses
    return build_context(lg, "T0", book or make_book(), players_table(), directory(st),
                         form_table(), season=2026, n_sims=n_sims, seed=3)


# ----------------------------------------------------------------- context
def test_mask_book_removes_out_now_only_in_the_first_week():
    book = make_book()
    m = mask_book(book, 3, out_now={"a_rb1"}, out_all={"a_wr1"})
    assert "a_rb1" not in m[3].index and "a_rb1" in m[4].index
    assert all("a_wr1" not in m[w].index for w in WEEKS)


def test_context_free_agents_injuries_and_ir_eligibility():
    ctx = make_ctx()
    assert set(ctx.free_agents) == {p for p, _, _ in FREE_AGENTS}
    assert ctx.injured_free_agents == [INJURED_FA[0]]
    assert all("a_inj" not in ctx.book[w].index for w in WEEKS)  # IR: out every week
    assert ctx.info("a_inj").ir_eligible and not ctx.info("a_qb").ir_eligible
    assert ctx.open_roster_spots() == 0 and ctx.open_ir_slots() == 1


# ----------------------------------------------------------------- evaluator
def test_evaluator_is_deterministic_and_draws_dont_depend_on_the_pool():
    ctx = make_ctx()
    e1 = Evaluator(ctx.league, ctx.book, 2000, seed=5)
    e2 = Evaluator(ctx.league, ctx.book, 2000, seed=5)
    e2.draw("f_rb", 4)  # touching another player first must not change anyone's draws
    np.testing.assert_array_equal(e1.draw("a_qb", 4), e2.draw("a_qb", 4))
    pd.testing.assert_frame_equal(e1.odds(), e2.odds())
    assert e1.odds()["champion_prob"].sum() == pytest.approx(1.0)


def test_with_projections_keeps_the_baseline():
    ctx = make_ctx()
    ev = Evaluator(ctx.league, ctx.book, 2000, seed=5)
    extra = {w: _rows([("f_star", "WR", 20)], w) for w in (4, 5)}
    sev = ev.with_projections(extra)
    pd.testing.assert_frame_equal(ev.odds(), sev.odds())
    assert sev.draw("f_star", 4).mean() > 15 and ev.draw("f_star", 4).sum() == 0


# ----------------------------------------------------------------- start/sit
def test_start_sit_swaps_a_weak_flex_for_the_best_bench_player():
    current = ["a_qb", "a_rb1", "a_rb2", "a_wr1", "a_wr2", "a_te", "a_wr3"]  # WR3 in FLEX
    ctx = make_ctx(starters={"T0": current})
    ev = Evaluator(ctx.league, ctx.book, ctx.n_sims, ctx.seed)
    r = lineup.start_sit(ctx, ev)
    assert [(s["start"]["player_id"], s["bench"]["player_id"]) for s in r["swaps"]] == \
        [("a_rb3", "a_wr3")]
    assert r["swaps"][0]["gain"] == pytest.approx(10.0)
    assert r["projected_best"] - r["projected_current"] == pytest.approx(10.0)
    assert r["opponent"]["team_id"] == "T3"
    assert 0 <= r["win_prob_current"] <= r["win_prob_best"] <= 1


def test_best_lineup_is_legal():
    ctx = make_ctx()
    ev = Evaluator(ctx.league, ctx.book, ctx.n_sims, ctx.seed)
    for t in ctx.league.teams:
        best = lineup.best_lineup(ctx, ev, t.team_id, 3)
        ids = [p for _, p in best]
        assert len(ids) == len(set(ids)) == sum(SLOTS.values())
        assert all(ctx.info(p).position in SLOT_ELIGIBILITY[s] for s, p in best)
        assert set(ids) <= set(ctx.active_roster(t.team_id))


def test_start_sit_never_pairs_incompatible_positions():
    """Regression: the TE is on bye with no backup, and an RB enters through a FLEX
    reshuffle (the FLEX WR moves into a WR slot, the weak WR leaves). The RB used to be
    shown replacing the TE, the cheapest leftover starter, with a +14 'gain'."""
    current = ["a_qb", "a_rb1", "a_rb2", "a_wr3", "a_wr1", "a_te", "a_wr2"]  # WR2 in FLEX
    book = make_book()
    book[3] = book[3].drop("a_te")  # a_te doesn't play in week 3
    ctx = make_ctx(starters={"T0": current}, book=book)
    ev = Evaluator(ctx.league, ctx.book, ctx.n_sims, ctx.seed)
    r = lineup.start_sit(ctx, ev)
    assert [(s["start"]["player_id"], s["bench"]["player_id"]) for s in r["swaps"]] == \
        [("a_rb3", "a_wr3")]
    assert r["swaps"][0]["gain"] == pytest.approx(10.0)
    assert r["projected_best"] - r["projected_current"] == pytest.approx(10.0)
    assert any("a_te" in a and "won't play" in a for a in r["alerts"])
    assert any("enough healthy players" in a for a in r["alerts"])


def test_pair_swaps_rules():
    flex = {"FLEX"}
    outs = [("K", "k1", "K", 0.0), ("WR", "w1", "WR", 4.0), ("TE", "t1", "TE", 6.0)]
    # Same position beats a merely compatible one; never an RB for a kicker.
    assert lineup.pair_swaps([("w2", "WR"), ("r1", "RB")], outs, flex) == [
        ("w2", outs[1]), ("r1", outs[2])]
    assert lineup.pair_swaps([("r1", "RB")], [outs[0]], flex) == []
    # Without a FLEX slot an RB can't replace a WR.
    assert lineup.pair_swaps([("r1", "RB")], [outs[1]], set()) == []
    # An empty slot takes anyone eligible for it.
    assert lineup.pair_swaps([("k2", "K")], [("K", None, None, -1.0)], flex) == [
        ("k2", ("K", None, None, -1.0))]


def test_start_sit_flags_a_starter_who_wont_play():
    current = ["a_qb", "a_rb1", "a_rb2", "a_wr1", "a_wr2", "a_te", "a_inj"]
    ctx = make_ctx(starters={"T0": current})
    ev = Evaluator(ctx.league, ctx.book, ctx.n_sims, ctx.seed)
    r = lineup.start_sit(ctx, ev)
    assert any("a_inj" in a and "IR" in a for a in r["alerts"])
    assert r["swaps"][0]["bench"]["player_id"] == "a_inj"


# ----------------------------------------------------------------- waivers / streaming
def test_waivers_add_the_best_free_agent_and_keep_the_roster_legal():
    ctx = make_ctx(statuses={})  # no injuries: no IR move available, roster full
    ev = Evaluator(ctx.league, ctx.book, ctx.n_sims, ctx.seed)
    recs = waivers.waivers(ctx, ev)
    assert recs and recs[0]["add"]["player_id"] in {"f_wr", "f_rb"}
    for r in recs:
        assert r["drop"] is not None  # full roster: every add needs a drop
        assert r["add"]["player_id"] in ctx.free_agents
        assert r["drop"]["player_id"] in ctx.active_roster()
        assert r["drop"]["player_id"] not in {"a_qb", "a_rb1", "a_rb2"}  # starters stay


def test_waivers_use_an_ir_move_instead_of_a_drop_when_possible():
    ctx = make_ctx()  # a_inj is on IR status with an open IR slot
    ev = Evaluator(ctx.league, ctx.book, ctx.n_sims, ctx.seed)
    recs = waivers.waivers(ctx, ev)
    assert recs[0]["move_to_ir"]["player_id"] == "a_inj" and recs[0]["drop"] is None


def test_streaming_suggests_a_better_kicker_and_defense():
    slots = {**SLOTS, "K": 1, "DEF": 1}
    rosters = {t: list(r) for t, r in ROSTERS.items()}
    rosters["T0"] = [p for p in rosters["T0"] if p[0] not in ("a_wr3", "a_inj")] + \
        [("a_k", "K", 6), ("a_def", "DEF", 5)]
    extra = [("a_k", "K", 6), ("a_def", "DEF", 5)]
    lg = make_league(slots=slots, rosters=rosters)
    lg.bench_slots = 2
    ctx = build_context(lg, "T0", make_book(extra), players_table(), None, None,
                        season=2026, n_sims=2000, seed=1)
    ev = Evaluator(ctx.league, ctx.book, ctx.n_sims, ctx.seed)
    recs = {r["position"]: r for r in waivers.streaming(ctx, ev)}
    assert recs["K"]["add"]["player_id"] == "f_k" and recs["K"]["week_gain"] == 3
    assert recs["DEF"]["add"]["player_id"] == "f_def" and recs["DEF"]["week_gain"] == 4


# ----------------------------------------------------------------- IR
def test_ir_stash_is_a_labeled_scenario_and_needs_an_open_slot():
    ctx = make_ctx(statuses={INJURED_FA[0]: "IR"})
    ev = Evaluator(ctx.league, ctx.book, ctx.n_sims, ctx.seed)
    stash = ir.stashes(ctx, ev)
    assert [s["player"]["player_id"] for s in stash] == ["f_star"]
    s = stash[0]
    assert s["champion_prob_if_returns"] > s["champion_prob_before"]
    assert "unknown" in s["assumption"] and s["form"]["ppg"] == 20.0
    assert s["drop_when_activated"]["player_id"] in ctx.active_roster()

    full = make_ctx(statuses={INJURED_FA[0]: "IR", "a_inj": "IR"}, reserve={"T0": ["a_inj"]})
    assert full.open_ir_slots() == 0
    assert ir.stashes(full, Evaluator(full.league, full.book, 1000, 0)) == []
    assert ir.move_to_ir(full) == []


def test_move_to_ir_lists_eligible_players():
    ctx = make_ctx()
    assert [m["player"]["player_id"] for m in ir.move_to_ir(ctx)] == ["a_inj"]


# ----------------------------------------------------------------- trades
def _check_trade_legal(ctx, transfers, drops=None):
    base = {t.team_id: list(t.player_ids) for t in ctx.league.teams}
    after = apply_moves(base, transfers, drops=drops or {})  # raises if impossible
    for t in ctx.league.teams:
        active = [p for p in after[t.team_id] if p not in t.reserve]
        assert len(active) <= ctx.league.max_active
        assert len(after[t.team_id]) == len(set(after[t.team_id]))
    moved = [p for p, _, _ in transfers]
    assert len(moved) == len(set(moved))
    assert all(ctx.info(p).position not in ("K", "DEF") for p in moved)


def test_two_team_trades_are_legal_realistic_and_deterministic():
    ctx = make_ctx(statuses={})
    ev = Evaluator(ctx.league, ctx.book, ctx.n_sims, ctx.seed)
    found = trades.two_team(ctx, ev)
    again = trades.two_team(ctx, Evaluator(ctx.league, ctx.book, ctx.n_sims, ctx.seed))
    assert json.dumps(found, sort_keys=True) == json.dumps(again, sort_keys=True)
    assert found, "an RB-for-WR trade with T1 should help both teams"
    assert any(t["partner"]["team_id"] == "T1" and t["win_win"] for t in found)
    for t in found:
        b = t["partner"]["team_id"]
        transfers = [(p["player_id"], "T0", b) for p in t["give"]] + \
            [(p["player_id"], b, "T0") for p in t["get"]]
        _check_trade_legal(ctx, transfers, {b: [p["player_id"] for p in t["partner_drops"]]})
        assert t["me"]["champion_prob_delta"] >= trades.MIN_TITLE_GAIN
        assert t["them"]["champion_prob_delta"] >= -trades.ODDS_TOL
        assert t["them"]["sim_points_delta"] >= -trades.POINTS_TOL
        assert t["partner"]["owner"] in t["message"]
        assert all(p["name"] in t["message"] for p in t["give"] + t["get"])


def test_three_way_trades_are_cycles_and_legal():
    ctx = make_ctx(statuses={})
    ev = Evaluator(ctx.league, ctx.book, ctx.n_sims, ctx.seed)
    for t in trades.three_way(ctx, ev):
        moves = t["moves"]
        assert len(moves) == 3
        assert moves[0]["from"]["team_id"] == "T0" and moves[-1]["to"]["team_id"] == "T0"
        teams = [m["from"]["team_id"] for m in moves]
        assert len(set(teams)) == 3 and teams == [m["to"]["team_id"] for m in moves[-1:]
                                                  + moves[:-1]]
        _check_trade_legal(ctx, [(m["player"]["player_id"], m["from"]["team_id"],
                                  m["to"]["team_id"]) for m in moves])


# ----------------------------------------------------------------- report
def test_report_is_deterministic_and_json_ready():
    r1 = advise(make_ctx(n_sims=2000))
    r2 = advise(make_ctx(n_sims=2000))
    s1 = json.dumps(r1, sort_keys=True)  # raises if anything isn't JSON-serializable
    assert s1 == json.dumps(r2, sort_keys=True)
    assert r1["team"]["team_id"] == "T0" and r1["week"] == 3
    assert set(r1) >= {"start_sit", "waivers", "streaming", "ir", "trades", "odds", "notes"}


def test_messages_never_say_8_percent_to_8_percent():
    from ffproj.advisor.messages import _pcts
    assert _pcts(0.081, 0.084) == "8.1% to 8.4%"
    assert _pcts(0.08, 0.12) == "8% to 12%"
