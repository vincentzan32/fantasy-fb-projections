import pandas as pd
import pytest
from sqlalchemy import text

from ffproj.db.models import Game
from ffproj.db.upsert import upsert_df

pytestmark = pytest.mark.db


def _games(home_score):
    return pd.DataFrame({
        "game_id": ["2024_01_A_B", "2024_01_C_D"], "season": [2024, 2024], "week": [1, 1],
        "game_type": ["REG", "REG"], "home_team": ["B", "D"], "away_team": ["A", "C"],
        "home_score": [home_score, None], "spread_line": [3.5, float("nan")],
    })


def test_upsert_is_idempotent_and_updates_in_place(db_engine):
    upsert_df(db_engine, Game.__table__, _games(21), ["game_id"])
    upsert_df(db_engine, Game.__table__, _games(21), ["game_id"])
    with db_engine.connect() as conn:
        assert conn.execute(text("select count(*) from games")).scalar() == 2

    # A stat correction arrives: same key, new value -> updated, not duplicated.
    upsert_df(db_engine, Game.__table__, _games(24), ["game_id"])
    with db_engine.connect() as conn:
        rows = conn.execute(text("select game_id, home_score, spread_line from games "
                                 "order by game_id")).all()
    assert rows == [("2024_01_A_B", 24, 3.5), ("2024_01_C_D", None, None)]  # NaN -> NULL


def test_upsert_chunks_large_frames(db_engine):
    n = 25_000  # 6 columns -> 10k rows per chunk -> 3 chunks
    df = pd.DataFrame({"game_id": [f"g{i}" for i in range(n)], "season": 2024, "week": 1,
                       "game_type": "REG", "home_team": "B", "away_team": "A"})
    assert upsert_df(db_engine, Game.__table__, df, ["game_id"]) == n
    with db_engine.connect() as conn:
        assert conn.execute(text("select count(*) from games")).scalar() == n
