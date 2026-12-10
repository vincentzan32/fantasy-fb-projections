"""Rate limits: the token buckets themselves (with a fake clock), and how the API charges
them. No network: invalid usernames are refused before any call to Sleeper."""

import time
from collections import OrderedDict

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from ffproj.api import ratelimit
from ffproj.api.main import ADVISOR_COST, app, get_service
from ffproj.api.ratelimit import Limit, RateLimited, RateLimiter
from ffproj.config import get_settings
from ffproj.ingest import league as league_mod
from tests.test_api import AdvisorFakeService, MultiLeagueService


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture
def clock():
    return Clock()


def limiter_with(clock, mine, overall=None, **kw):
    return RateLimiter({"x": (mine, overall)}, clock=clock, **kw)


# ----------------------------------------------------------------- buckets
def test_burst_up_to_capacity_then_refused(clock):
    rl = limiter_with(clock, Limit(3, 30))  # 3 tokens, refilling one every 10 s
    for _ in range(3):
        rl.take("x", "a")
    with pytest.raises(RateLimited) as e:
        rl.take("x", "a")
    assert not e.value.overall
    assert e.value.wait == pytest.approx(10.0) and e.value.retry_after == 10


def test_tokens_refill_with_time_up_to_capacity(clock):
    rl = limiter_with(clock, Limit(3, 30))
    for _ in range(3):
        rl.take("x", "a")
    clock.t += 10                 # one token back
    rl.take("x", "a")
    with pytest.raises(RateLimited):
        rl.take("x", "a")
    clock.t += 3600               # a long break refills to capacity, not beyond
    for _ in range(3):
        rl.take("x", "a")
    with pytest.raises(RateLimited):
        rl.take("x", "a")


def test_a_refused_request_spends_nothing(clock):
    rl = limiter_with(clock, Limit(10, 100))  # 0.1 token/s
    rl.take("x", "a", cost=8)
    with pytest.raises(RateLimited) as e:
        rl.take("x", "a", cost=5)  # 2 left, needs 5: 3 short = 30 s
    assert e.value.wait == pytest.approx(30.0)
    rl.take("x", "a", cost=2)      # the 2 are still there


def test_clients_have_separate_buckets_but_share_the_overall_one(clock):
    rl = limiter_with(clock, Limit(5, 50), Limit(8, 80))
    for _ in range(5):
        rl.take("x", "a")
    with pytest.raises(RateLimited) as e:
        rl.take("x", "a")
    assert not e.value.overall     # a's own bucket is empty
    for _ in range(3):
        rl.take("x", "b")          # b has its own 5, but only 3 are left overall
    with pytest.raises(RateLimited) as e:
        rl.take("x", "b")
    assert e.value.overall and e.value.wait == pytest.approx(10.0)
    with pytest.raises(RateLimited):
        rl.take("x", "c")          # a new client too: the site as a whole is at its cap
    clock.t += 10
    rl.take("x", "c")
    # b's refusals didn't touch its own bucket: 2 left of 5 after one more token refill
    clock.t += 30
    rl.take("x", "b", cost=2)


def test_cost_above_capacity_is_capped_so_it_can_still_succeed(clock):
    rl = limiter_with(clock, Limit(3, 30))
    rl.take("x", "a", cost=50)     # takes the whole bucket instead of never succeeding
    with pytest.raises(RateLimited):
        rl.take("x", "a")


def test_least_recently_used_buckets_are_forgotten_past_the_cap(clock):
    rl = limiter_with(clock, Limit(1, 100), max_buckets=2)
    rl.take("x", "a")
    rl.take("x", "b")
    rl.take("x", "c")              # a is forgotten: it starts again with a full bucket
    rl.take("x", "a")
    with pytest.raises(RateLimited):
        rl.take("x", "c")          # c (recent) is still remembered


def test_messages_and_retry_after():
    assert RateLimited("chat", 0.2, False).retry_after == 1
    assert RateLimited("chat", 0.2, False).message() == (
        "That's a lot of questions for the Advisor. Try again in 1 second.")
    assert RateLimited("league", 44.1, False).message().endswith("Try again in 45 seconds.")
    assert RateLimited("compute", 61, True).message() == (
        "The site is busy right now. Try again in 2 minutes.")


def test_sims_cost():
    assert [ratelimit.sims_cost(n) for n in (500, 10_000, 10_001, 50_000)] == [1, 1, 2, 5]


# ----------------------------------------------------------------- who is the client
def _request(headers=None, host="10.0.0.9"):
    return Request({"type": "http", "method": "GET", "path": "/", "query_string": b"",
                    "headers": [(k.lower().encode(), v.encode())
                                for k, v in (headers or {}).items()],
                    "client": (host, 50000)})


