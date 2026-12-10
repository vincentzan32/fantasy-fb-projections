"""Rate limits: token buckets per client IP, plus one shared bucket per kind of work.

Anyone can open the site, and some requests are expensive for us or for someone else:
Monte Carlo simulations use our CPU, loading a league we haven't cached makes the server
call Sleeper or ESPN, and chat spends the Gemini quota. So each kind of work has a budget.

A token bucket holds up to `capacity` tokens and refills at a steady rate (all of them in
`per_seconds`). A request spends tokens; if there aren't enough, it gets 429 Too Many
Requests with a Retry-After header saying when there will be. Bursts up to the capacity are
fine, which suits people clicking around, while a script is held to the refill rate.

Every request is checked against two buckets: the client's own, and (for most kinds) an
overall one shared by everybody. The client's bucket keeps one person from crowding out the
rest; the overall one caps the total even if the work arrives from many addresses.

The buckets live in this process's memory. On a serverless host (Vercel) the app runs as
many short-lived instances, each with its own memory, so with SHARED_RATE_LIMITS=true the
two kinds that cost real money or quota, compute and chat, are also counted in Postgres
(fixed windows, `shared_take`), which every instance sees.
"""

import math
import random
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request
from sqlalchemy import Engine, text

from ffproj.config import get_settings


@dataclass(frozen=True)
class Limit:
    """A bucket of `capacity` tokens that refills completely in `per_seconds`."""
    capacity: float
    per_seconds: float

    @property
    def rate(self) -> float:
        """Tokens added per second."""
        return self.capacity / self.per_seconds


# kind -> (each client's bucket, the overall bucket or None). Costs are in main.py.
# "compute" is counted in units of ~10,000 simulated seasons, about half a second of CPU:
# playoff odds and trades cost n_sims / 10,000 (rounded up) and a fresh Advisor report 5.
LIMITS: dict[str, tuple[Limit, Limit | None]] = {
    # Every request except /health. Generous: a busy person makes a few hundred in 5 min.
    "api": (Limit(1200, 300), None),
    # Simulations. A client: 100 units (~50 s of CPU) per 10 min; everyone: 600.
    "compute": (Limit(100, 600), Limit(600, 600)),
    # Loading a league we haven't cached, or listing a Sleeper user's leagues: each is a
    # few calls to Sleeper/ESPN. Sleeper asks for under 1,000 calls a minute per IP; the
    # overall cap of 200 per 10 min keeps the whole site near 100.
    "league": (Limit(20, 600), Limit(200, 600)),
    # Chat questions (up to two LLM calls each). Protects the Gemini quota.
    "chat": (Limit(20, 3600), Limit(300, 86400)),
}

MESSAGES = {
    "api": "You're making requests very quickly",
    "compute": "That's a lot of simulations in a short time",
    "league": "That's a lot of different leagues in a short time",
    "chat": "That's a lot of questions for the Advisor",
}

OVERALL = "*"  # the client name of the shared buckets


class RateLimited(Exception):
    def __init__(self, kind: str, wait: float, overall: bool):
        super().__init__(f"{kind}: retry in {wait:.1f}s")
        self.kind, self.wait, self.overall = kind, wait, overall

    @property
    def retry_after(self) -> int:
        """Whole seconds until the request would succeed, for the Retry-After header."""
        return max(1, math.ceil(self.wait))

    def message(self) -> str:
        first = ("The site is busy right now" if self.overall
                 else MESSAGES.get(self.kind, "Too many requests"))
        return f"{first}. Try again in {_duration(self.retry_after)}."


def _duration(seconds: int) -> str:
    if seconds < 60:
        return f"{seconds} second{'s' if seconds != 1 else ''}"
    minutes = math.ceil(seconds / 60)
    return f"{minutes} minute{'s' if minutes != 1 else ''}"


