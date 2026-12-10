"""LightGBM training: a mean model for the point projection plus quantile models for ranges.

A "model set" is a dict of boosters keyed by target name ("mean", "q0.10", ...). It is
either global (position is a feature) or split per position; `predict` hides the difference.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

QUANTILES = [0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95]
POSITIONS = ["QB", "RB", "WR", "TE"]

BASE_PARAMS = {
    "learning_rate": 0.03,
    "num_leaves": 31,
    "min_data_in_leaf": 100,   # fantasy points are noisy; big leaves avoid fitting noise
    "feature_fraction": 0.8,
    "bagging_fraction": 0.8,
    "bagging_freq": 1,
    "lambda_l2": 1.0,
    "verbose": -1,
    "seed": 42,
    "deterministic": True,
    "num_threads": 4,
}


def _params(target: str) -> dict:
    if target == "mean":
        return {**BASE_PARAMS, "objective": "regression"}  # L2 -> predicts the conditional mean
    return {**BASE_PARAMS, "objective": "quantile", "alpha": float(target[1:])}


def target_names() -> list[str]:
    return ["mean"] + [f"q{q:.2f}" for q in QUANTILES]


def _fit_one(target, X_tr, y_tr, X_va=None, y_va=None, num_rounds=None):
    """Early-stop on validation if given; otherwise train exactly `num_rounds`."""
    dtr = lgb.Dataset(X_tr, y_tr)
    if X_va is not None:
        dva = lgb.Dataset(X_va, y_va, reference=dtr)
        return lgb.train(_params(target), dtr, num_boost_round=3000, valid_sets=[dva],
                         callbacks=[lgb.early_stopping(100, verbose=False)])
    return lgb.train(_params(target), dtr, num_boost_round=num_rounds)


@dataclass
class ModelSet:
    features: list[str]
    per_position: bool
    boosters: dict = field(default_factory=dict)  # key: target or (position, target)
    # Additive per-quantile corrections learned on a held-out season (see `calibrate`).
    quantile_offsets: dict = field(default_factory=dict)

    def best_iterations(self) -> dict:
        return {_key_str(k): b.best_iteration or b.current_iteration()
                for k, b in self.boosters.items()}

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        """Columns: mean, q0.05 ... q0.95. Quantiles are sorted per row so they never cross."""
        out = pd.DataFrame(index=df.index, columns=target_names(), dtype=float)
        groups = ([(pos, df[df["position"] == pos]) for pos in POSITIONS] if self.per_position
                  else [(None, df)])
        for pos, g in groups:
            if g.empty:
                continue
            X = g[self.features]
            for t in target_names():
                b = self.boosters[(pos, t) if self.per_position else t]
                out.loc[g.index, t] = b.predict(X, num_iteration=b.best_iteration or None)
        qcols = [c for c in out.columns if c.startswith("q")]
        for c in qcols:
            out[c] += self.quantile_offsets.get(c, 0.0)
        out[qcols] = np.sort(out[qcols].to_numpy(), axis=1)  # fix quantile crossing
        return out

    def save(self, path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)
        for k, b in self.boosters.items():
            b.save_model(str(path / f"{_key_str(k)}.txt"),
                         num_iteration=b.best_iteration or None)
        (path / "meta.json").write_text(json.dumps(
            {"features": self.features, "per_position": self.per_position,
             "quantile_offsets": self.quantile_offsets,
             "keys": [_key_str(k) for k in self.boosters]}, indent=2))

    @classmethod
    def load(cls, path: Path) -> "ModelSet":
        meta = json.loads((path / "meta.json").read_text())
        ms = cls(features=meta["features"], per_position=meta["per_position"],
                 quantile_offsets=meta.get("quantile_offsets", {}))
        for ks in meta["keys"]:
            key = tuple(ks.split("__")) if meta["per_position"] else ks
            ms.boosters[key] = lgb.Booster(model_file=str(path / f"{ks}.txt"))
        return ms


def calibrate(ms: ModelSet, holdout: pd.DataFrame, y_col: str = "fantasy_points_ppr") -> dict:
    """Conformal-style quantile calibration on a held-out season.

    For quantile level q, we want P(y <= pred_q) = q on new data. Quantile models fit on
    training data tend to be overconfident (intervals too narrow) out of sample. The fix:
    take the residuals y - pred_q on the holdout and shift pred_q by their q-th quantile,
    which makes the holdout coverage exactly q by construction.
    """
    ms.quantile_offsets = {}
    raw = ms.predict(holdout)
    offsets = {}
    for q in QUANTILES:
        col = f"q{q:.2f}"
        offsets[col] = float(np.quantile(holdout[y_col] - raw[col], q))
    ms.quantile_offsets = offsets
    return offsets


def _key_str(k) -> str:
    return "__".join(k) if isinstance(k, tuple) else k


def fit_model_set(train: pd.DataFrame, features: list[str], per_position: bool,
                  valid: pd.DataFrame | None = None, rounds: dict | None = None,
                  y_col: str = "fantasy_points_ppr") -> ModelSet:
    """Fit mean + quantile models. Pass `valid` to early-stop, or `rounds` (from a previous
    early-stopped fit) to train a fixed number of iterations on all data."""
    ms = ModelSet(features=features, per_position=per_position)
    feats = [f for f in features if not (per_position and f == "position")]
    ms.features = feats
    groups = [(pos, train["position"] == pos) for pos in POSITIONS] if per_position \
        else [(None, slice(None))]
    for pos, mask in groups:
        tr = train.loc[mask]
        va = valid.loc[valid["position"] == pos] if (valid is not None and per_position) \
            else valid
        for t in target_names():
            key = (pos, t) if per_position else t
            if rounds is not None:
                ms.boosters[key] = _fit_one(t, tr[feats], tr[y_col],
                                            num_rounds=rounds[_key_str(key)])
            else:
                ms.boosters[key] = _fit_one(t, tr[feats], tr[y_col], va[feats], va[y_col])
    return ms
