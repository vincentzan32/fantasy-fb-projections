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


# ----------------------------------------------------------------------------- kickers

def compute_kicker_points(stats: pd.DataFrame, rules: ScoringRules | None = None) -> pd.Series:
    """Kicker points from nflverse kicking columns.

    nflverse's `fg_missed` / `pat_missed` exclude blocked kicks; the league counts a blocked
    kick as a miss, so blocks are added back in.
    """
    rules = rules or ScoringRules()

    def col(name):
        return stats[name].fillna(0).astype(float) if name in stats.columns else 0.0

    points = (
        (col("fg_made_0_19") + col("fg_made_20_29") + col("fg_made_30_39")) * rules.fg_made_0_39
        + col("fg_made_40_49") * rules.fg_made_40_49
        + col("fg_made_50_59") * rules.fg_made_50_59
        + col("fg_made_60_") * rules.fg_made_60_plus
        + (col("fg_missed") + col("fg_blocked")) * rules.fg_missed
        + col("pat_made") * rules.pat_made
        + (col("pat_missed") + col("pat_blocked")) * rules.pat_missed
    )
    return pd.Series(points, index=stats.index).astype(float).round(2)


# ----------------------------------------------------------------------------- defenses

def points_allowed_score(points_allowed: pd.Series, rules: ScoringRules | None = None
                         ) -> pd.Series:
    """Fantasy points for a defense's points-allowed tier (e.g. 0 allowed -> +10)."""
    rules = rules or ScoringRules()
    out = pd.Series(rules.def_points_allowed_35_plus, index=points_allowed.index, dtype=float)
    # Walk tiers from the top down so each row ends with the lowest tier it fits in.
    for ceiling, pts in sorted(rules.def_points_allowed_tiers, reverse=True):
        out[points_allowed <= ceiling] = pts
    return out


def compute_defense_points(team_games: pd.DataFrame, rules: ScoringRules | None = None
                           ) -> pd.Series:
    """Team defense points from one row per team-game of summed defensive stats.

    Expects the columns `clean.clean_defense_weeks` produces (def_sacks, ...,
    def_points_allowed).
    """
    rules = rules or ScoringRules()
    points = points_allowed_score(team_games["def_points_allowed"], rules)
    for stat in ["def_sacks", "def_interceptions", "def_fumble_recoveries",
                 "def_fumbles_forced", "def_tds", "def_safeties", "def_blocked_kicks"]:
        points = points + team_games[stat].fillna(0).astype(float) * getattr(rules, stat)
    return points.round(2)
