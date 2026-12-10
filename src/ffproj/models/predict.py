"""Generate projections for an upcoming week with the production model and store them."""

import json

import pandas as pd
from sqlalchemy import Engine, text

from ffproj.config import PROJECT_ROOT
from ffproj.db.models import Projection
from ffproj.db.upsert import upsert_df
from ffproj.features.build import build_features, inference_targets
from ffproj.features.load import Tables, load_tables
from ffproj.models.train import ModelSet, target_names

PRODUCTION_DIR = PROJECT_ROOT / "model_artifacts" / "current"


class ProductionModel:
    """The offense model plus the kicker/defense model behind one `predict`.

    Each row goes to the model for its position. Without a K/DEF model (older artifacts),
    kicker and defense rows are dropped from the output.
    """

    def __init__(self, offense: ModelSet, special: ModelSet | None = None):
        self.offense, self.special = offense, special

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        is_special = df["position"].astype(str).isin(["K", "DEF"])
        parts = []
        if (~is_special).any():
            parts.append(self.offense.predict(df[~is_special]))
        if is_special.any() and self.special is not None:
            parts.append(self.special.predict(df[is_special]))
        if not parts:
            return pd.DataFrame(columns=target_names(), dtype=float)
        return pd.concat(parts).sort_index()


def load_production_model() -> tuple[ProductionModel, str]:
    version = json.loads((PRODUCTION_DIR / "version.json").read_text())["model_version"]
    special_dir = PRODUCTION_DIR / "special"
    special = ModelSet.load(special_dir) if (special_dir / "meta.json").exists() else None
    return ProductionModel(ModelSet.load(PRODUCTION_DIR), special), version


def next_week(games: pd.DataFrame) -> tuple[int, int]:
    """The earliest regular-season week that still has unplayed games."""
    reg = games[games["game_type"] == "REG"]
    unplayed = reg[reg["home_score"].isna()]
    if unplayed.empty:  # season over: last week of the latest season
        last = reg[reg["season"] == reg["season"].max()]
        return int(last["season"].max()), int(last["week"].max())
    first = unplayed.sort_values(["season", "week"]).iloc[0]
    return int(first["season"]), int(first["week"])


def project_week(tables: Tables, season: int, week: int,
                 model: ProductionModel) -> pd.DataFrame:
    """Projection rows (mean + quantiles) for every active player with a game that week.

    Only games before (season, week) feed the features, so this also works for past weeks.
    """
    history = tables.history
    targets = inference_targets(season, week, tables.roster_weeks, tables.games,
                                tables.players)
    feats = build_features(targets, history, tables.games, tables.players)
    preds = model.predict(feats)
    feats = feats.loc[preds.index]
    out = feats[["player_id", "player_name", "position", "team", "opponent", "season",
                 "week"]].copy()
    out["position"] = out["position"].astype(str)
    # No clipping: negative weeks are real (interceptions, fumbles), so low quantiles can be < 0.
    return pd.concat([out, preds], axis=1)


def project_weeks(tables: Tables, season: int, weeks: list[int],
                  model: ProductionModel) -> dict[int, pd.DataFrame]:
    """Rest-of-season "book" for the simulator: {week: projections indexed by player_id}.

    Every week uses form as of the first week in `weeks` (what we actually know today),
    combined with that week's opponent, Vegas line and bye.
    """
    asof = (season, weeks[0])
    book = {}
    for w in weeks:
        targets = inference_targets(season, w, tables.roster_weeks, tables.games,
                                    tables.players)
        if targets.empty:
            book[w] = pd.DataFrame(columns=["position", "mean"])
            continue
        feats = build_features(targets, tables.history, tables.games, tables.players,
                               asof=asof)
        preds = model.predict(feats)
        feats = feats.loc[preds.index]
        df = pd.concat([feats[["player_id", "player_name", "team", "opponent"]],
                        feats["position"].astype(str), preds], axis=1)
        book[w] = df.set_index("player_id")
    return book


def save_projections(engine: Engine, book: dict[int, pd.DataFrame], season: int,
                     version: str) -> int:
    """Store a projection book. Replaces any older model's rows for the same weeks."""
    frames = []
    for week, proj in book.items():
        if proj.empty:
            continue
        qcols = [c for c in proj.columns if c.startswith("q")]
        frames.append(pd.DataFrame({
            "player_id": proj.index, "season": season, "week": week,
            "position": proj["position"].to_numpy(), "team": proj["team"].to_numpy(),
            "opponent": proj["opponent"].to_numpy(), "model_version": version,
            "mean": proj["mean"].round(3).to_numpy(),
            "quantiles": [{c[1:]: round(float(v), 3) for c, v in zip(qcols, row, strict=True)}
                          for row in proj[qcols].to_numpy()],
        }))
    if not frames:
        return 0
    rows = pd.concat(frames, ignore_index=True)
    with engine.begin() as conn:
        conn.execute(text("delete from projections where season = :s and week = any(:w)"),
                     {"s": season, "w": [int(w) for w in book]})
    return upsert_df(engine, Projection.__table__, rows,
                     ["player_id", "season", "week", "model_version"])


def run(engine: Engine, season: int | None = None, weeks: list[int] | None = None,
        last_week: int = 18) -> dict[int, pd.DataFrame]:
    """Project every remaining regular-season week (default) and store the results."""
    tables = load_tables(engine)
    if season is None or weeks is None:
        season, first = next_week(tables.games)
        weeks = list(range(first, last_week + 1))
    model, version = load_production_model()
    book = project_weeks(tables, season, weeks, model)
    save_projections(engine, book, season, version)
    return book


def load_book(engine: Engine, season: int, weeks: list[int]) -> dict[int, pd.DataFrame]:
    """Read stored projections back into the simulator's book format."""
    with engine.connect() as conn:
        df = pd.read_sql(text(
            "select p.player_id, p.week, p.position, p.team, p.opponent, p.mean, p.quantiles, "
            "pl.name as player_name from projections p "
            "left join players pl on pl.gsis_id = p.player_id "
            "where p.season = :s and p.week = any(:w)"), conn,
            params={"s": season, "w": [int(w) for w in weeks]})
    q = pd.DataFrame(df["quantiles"].tolist(), index=df.index)
    q.columns = [f"q{float(c):.2f}" for c in q.columns]
    df = pd.concat([df.drop(columns="quantiles"), q], axis=1)
    return {w: df[df["week"] == w].drop(columns="week").set_index("player_id")
            for w in weeks}
