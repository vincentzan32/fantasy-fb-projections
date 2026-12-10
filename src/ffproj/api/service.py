"""Data access for the API. Projections are read from Postgres and cached in memory until the
weekly job writes a newer batch (detected via max(created_at))."""

import threading

import pandas as pd
from sqlalchemy import Engine, text

from ffproj.config import get_settings
from ffproj.ingest.league import demo_league, fetch_league
from ffproj.models.predict import load_book
from ffproj.simulate.engine import QCOLS


class Service:
    def __init__(self, engine: Engine):
        self.engine = engine
        self._lock = threading.Lock()
        self._book_key = None
        self._book: dict[int, pd.DataFrame] = {}
        self._players: pd.DataFrame | None = None

    # ------------------------------------------------------------------ basics
    def _scalar(self, sql: str, **params):
        with self.engine.connect() as conn:
            return conn.execute(text(sql), params).scalar()

    def projection_status(self) -> tuple[int | None, list[int], str | None, str | None]:
        """(season, weeks with projections, model_version, updated_at) of the stored batch."""
        with self.engine.connect() as conn:
            row = conn.execute(text(
                "select season, max(model_version), max(created_at) from projections "
                "group by season order by season desc limit 1")).first()
            if row is None:
                return None, [], None, None
            weeks = [r[0] for r in conn.execute(text(
                "select distinct week from projections where season = :s order by week"),
                {"s": row[0]})]
        return int(row[0]), weeks, row[1], str(row[2])

    def players(self) -> pd.DataFrame:
        if self._players is None:
            with self.engine.connect() as conn:
                self._players = pd.read_sql("select * from players", conn)
        return self._players

    # ------------------------------------------------------------------ projections
    def book(self) -> tuple[int | None, dict[int, pd.DataFrame]]:
        season, weeks, version, updated = self.projection_status()
        key = (season, tuple(weeks), version, updated)
        with self._lock:
            if key != self._book_key:
                self._book = load_book(self.engine, season, weeks) if season else {}
                self._book_key = key
        return season, self._book

    def week_or_next(self, week: int | None) -> tuple[int, int, pd.DataFrame]:
        season, book = self.book()
        if not book:
            raise LookupError("no projections stored yet: run scripts/predict.py")
        w = week if week is not None else min(book)
        if w not in book:
            raise LookupError(f"no projections for week {w} (available: {sorted(book)})")
        return season, w, book[w]

    @staticmethod
    def to_projection(pid: str, row: pd.Series, season: int, week: int) -> dict:
        return {
            "player_id": pid, "name": row.get("player_name"), "position": row["position"],
            "team": row.get("team"), "opponent": row.get("opponent"),
            "season": season, "week": week, "mean": round(float(row["mean"]), 2),
            "quantiles": {c[1:]: round(float(row[c]), 2) for c in QCOLS},
        }

    def recent_games(self, player_id: str, n: int = 8) -> list[dict]:
        with self.engine.connect() as conn:
            rows = conn.execute(text(
                "select season, week, opponent, fantasy_points_ppr from player_weeks "
                "where player_id = :p and season_type = 'REG' "
                "order by season desc, week desc limit :n"), {"p": player_id, "n": n}).all()
        return [{"season": r[0], "week": r[1], "opponent": r[2], "points": r[3]}
                for r in reversed(rows)]

    def search(self, q: str, limit: int = 20) -> list[dict]:
        """Players with projections whose name contains `q` (case-insensitive)."""
        season, book = self.book()
        if not book:
            return []
        latest = pd.concat([b for b in book.values() if not b.empty])
        latest = latest[~latest.index.duplicated()]
        hits = latest[latest["player_name"].fillna("").str.contains(q, case=False,
                                                                    regex=False)]
        hits = hits.sort_values("mean", ascending=False).head(limit)
        return [{"player_id": pid, "name": r["player_name"], "position": r["position"],
                 "team": r["team"]} for pid, r in hits.iterrows()]

    # ------------------------------------------------------------------ league
    def league(self):
        season, book = self.book()
        if get_settings().league_platform == "demo":
            if not book:
                raise RuntimeError("no projections stored yet")
            return demo_league(book, season), []
        return fetch_league(self.players(), season=season)
