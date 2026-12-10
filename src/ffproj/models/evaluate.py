"""Evaluation metrics: error, ranking quality, and quantile calibration."""

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

# "Fantasy-relevant" = roughly the startable pool in a 12-team league each week, chosen by a
# pre-game signal (season-avg baseline) so we never select rows using the outcome itself.
RELEVANT_PER_WEEK = {"QB": 16, "RB": 36, "WR": 48, "TE": 16}


def mae(y, p) -> float:
    return float(np.mean(np.abs(np.asarray(y) - np.asarray(p))))


def rmse(y, p) -> float:
    return float(np.sqrt(np.mean((np.asarray(y) - np.asarray(p)) ** 2)))


def weekly_spearman(df: pd.DataFrame, pred_col: str, y_col: str = "fantasy_points_ppr",
                    min_group: int = 5) -> float:
    """Mean Spearman rank correlation within each (season, week, position) group.

    Start/sit is a ranking problem: we care whether the model orders players correctly
    within a week, not only how close the point estimates are.
    """
    vals = []
    for _, g in df.groupby(["season", "week", "position"], observed=True):
        if len(g) >= min_group and g[pred_col].nunique() > 1:
            vals.append(spearmanr(g[pred_col], g[y_col]).statistic)
    return float(np.nanmean(vals)) if vals else float("nan")


def relevant_mask(df: pd.DataFrame, rank_col: str = "pred_season_avg") -> pd.Series:
    """True for the top-N players per position each week, ranked by `rank_col`."""
    rank = df.groupby(["season", "week", "position"], observed=True)[rank_col].rank(
        ascending=False, method="first")
    limit = df["position"].astype(str).map(RELEVANT_PER_WEEK)
    return rank <= limit


def pinball_loss(y, q_pred, alpha: float) -> float:
    """Quantile (pinball) loss: the proper scoring rule for a single quantile."""
    diff = np.asarray(y) - np.asarray(q_pred)
    return float(np.mean(np.maximum(alpha * diff, (alpha - 1) * diff)))


def coverage(y, lo, hi) -> float:
    y = np.asarray(y)
    return float(np.mean((y >= np.asarray(lo)) & (y <= np.asarray(hi))))


def metrics_table(df: pd.DataFrame, pred_cols: dict[str, str],
                  y_col: str = "fantasy_points_ppr") -> pd.DataFrame:
    """MAE / RMSE / weekly Spearman for each predictor, overall and by position."""
    rows = []
    groups = [("ALL", df)] + [(pos, g) for pos, g in df.groupby("position", observed=True)]
    for label, g in groups:
        for name, col in pred_cols.items():
            rows.append({"position": label, "model": name, "n": len(g),
                         "mae": mae(g[y_col], g[col]), "rmse": rmse(g[y_col], g[col]),
                         "spearman": weekly_spearman(g, col, y_col)})
    return pd.DataFrame(rows)
