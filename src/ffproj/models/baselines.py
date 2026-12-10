"""Naive baselines the model has to beat.

Both need a fallback when there's no history yet (e.g. week 1 has no season-to-date
average). The fallback chain is the same for both so the comparison is fair:
own stat -> previous-season PPG -> 0.
"""

import pandas as pd


def last3_baseline(df: pd.DataFrame) -> pd.Series:
    """Average fantasy points over the player's last 3 games played."""
    return (df["roll3_fantasy_points_ppr"]
            .fillna(df["prev_season_ppg"]).fillna(0.0).rename("pred_last3"))


def season_avg_baseline(df: pd.DataFrame) -> pd.Series:
    """Season-to-date average; in week 1 this falls back to last season's PPG."""
    return (df["std_fantasy_points_ppr"]
            .fillna(df["prev_season_ppg"]).fillna(0.0).rename("pred_season_avg"))
