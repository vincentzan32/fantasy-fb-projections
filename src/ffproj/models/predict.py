"""Generate projections for an upcoming week with the production model and store them."""

import json

import pandas as pd
from sqlalchemy import Engine, text

from ffproj.config import PROJECT_ROOT
from ffproj.db.models import Projection
from ffproj.db.upsert import upsert_df
from ffproj.features.build import build_features, inference_targets
from ffproj.features.load import Tables, load_tables
from ffproj.models.train import ModelSet

PRODUCTION_DIR = PROJECT_ROOT / "model_artifacts" / "current"


def load_production_model() -> tuple[ModelSet, str]:
    version = json.loads((PRODUCTION_DIR / "version.json").read_text())["model_version"]
    return ModelSet.load(PRODUCTION_DIR), version


def next_week(games: pd.DataFrame) -> tuple[int, int]:
    """The earliest regular-season week that still has unplayed games."""
    reg = games[games["game_type"] == "REG"]
    unplayed = reg[reg["home_score"].isna()]
    if unplayed.empty:  # season over: last week of the latest season
        last = reg[reg["season"] == reg["season"].max()]
        return int(last["season"].max()), int(last["week"].max())
    first = unplayed.sort_values(["season", "week"]).iloc[0]
    return int(first["season"]), int(first["week"])


def project_week(tables: Tables, season: int, week: int, model: ModelSet) -> pd.DataFrame:
    """Projection rows (mean + quantiles) for every active player with a game that week.

    Only games before (season, week) feed the features, so this also works for past weeks.
    """
    history = tables.history
    targets = inference_targets(season, week, tables.roster_weeks, tables.games,
                                tables.players)
    feats = build_features(targets, history, tables.games, tables.players)
    preds = model.predict(feats)
    out = feats[["player_id", "player_name", "position", "team", "opponent", "season",
                 "week"]].copy()
    out["position"] = out["position"].astype(str)
    # No clipping: negative weeks are real (interceptions, fumbles), so low quantiles can be < 0.
    return pd.concat([out, preds], axis=1)


def save_projections(engine: Engine, proj: pd.DataFrame, version: str) -> int:
    qcols = [c for c in proj.columns if c.startswith("q")]
    rows = pd.DataFrame({
        "player_id": proj["player_id"], "season": proj["season"], "week": proj["week"],
        "position": proj["position"], "model_version": version, "mean": proj["mean"],
        "quantiles": [{c[1:]: round(float(r[c]), 3) for c in qcols}
                      for _, r in proj.iterrows()],
    })
    with engine.begin() as conn:  # keep only the latest model's projections for this week
        for season, week in rows[["season", "week"]].drop_duplicates().itertuples(index=False):
            conn.execute(text("delete from projections where season=:s and week=:w "
                              "and model_version != :v"), {"s": season, "w": week, "v": version})
    return upsert_df(engine, Projection.__table__, rows,
                     ["player_id", "season", "week", "model_version"])


def run(engine: Engine, season: int | None = None, week: int | None = None) -> pd.DataFrame:
    tables = load_tables(engine)
    if season is None or week is None:
        season, week = next_week(tables.games)
    model, version = load_production_model()
    proj = project_week(tables, season, week, model)
    save_projections(engine, proj, version)
    return proj
