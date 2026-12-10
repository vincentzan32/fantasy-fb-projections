"""API tests with an in-memory fake service (no database or ESPN needed)."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from ffproj.api.main import app, get_service
from ffproj.api.service import Service
from tests.test_simulate import _league


class FakeService(Service):
    def __init__(self):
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