def test_client_is_the_connection_address_by_default(monkeypatch):
    monkeypatch.setattr(get_settings(), "client_ip_header", "")
    # Without CLIENT_IP_HEADER a header the caller sends is ignored (it could be anything).
    assert ratelimit.client_id(_request({"X-Real-IP": "1.2.3.4"})) == "10.0.0.9"


def test_client_from_the_proxy_header(monkeypatch):
    monkeypatch.setattr(get_settings(), "client_ip_header", "x-real-ip")
    assert ratelimit.client_id(_request({"X-Real-IP": "1.2.3.4"})) == "1.2.3.4"
    assert ratelimit.client_id(_request()) == "10.0.0.9"  # header missing: the connection
    monkeypatch.setattr(get_settings(), "client_ip_header", "X-Forwarded-For")
    # A list: the last address is the one our proxy added; earlier ones came from the caller.
    assert ratelimit.client_id(_request({"X-Forwarded-For": "6.6.6.6, 1.2.3.4"})) == "1.2.3.4"


# ----------------------------------------------------------------- the API
def tight(monkeypatch, **limits):
    """Shrink some limits for a test (the rest keep their real values)."""
    monkeypatch.setattr(ratelimit.limiter, "limits", {**ratelimit.LIMITS, **limits})


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setattr(get_settings(), "advisor_sims", 1000)
    monkeypatch.setattr(get_settings(), "llm_provider", "fake")
    monkeypatch.setattr(get_settings(), "rate_limits", True)
    monkeypatch.setattr(get_settings(), "client_ip_header", "")
    monkeypatch.setattr(ratelimit.limiter, "clock", lambda: 1000.0)  # no refills mid-test
    monkeypatch.setattr(league_mod, "_cache", OrderedDict())          # no leagues cached
    svc = MultiLeagueService()
    app.dependency_overrides[get_service] = lambda: svc
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_every_route_but_health_has_the_general_limit(api, monkeypatch):
    tight(monkeypatch, api=(Limit(3, 300), None))
    for _ in range(3):
        assert api.get("/projections").status_code == 200
    r = api.get("/players/search", params={"q": "wr"})
    assert r.status_code == 429
    assert r.json()["detail"] == "You're making requests very quickly. Try again in 2 minutes."
    assert r.headers["Retry-After"] == "100"   # one token every 100 s
    assert all(api.get("/health").status_code == 200 for _ in range(20))


