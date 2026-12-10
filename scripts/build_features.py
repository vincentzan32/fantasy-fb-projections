"""Build the training feature table from Postgres and cache it to data/artifacts/features.parquet.

Usage: python scripts/build_features.py
"""

import time

from ffproj.config import ARTIFACTS_DIR
from ffproj.db.session import get_engine
from ffproj.features.build import build_features, feature_columns, training_targets
from ffproj.features.load import load_tables


def main() -> None:
    start = time.time()
    tables = load_tables(get_engine())
    history = tables.history
    df = build_features(training_targets(history), history, tables.games, tables.players)
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    out = ARTIFACTS_DIR / "features.parquet"
    df.to_parquet(out, index=False)
    cols = feature_columns(df)
    print(f"{len(df):,} rows x {len(cols)} features -> {out} ({time.time() - start:.1f}s)")
    print(df[cols].isna().mean().sort_values(ascending=False).head(8).round(3).to_string())


if __name__ == "__main__":
    main()
