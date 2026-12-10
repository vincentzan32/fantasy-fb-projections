"""API tests with an in-memory fake service (no database or ESPN needed)."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import tests.test_advisor as ta
from ffproj.api.main import app, get_service
from ffproj.api.service import Service
from ffproj.config import get_settings
from tests.test_simulate import _league


class FakeService(Service):
    def __init__(self):
        super().__init__(None)
        self.league_obj, raw_book = _league()
        self._b = {}
        for w, df in raw_book.items():
            df = df.copy()
            df["player_name"] = df.index
            df["team"], df["opponent"] = "AAA", "BBB"
            self._b[w] = df

    def projection_status(self):
        return 2026, sorted(self._b), "test-model", "2026-12-09"

    def book(self):
        return 2026, self._b

    def players(self):
        ids = [p for t in self.league_obj.teams for p in t.player_ids]
        return pd.DataFrame({"gsis_id": ids, "name": ids,
                             "position": [i.split("-")[1] for i in ids]})

    def recent_games(self, player_id, n=8):
        return [{"season": 2026, "week": 12, "opponent": "CCC", "points": 14.2}]

    def league(self):
        return self.league_obj, []

    def directory(self):
        return None

    def form(self, season):
        return pd.DataFrame(columns=["player_id", "season", "games", "ppg", "last_week"])


@pytest.fixture
def client():
    app.dependency_overrides[get_service] = FakeService
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_meta_and_health(client):
    assert client.get("/health").json() == {"status": "ok"}
    m = client.get("/meta").json()
    assert m["next_week"] == 13 and m["model_version"] == "test-model"


def test_projection_endpoints(client):
    r = client.get("/players/T3-WR/projection").json()
    assert r["projection"]["week"] == 13
    assert set(r["projection"]["quantiles"]) == {"0.05", "0.10", "0.25", "0.50", "0.75",
                                                  "0.90", "0.95"}
    assert [u["week"] for u in r["upcoming"]] == [13, 14]
    assert client.get("/players/nobody/projection").status_code == 404
    top = client.get("/projections", params={"position": "WR", "limit": 2}).json()
    assert [p["player_id"] for p in top] == ["T3-WR", "T2-WR"]
    assert client.get("/projections", params={"week": 3}).status_code == 404


def test_search(client):
    hits = client.get("/players/search", params={"q": "t3-"}).json()
    assert {h["player_id"] for h in hits} == {"T3-QB", "T3-RB", "T3-WR", "T3-TE"}


@pytest.mark.parametrize("q,expected", [
    ("jamarr", "T0-WR"),          # apostrophe ignored
    ("JA'MARR CHASE", "T0-WR"),   # case ignored
    ("marr cha", "T0-WR"),        # partial words, any order
    ("chase ja", "T0-WR"),
    ("amonra", "T1-WR"),          # hyphen ignored
    ("st brown", "T1-WR"),        # period ignored
    ("brown amon", "T1-WR"),
    ("jc", "T0-WR"),              # initials
    ("arsb", "T1-WR"),
])
def test_search_is_forgiving(q, expected):
    svc = FakeService()
    for df in svc._b.values():
        df.loc["T0-WR", "player_name"] = "Ja'Marr Chase"
        df.loc["T1-WR", "player_name"] = "Amon-Ra St. Brown"
    assert [h["player_id"] for h in svc.search(q)] == [expected]


def test_search_week_filter_and_team_token():
    svc = FakeService()
    svc._b[14] = svc._b[14].drop(index="T3-WR")      # T3-WR has no week-14 game
    assert "T3-WR" not in {h["player_id"] for h in svc.search("t3", week=14)}
    assert "T3-WR" in {h["player_id"] for h in svc.search("t3", week=13)}
    # "aaa" is every player's team in the fake book; "wr" narrows to receivers
    assert {h["position"] for h in svc.search("aaa wr")} == {"WR"}
    # a position word filters only: "wr" must not match a TE named Wright
    for df in svc._b.values():
        df.loc["T2-TE", "player_name"] = "Brock Wright"
    assert "T2-TE" not in {h["player_id"] for h in svc.search("wr")}


def test_startsit(client):
    r = client.get("/startsit", params={"a": "T3-WR", "b": "T0-WR", "n_sims": 2000}).json()
    assert r["p_a"] > 0.5 and r["p_a"] + r["p_b"] == pytest.approx(1.0)
    again = client.get("/startsit", params={"a": "T3-WR", "b": "T0-WR", "n_sims": 2000}).json()
    assert again["p_a"] == r["p_a"]  # fixed seed -> stable answer
    assert client.get("/startsit", params={"a": "T3-WR", "b": "zzz"}).status_code == 404


def test_league_odds_and_trade(client):
    info = client.get("/league").json()
    assert len(info["teams"]) == 4
    odds = client.get("/league/playoff-odds", params={"n_sims": 1000}).json()
    assert sum(t["playoff_prob"] for t in odds["teams"]) == pytest.approx(2)
    trade = client.post("/trade/evaluate", json={
        "team_a": "T0", "team_b": "T3", "a_gives": ["T0-WR"], "b_gives": ["T3-WR"],
        "n_sims": 1000}).json()
    assert trade["team_a"]["ros_points_delta"] > 0
    bad = client.post("/trade/evaluate", json={
        "team_a": "T0", "team_b": "T3", "a_gives": ["T3-QB"], "b_gives": ["T3-WR"]})
    assert bad.status_code == 400


def test_league_owners_maps_every_rostered_player(advisor_client):
    r = advisor_client.get("/league/owners").json()
    assert r["my_team_id"] == "T2"  # MY_TEAM, matched on the manager's name
    assert {t["team_id"] for t in r["teams"]} == {"T0", "T1", "T2", "T3"}
    lg = AdvisorFakeService().league()[0]
    for t in lg.teams:
        assert all(r["owners"][p] == t.team_id for p in t.player_ids)  # IR players too
    assert ta.INJURED_FA[0] not in r["owners"]  # free agents are absent


# ----------------------------------------------------------------- advisor
class AdvisorFakeService(Service):
    """The advisor unit tests' 4-team league (bench, IR slot, free agents, an injured
    player, a set lineup) behind the real Service methods."""

    def __init__(self):
        super().__init__(None)
        current = ["a_qb", "a_rb1", "a_rb2", "a_wr1", "a_wr2", "a_te", "a_wr3"]
        self.lg = ta.make_league(starters={"T0": current})
        self.b = ta.make_book()

    def projection_status(self):
        return 2026, sorted(self.b), "test-model", "2026-12-09"

    def book(self):
        self._book_key = (2026, tuple(sorted(self.b)), "test-model", "2026-12-09")
        return 2026, self.b

    def players(self):
        return ta.players_table()

    def league(self):
        return self.lg, []

    def directory(self):
        return ta.directory({"a_inj": "IR", ta.INJURED_FA[0]: "IR"})

    def form(self, season):
        return ta.form_table()


@pytest.fixture
def advisor_client(monkeypatch):
    monkeypatch.setattr(get_settings(), "advisor_sims", 2000)
    monkeypatch.setattr(get_settings(), "my_team", "OWNER2")
    app.dependency_overrides[get_service] = AdvisorFakeService
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_advisor_teams_defaults_to_my_team(advisor_client):
    r = advisor_client.get("/advisor/teams").json()
    assert r["default_team_id"] == "T2"  # matched on the manager's name, any case
    assert [t["team_id"] for t in r["teams"]] == ["T0", "T1", "T2", "T3"]


def test_advisor_report(advisor_client):
    r = advisor_client.get("/advisor/T0")
    assert r.status_code == 200
    rep = r.json()
    assert rep["team"]["team_id"] == "T0" and rep["projection_version"] == "test-model"
    assert [(s["start"]["player_id"], s["bench"]["player_id"])
            for s in rep["start_sit"]["swaps"]] == [("a_rb3", "a_wr3")]
    assert rep["waivers"] and rep["ir"]["move_to_ir"][0]["player"]["player_id"] == "a_inj"
    assert rep["ir"]["stashes"][0]["player"]["player_id"] == ta.INJURED_FA[0]
    for t in rep["trades"]["three_way"]:
        assert {"from", "to", "player"} <= set(t["moves"][0])
    again = advisor_client.get("/advisor/T0").json()
    strip = ("generated_at", "seconds")
    same = {k: v for k, v in rep.items() if k not in strip}
    assert same == {k: v for k, v in again.items() if k not in strip}


def test_advisor_unknown_team_is_404(advisor_client):
    assert advisor_client.get("/advisor/T9").status_code == 404


def test_advisor_without_projections_is_503(monkeypatch):
    class Empty(AdvisorFakeService):
        def book(self):
            self._book_key = None
            return None, {}

    app.dependency_overrides[get_service] = Empty
    try:
        r = TestClient(app).get("/advisor/T0")
        assert r.status_code == 503 and "predict" in r.json()["detail"]
    finally:
        app.dependency_overrides.clear()


def test_advisor_works_on_a_bare_league(client, monkeypatch):
    """No bench/IR info, no free agents, no lineup, no bracket: still a valid report."""
    monkeypatch.setattr(get_settings(), "advisor_sims", 1000)
    r = client.get("/advisor/T0")
    assert r.status_code == 200
    assert r.json()["start_sit"]["alerts"]  # says it couldn't read the current lineup


def test_advisor_cache_reuses_reports():
    svc = AdvisorFakeService()
    get_settings().advisor_sims, old = 1000, get_settings().advisor_sims
    try:
        first = svc.advice("T0")
        assert svc.advice("T0") is first           # same projections + league: cached
        svc.lg.teams[0].wins += 1                   # league changed: recomputed
        assert svc.advice("T0") is not first
    finally:
        get_settings().advisor_sims = old
