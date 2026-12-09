"""Pure transformations from raw nflverse frames to the shapes stored in Postgres.

No I/O here, so every function is easy to unit test with small hand-built frames.
"""

import pandas as pd

from ffproj.config import POSITIONS, ScoringRules
from ffproj.ingest.scoring import compute_fantasy_points

PLAYER_WEEK_STAT_COLUMNS = [
    "completions", "attempts", "passing_yards", "passing_tds", "passing_interceptions",
    "sacks_suffered", "sack_fumbles_lost", "passing_air_yards", "passing_2pt_conversions",
    "passing_epa",
    "carries", "rushing_yards", "rushing_tds", "rushing_fumbles_lost", "rushing_2pt_conversions",
    "rushing_epa",
    "receptions", "targets", "receiving_yards", "receiving_tds", "receiving_fumbles_lost",
    "receiving_air_yards", "receiving_yards_after_catch", "receiving_2pt_conversions",
    "receiving_epa", "target_share", "air_yards_share", "wopr",
    "special_teams_tds", "fumble_recovery_tds",
]


def clean_player_weeks(raw: pd.DataFrame, rules: ScoringRules | None = None) -> pd.DataFrame:
    """One row per (player, season, week, season_type) for fantasy positions, with our points."""
    df = raw[raw["position"].isin(POSITIONS)].copy()
    # raw has `player_name` ("T.Hill") and `player_display_name` ("Tyreek Hill"); keep the full one
    df = df.drop(columns=["player_name"], errors="ignore").rename(columns={
        "player_display_name": "player_name",
        "opponent_team": "opponent",
        "fantasy_points_ppr": "fantasy_points_ppr_nflverse",
    })
    df["fantasy_points_ppr"] = compute_fantasy_points(df, rules)
    keep = ["player_id", "player_name", "position", "season", "week", "season_type", "game_id",
            "team", "opponent", *PLAYER_WEEK_STAT_COLUMNS,
            "fantasy_points_ppr", "fantasy_points_ppr_nflverse"]
    # reindex (not df[keep]) so a stat column missing upstream becomes NaN instead of crashing
    df = df.reindex(columns=keep)
    return df.drop_duplicates(subset=["player_id", "season", "week", "season_type"], keep="last")


def clean_players(directory: pd.DataFrame, rosters: pd.DataFrame,
                  player_ids: set[str]) -> pd.DataFrame:
    """Player dimension table for every gsis_id we have stats or roster rows for.

    The directory supplies name/birth date/pfr_id; weekly rosters supply league-platform IDs
    (sleeper_id, espn_id) and fill in pfr_id where the directory lacks it.
    """
    d = directory.rename(columns={"display_name": "name"})
    d = d[d["gsis_id"].notna()][["gsis_id", "name", "position", "birth_date", "pfr_id",
                                 "espn_id"]]

    # Most recent roster row per player carries the freshest platform IDs.
    r = (rosters[rosters["gsis_id"].notna()]
         .sort_values(["season", "week"])
         .groupby("gsis_id", as_index=False)
         .last()[["gsis_id", "full_name", "position", "birth_date", "pfr_id", "espn_id",
                  "sleeper_id"]]
         .rename(columns={"full_name": "name"}))

    merged = d.merge(r, on="gsis_id", how="outer", suffixes=("", "_r"))
    for col in ["name", "position", "birth_date", "pfr_id", "espn_id"]:
        merged[col] = merged[col].combine_first(merged[f"{col}_r"])
    merged = merged[["gsis_id", "name", "position", "birth_date", "pfr_id", "espn_id",
                     "sleeper_id"]]
    merged = merged[merged["gsis_id"].isin(player_ids)]

    merged["birth_date"] = pd.to_datetime(merged["birth_date"], errors="coerce").dt.date
    for col in ["pfr_id", "espn_id", "sleeper_id"]:
        merged[col] = _id_to_str(merged[col])
    return merged.drop_duplicates(subset="gsis_id")


def clean_roster_weeks(raw: pd.DataFrame) -> pd.DataFrame:
    """Weekly roster status (ACT, INA, RES, ...) per fantasy-position player."""
    df = raw[raw["position"].isin(POSITIONS) & raw["gsis_id"].notna()]
    df = df.rename(columns={"gsis_id": "player_id"})
    df = df[["player_id", "season", "week", "game_type", "team", "position", "status"]]
    # A player traded mid-week can appear twice; keep the last listing.
    return df.drop_duplicates(subset=["player_id", "season", "week"], keep="last")


def clean_snap_counts(raw: pd.DataFrame, players: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    """Offensive snaps keyed by gsis_id. Returns (rows, share of rows we could map).

    Snap counts come from Pro Football Reference and use PFR ids, so we map them to gsis
    ids via the players table. Unmapped rows are dropped, and the match rate is returned so
    the ingest script can report it.
    """
    df = raw[raw["position"].isin(POSITIONS)].copy()
    id_map = players.dropna(subset=["pfr_id"]).set_index("pfr_id")["gsis_id"]
    id_map = id_map[~id_map.index.duplicated()]
    df["player_id"] = df["pfr_player_id"].map(id_map)
    match_rate = float(df["player_id"].notna().mean()) if len(df) else 1.0
    df = df[df["player_id"].notna()]
    df = df[["player_id", "game_id", "season", "week", "game_type", "team",
             "offense_snaps", "offense_pct"]]
    return df.drop_duplicates(subset=["player_id", "game_id"], keep="last"), match_rate


def clean_games(raw: pd.DataFrame) -> pd.DataFrame:
    """Schedule + results + Vegas lines, one row per game.

    nflverse `spread_line` is from the home team's perspective: positive = home favored.
    """
    df = raw.rename(columns={"gameday": "game_date"})
    df = df[["game_id", "season", "week", "game_type", "game_date", "gametime", "home_team",
             "away_team", "home_score", "away_score", "home_rest", "away_rest", "spread_line",
             "total_line", "div_game", "roof"]].copy()
    df["game_date"] = pd.to_datetime(df["game_date"]).dt.date
    return df.drop_duplicates(subset="game_id", keep="last")


def _id_to_str(s: pd.Series) -> pd.Series:
    """IDs sometimes arrive as floats (12345.0); normalise to clean strings or None."""
    def conv(v):
        if pd.isna(v):
            return None
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return str(v)
    return s.map(conv).astype(object)