class RateLimiter:
    """Token buckets keyed by (kind, client). Thread-safe: FastAPI runs plain `def`
    endpoints on a thread pool.

    A bucket is stored as (tokens, when last updated) and refilled lazily when next used,
    so idle clients cost nothing. At most `max_buckets` are kept: past that the least
    recently used is forgotten (a forgotten client starts again with a full bucket, and the
    overall bucket still caps the total).
    """

    def __init__(self, limits: dict[str, tuple[Limit, Limit | None]] | None = None,
                 clock=time.monotonic, max_buckets: int = 10_000):
        self.limits = LIMITS if limits is None else limits
        self.clock = clock
        self.max_buckets = max_buckets
        self._buckets: OrderedDict[tuple[str, str], tuple[float, float]] = OrderedDict()
        self._lock = threading.Lock()

    def _tokens(self, key: tuple[str, str], limit: Limit, now: float) -> float:
        tokens, last = self._buckets.get(key, (limit.capacity, now))
        return min(limit.capacity, tokens + (now - last) * limit.rate)

    def take(self, kind: str, client: str, cost: float = 1) -> None:
        """Spend `cost` tokens from the client's bucket and the overall one. If either is
        short, raise RateLimited and spend nothing, so a refused request is free."""
        mine, overall = self.limits[kind]
        buckets = [((kind, client), mine)]
        if overall is not None:
            buckets.append(((kind, OVERALL), overall))
        now = self.clock()
        with self._lock:
            after, short = [], []
            for key, limit in buckets:
                need = min(cost, limit.capacity)  # never ask for more than a bucket holds
                tokens = self._tokens(key, limit, now)
                if tokens < need:
                    short.append(((need - tokens) / limit.rate, key[1] == OVERALL))
                after.append((key, tokens - need))
            if short:
                wait, is_overall = max(short)
                raise RateLimited(kind, wait, is_overall)
            for key, tokens in after:
                self._buckets[key] = (tokens, now)
                self._buckets.move_to_end(key)
            while len(self._buckets) > self.max_buckets:
                self._buckets.popitem(last=False)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


limiter = RateLimiter()


def client_id(request: Request) -> str:
    """The address a request is counted against.

    Behind a proxy every request arrives from the proxy, so CLIENT_IP_HEADER names the
    header the proxy writes the caller's IP into (X-Real-IP on Railway). Set it only behind
    a proxy that overwrites that header: otherwise callers could send their own value and
    get a fresh bucket each time (the overall buckets would still hold). With a list of
    addresses (X-Forwarded-For), the last one is the one our proxy added.
    """
    header = get_settings().client_ip_header
    if header:
        ip = request.headers.get(header, "").split(",")[-1].strip()
        if ip:
            return ip
    return request.client.host if request.client else "unknown"


def check(request: Request, kind: str, cost: float = 1) -> None:
    """Charge a request `cost` tokens of `kind`, or answer 429 with Retry-After.
    RATE_LIMITS=false turns every limit off (used by the end-to-end tests)."""
    if not get_settings().rate_limits:
        return
    client = client_id(request)
    try:
        limiter.take(kind, client, cost)
        if kind in SHARED_LIMITS and get_settings().shared_rate_limits:
            from ffproj.db.session import get_engine
            shared_take(get_engine(), kind, client, cost)
    except RateLimited as e:
        raise HTTPException(429, e.message(), headers={"Retry-After": str(e.retry_after)}) from e


def sims_cost(n_sims: int) -> int:
    """Compute units for a simulation: one per 10,000 simulated seasons, rounded up."""
    return max(1, math.ceil(n_sims / 10_000))


def limit(kind: str, cost: float = 1):
    """A FastAPI dependency charging every request to a route `cost` tokens of `kind`."""
    def charge(request: Request) -> None:
        check(request, kind, cost)
    return Depends(charge)


# ----------------------------------------------------------------- shared (Postgres) limits
# (per client, overall) per kind, in fixed windows. The overall compute cap is per day: on
# Vercel's free plan, using up the month's CPU allowance pauses the whole site, and 600
# units (about 5 minutes of simulation) a day stays well inside it.
SHARED_LIMITS = {
    "compute": (Limit(100, 600), Limit(600, 86_400)),
    "chat": (Limit(20, 3600), Limit(300, 86_400)),
}
_UPSERT = text(
    "insert into rate_counts (key, window_start, count) values (:k, :w, :n) "
    "on conflict (key, window_start) do update set count = rate_counts.count + :n "
    "returning count")


def shared_take(engine: Engine, kind: str, client: str, cost: float = 1,
                now: float | None = None) -> None:
    """Count `cost` units of `kind` for `client` in Postgres, or raise RateLimited.

    Both counters (the client's and the overall one) are incremented in one transaction;
    if either goes over, the exception rolls the transaction back, so a refused request
    costs nothing. Windows are fixed (they reset on the hour, the day, ...), which is
    coarser than a token bucket but needs one row per key per window.
    """
    now = time.time() if now is None else now
    per_client, overall = SHARED_LIMITS[kind]
    with engine.begin() as conn:
        refused = []
        for key, lim, is_overall in ((f"{kind}:{client}"[:80], per_client, False),
                                     (f"{kind}:{OVERALL}", overall, True)):
            start = int(now // lim.per_seconds * lim.per_seconds)
            count = conn.execute(_UPSERT, {"k": key, "w": start,
                                           "n": min(cost, lim.capacity)}).scalar_one()
            if count > lim.capacity:
                refused.append((start + lim.per_seconds - now, is_overall))
        if refused:
            wait, is_overall = max(refused)
            raise RateLimited(kind, wait, is_overall)  # rolls back the increments
        if random.random() < 0.01:  # now and then, drop windows that have long ended
            conn.execute(text("delete from rate_counts where window_start < :old"),
                         {"old": int(now) - 2 * 86_400})
