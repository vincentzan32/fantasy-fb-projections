"""Full-PPR fantasy scoring computed from raw box-score stats.

We compute points ourselves rather than trusting nflverse's `fantasy_points_ppr`, then
audit the two against each other (see `compare_to_nflverse`).
"""

import pandas as pd

from ffproj.config import ScoringRules

# Stat columns that map 1:1 onto a ScoringRules field.
DIRECT_STATS = [
    "passing_yards",
    "passing_tds",
    "passing_interceptions",
    "passing_2pt_conversions",
    "rushing_yards",
    "rushing_tds",
    "rushing_2pt_conversions",
    "receptions",
    "receiving_yards",
    "receiving_tds",
    "receiving_2pt_conversions",
    "special_teams_tds",
    "fumble_recovery_tds",
]

# Fumbles lost can happen on a run, a catch, or a sack; all count the same.
FUMBLE_LOST_COLUMNS = ["rushing_fumbles_lost", "receiving_fumbles_lost", "sack_fumbles_lost"]


def compute_fantasy_points(stats: pd.DataFrame, rules: ScoringRules | None = None) -> pd.Series:
    """Return fantasy points for each row of `stats`.

    Missing stat columns or NaN values count as zero (e.g. a WR has no passing stats).
    """
    rules = rules or ScoringRules()
    points = pd.Series(0.0, index=stats.index)

    for col in DIRECT_STATS:
        if col in stats.columns:
            points += stats[col].fillna(0).astype(float) * getattr(rules, col)

    fumbles = sum(
        stats[col].fillna(0).astype(float) for col in FUMBLE_LOST_COLUMNS if col in stats.columns
    )
    points += fumbles * rules.fumbles_lost

    # Round to 2 dp to avoid float noise like 12.399999999 (0.04 * yards).
    return points.round(2)


def compare_to_nflverse(stats: pd.DataFrame, ours_col: str = "fantasy_points_ppr",
                        theirs_col: str = "fantasy_points_ppr_nflverse",
                        tol: float = 0.01) -> pd.DataFrame:
    """Rows where our points disagree with nflverse's by more than `tol`."""
    diff = (stats[ours_col] - stats[theirs_col]).abs()
    return stats.loc[diff > tol]
