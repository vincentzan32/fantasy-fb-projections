"""Idempotent bulk upsert: INSERT ... ON CONFLICT (natural key) DO UPDATE.

Re-running ingest updates rows in place (picking up late stat corrections) instead of
duplicating them.
"""

import numpy as np
import pandas as pd
from sqlalchemy import Engine, Table
from sqlalchemy.dialects.postgresql import insert

# Postgres allows at most 65,535 bind parameters per statement (rows x columns).
MAX_PARAMS = 60_000


def upsert_df(engine: Engine, table: Table, df: pd.DataFrame, conflict_cols: list[str]) -> int:
    """Upsert every row of `df` into `table`. Returns the number of rows sent."""
    if df.empty:
        return 0
    chunk_size = max(1, MAX_PARAMS // len(df.columns))
    records = _to_records(df)
    update_cols = [c for c in df.columns if c not in conflict_cols]
    with engine.begin() as conn:  # one transaction: all-or-nothing
        for start in range(0, len(records), chunk_size):
            chunk = records[start:start + chunk_size]
            stmt = insert(table).values(chunk)
            if update_cols:
                stmt = stmt.on_conflict_do_update(
                    index_elements=conflict_cols,
                    set_={c: stmt.excluded[c] for c in update_cols},
                )
            else:
                stmt = stmt.on_conflict_do_nothing(index_elements=conflict_cols)
            conn.execute(stmt)
    return len(records)


def _to_records(df: pd.DataFrame) -> list[dict]:
    """DataFrame -> list of dicts with NaN/NaT as None and numpy scalars as Python types."""
    obj = df.astype(object).where(df.notna(), None)
    records = obj.to_dict(orient="records")
    for rec in records:
        for k, v in rec.items():
            if isinstance(v, np.generic):
                rec[k] = v.item()
    return records
