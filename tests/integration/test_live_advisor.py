"""Integration tests for the advisor on the real league and the real projections.

Unit tests use a tiny synthetic league. These run the whole report on the actual Sleeper
league and check that every recommendation is legal there: lineups fill the platform's
slots with eligible, available players; waiver adds are really free agents; trades only
move players their teams own and fit roster limits. Chat goes through the fake provider,
so no LLM quota is used.

Read-only against DATABASE_URL; skips when it has no projections (e.g. in CI).
"""

import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from ffproj.config import get_settings
from ffproj.db.session import get_engine
from ffproj.simulate.league import SLOT_ELIGIBILITY

pytestmark = pytest.mark.integration

SIMS = 3000  # enough to exercise every path; the real page uses 20,000


@pytest.fixture(scope="module")
def setup():
    from ffproj.api.main import app, get_service
    from ffproj.api.service import Service

    eng = get_engine()
    try:
        with eng.connect() as conn:
            n = conn.execute(text("select count(*) from projections")).scalar()
    except Exception:
        pytest.skip("app database not available")
    if not n:
        pytest.skip("no projections in the app database (run ingest/train/predict first)")

    svc = Service(eng)  # a fresh service: nothing cached from other tests or a dev server
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(get_settings(), "advisor_sims", SIMS)
        mp.setattr(get_settings(), "llm_provider", "fake")
        app.dependency_overrides[get_service] = lambda: svc
        try:
            yield TestClient(app), svc
        finally:
            app.dependency_overrides.pop(get_service, None)


@pytest.fixture(scope="module")
def league(setup):
    return setup[1].league()[0]


@pytest.fixture(scope="module")
def reports(setup, league):
    """The default team's report plus one other team's, so nothing is special-cased."""
    api, _ = setup
    teams = api.get("/advisor/teams").json()
    default = teams["default_team_id"]
    other = next(t["team_id"] for t in teams["teams"] if t["team_id"] != default)
    out = {}
    for tid in (default, other):
        r = api.get(f"/advisor/{tid}")
        assert r.status_code == 200, r.text
        out[tid] = r.json()
    return out


def active(team) -> int:
    if team.roster_size is not None:
        return team.roster_size
    return len(set(team.player_ids) - set(team.reserve))


def test_teams_endpoint_lists_the_league_and_the_configured_team(setup, league):
    api, svc = setup
    body = api.get("/advisor/teams").json()
    assert {t["team_id"] for t in body["teams"]} == {t.team_id for t in league.teams}
    assert body["default_team_id"] == svc.default_team(league)


def test_reports_are_for_the_current_week_and_odds_are_probabilities(reports, league):
    for tid, rep in reports.items():
        assert rep["team"]["team_id"] == tid
        assert rep["week"] == league.current_week
        assert rep["n_sims"] == SIMS
        for p in (rep["odds"]["playoff_prob"], rep["odds"]["champion_prob"]):
            assert p is None or 0 <= p <= 1


def test_best_lineup_is_legal(reports, league):
    for tid, rep in reports.items():
        team = league.team(tid)
        ss = rep["start_sit"]
        assert [s["slot"] for s in ss["best"]] == list(league.starter_slots)
        started = [s["player"]["player_id"] for s in ss["best"] if s["player"]]
        assert len(started) == len(set(started)), "a player starts twice"
        for s in ss["best"]:
            p = s["player"]
            if p is None:
                continue
            assert p["player_id"] in team.player_ids and p["player_id"] not in team.reserve
            assert p["player_id"] not in league.unavailable_now, f"{p['name']} is out"
            assert p["position"] in SLOT_ELIGIBILITY[s["slot"]], (s["slot"], p)
        if ss["projected_current"] is not None:
            assert ss["projected_best"] >= ss["projected_current"] - 1e-6
        for sw in ss["swaps"]:
            assert sw["gain"] > 0


def test_waiver_and_streaming_moves_are_legal(reports, league):
    rostered = {pid for t in league.teams for pid in t.player_ids}
    for tid, rep in reports.items():
        team = league.team(tid)
        for w in rep["waivers"] + rep["streaming"]:
            assert w["add"]["player_id"] not in rostered, f"{w['add']['name']} is rostered"
            room = [w["drop"], w["move_to_ir"]]
            assert sum(x is not None for x in room) + w["uses_open_spot"] == 1, w
            for x in room:
                if x is not None:
                    assert x["player_id"] in team.player_ids
            if w["uses_open_spot"] and league.max_active is not None:
                assert active(team) < league.max_active


def test_trades_move_owned_players_and_fit_roster_limits(reports, league):
    for tid, rep in reports.items():
        me = league.team(tid)
        trades = rep["trades"]
        assert trades["open"] == league.trades_open
        for t in trades["two_team"]:
            them = league.team(t["partner"]["team_id"])
            assert them.team_id != tid
            give = [p["player_id"] for p in t["give"]]
            get = [p["player_id"] for p in t["get"]]
            assert set(give) <= set(me.player_ids) and set(get) <= set(them.player_ids)
            assert all(p["position"] not in ("K", "DEF") for p in t["give"] + t["get"])
            for d in t["partner_drops"]:
                assert d["player_id"] in them.player_ids and d["player_id"] not in get
            if league.max_active is not None:
                assert active(me) - len(give) + len(get) <= league.max_active
                assert (active(them) + len(give) - len(get) - len(t["partner_drops"])
                        <= league.max_active)
            assert t["me"]["champion_prob_delta"] is None or t["me"]["champion_prob_delta"] > 0
        for t in trades["three_way"]:
            partners = [x["team_id"] for x in t["teams"]]  # the two other teams
            ids = [tid, *partners]
            assert len(set(ids)) == 3
            assert len(t["moves"]) == 3
            for m in t["moves"]:
                assert m["from"]["team_id"] != m["to"]["team_id"]
                assert m["player"]["player_id"] in league.team(m["from"]["team_id"]).player_ids
            assert sorted(m["from"]["team_id"] for m in t["moves"]) == sorted(ids)
            assert sorted(m["to"]["team_id"] for m in t["moves"]) == sorted(ids)


def test_drafted_messages_name_the_players_and_read_cleanly(reports):
    same_pct = re.compile(r"(\d+(?:\.\d)?%) to \1\b")
    for rep in reports.values():
        for t in rep["trades"]["two_team"] + rep["trades"]["three_way"]:
            msg = t["message"]
            for p in t["give"] + t["get"]:
                assert p["name"] in msg
            assert not same_pct.search(msg), msg


def test_report_is_cached_per_projection_version(setup, reports):
    api, _ = setup
    tid = next(iter(reports))
    again = api.get(f"/advisor/{tid}").json()
    assert again == reports[tid]  # same object from the cache, same generated_at


def test_unknown_team_is_a_404(setup):
    api, _ = setup
    assert api.get("/advisor/no-such-team").status_code == 404


def test_chat_with_the_fake_provider_answers_from_the_real_report(setup, reports):
    api, svc = setup
    tid = next(iter(reports))
    r = api.post("/advisor/chat", json={"team_id": tid, "message": "Who should I start?"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["provider"] == "fake"
    assert [u["name"] for u in body["tools_used"]] == ["get_recommendations"]
    assert body["reply"].startswith("[fake advisor]")
    swaps = reports[tid]["start_sit"]["swaps"]
    if swaps:
        assert swaps[0]["start"]["name"] in body["reply"]
    else:
        assert "already the best" in body["reply"]