def test_rate_limits_off(api, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limits", False)
    tight(monkeypatch, api=(Limit(1, 300), None))
    assert all(api.get("/projections").status_code == 200 for _ in range(5))


def test_each_proxy_reported_client_gets_its_own_bucket(api, monkeypatch):
    monkeypatch.setattr(get_settings(), "client_ip_header", "x-real-ip")
    tight(monkeypatch, api=(Limit(2, 300), None))
    alice, bob = {"X-Real-IP": "203.0.113.1"}, {"X-Real-IP": "203.0.113.2"}
    codes = [api.get("/projections", headers=alice).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert api.get("/projections", headers=bob).status_code == 200


def test_simulations_cost_by_size(api, monkeypatch):
    tight(monkeypatch, compute=(Limit(6, 600), None))
    big = {"n_sims": 50_000}       # 5 units
    assert api.get("/league/playoff-odds", params=big).status_code == 200
    r = api.get("/league/playoff-odds", params=big)
    assert r.status_code == 429 and "simulations" in r.json()["detail"]
    assert api.get("/league/playoff-odds", params={"n_sims": 5000}).status_code == 200
    trade = {"team_a": "T0", "team_b": "T1", "a_gives": ["a_wr1"], "b_gives": ["b_wr1"],
             "n_sims": 500}
    assert api.post("/trade/evaluate", json=trade).status_code == 429  # the budget is shared


def test_only_a_fresh_advisor_report_costs_compute(api, monkeypatch):
    tight(monkeypatch, compute=(Limit(ADVISOR_COST, 600), None))
    assert api.get("/advisor/T0").status_code == 200    # computed: the budget is spent
    assert api.get("/advisor/T0").status_code == 200    # cached: free
    r = api.get("/advisor/T1")                          # another team: computed again
    assert r.status_code == 429 and r.headers["Retry-After"] == "600"


def test_only_leagues_we_must_fetch_cost_league_tokens(api, monkeypatch):
    tight(monkeypatch, league=(Limit(2, 600), None))
    q = {"league": "sleeper:42"}   # never cached by the fake service: each load counts
    assert [api.get("/league", params=q).status_code for _ in range(3)] == [200, 200, 429]
    # The site's own league and the demo never call a platform on a visitor's behalf.
    assert api.get("/league").status_code == 200
    assert api.get("/league/owners", params={"league": "demo"}).status_code == 200


def test_cached_leagues_are_free(api, monkeypatch):
    tight(monkeypatch, league=(Limit(1, 600), None))
    monkeypatch.setattr(MultiLeagueService, "league_cached", lambda self, key: True)
    q = {"league": "sleeper:42"}
    assert all(api.get("/league", params=q).status_code == 200 for _ in range(4))


def test_sleeper_lookups_count_even_when_invalid(api, monkeypatch):
    tight(monkeypatch, league=(Limit(2, 600), None))
    codes = [api.get("/connect/sleeper/no%20spaces!").status_code for _ in range(3)]
    assert codes == [400, 400, 429]


def test_chat_questions_are_limited(api, monkeypatch):
    tight(monkeypatch, chat=(Limit(2, 3600), Limit(300, 86400)))
    ask = {"team_id": "T0", "message": "any waiver pickups?"}
    codes = [api.post("/advisor/chat", json=ask).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_chat_without_a_key_does_not_spend_the_budget(monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limits", True)
    monkeypatch.setattr(get_settings(), "llm_provider", "gemini")
    monkeypatch.setattr(get_settings(), "gemini_api_key", "")
    tight(monkeypatch, chat=(Limit(1, 3600), None))
    app.dependency_overrides[get_service] = AdvisorFakeService
    try:
        c = TestClient(app)
        ask = {"team_id": "T0", "message": "hi"}
        assert [c.post("/advisor/chat", json=ask).status_code for _ in range(3)] == [503] * 3
    finally:
        app.dependency_overrides.clear()


def test_which_leagues_count_as_cached(monkeypatch):
    monkeypatch.setattr(get_settings(), "league_platform", "sleeper")
    monkeypatch.setattr(get_settings(), "league_id", "777")
    monkeypatch.setattr(league_mod, "_cache", OrderedDict())
    svc = AdvisorFakeService()     # season 2026
    assert svc.league_cached(None) and svc.league_cached("demo")
    assert svc.league_cached("sleeper:777")        # the site's own league
    assert not svc.league_cached("sleeper:42") and not svc.league_cached("nonsense")
    league_mod._cache[("sleeper:42", 2026)] = (time.time(), None)
    assert svc.league_cached(" Sleeper:42 ")       # keys are compared normalized
    league_mod._cache[("sleeper:42", 2026)] = (time.time() - league_mod.CACHE_TTL - 1, None)
    assert not svc.league_cached("sleeper:42")     # expired: the next load fetches again


# ------------------------------------------------------- shared (Postgres) limits, db tests
@pytest.mark.db
def test_shared_limit_holds_across_instances_and_refusals_are_free(db_engine):
    from sqlalchemy import text

    from ffproj.api.ratelimit import SHARED_LIMITS, shared_take
    per_client = SHARED_LIMITS["chat"][0]
    now = 1_000_000.0
    for _ in range(int(per_client.capacity)):
        shared_take(db_engine, "chat", "1.2.3.4", now=now)
    with pytest.raises(RateLimited) as e:
        shared_take(db_engine, "chat", "1.2.3.4", now=now)
    assert not e.value.overall
    assert 0 < e.value.wait <= per_client.per_seconds
    # The refused request rolled back: both counters still read exactly the capacity.
    with db_engine.connect() as conn:
        counts = dict(conn.execute(text("select key, count from rate_counts")).all())
    assert counts == {"chat:1.2.3.4": per_client.capacity, "chat:*": per_client.capacity}
    # Another address still gets through; the next window starts fresh.
    shared_take(db_engine, "chat", "5.6.7.8", now=now)
    shared_take(db_engine, "chat", "1.2.3.4", now=now + per_client.per_seconds)


@pytest.mark.db
def test_shared_overall_cap_stops_everyone(db_engine, monkeypatch):
    from ffproj.api import ratelimit
    monkeypatch.setitem(ratelimit.SHARED_LIMITS, "compute",
                        (ratelimit.Limit(100, 600), ratelimit.Limit(10, 86_400)))
    ratelimit.shared_take(db_engine, "compute", "a", cost=6, now=0)
    with pytest.raises(RateLimited) as e:
        ratelimit.shared_take(db_engine, "compute", "b", cost=6, now=1)
    assert e.value.overall
    ratelimit.shared_take(db_engine, "compute", "b", cost=4, now=2)  # exactly fills it
