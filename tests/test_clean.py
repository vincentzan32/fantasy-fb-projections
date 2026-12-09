import pandas as pd

from ffproj.ingest.clean import (
    clean_player_weeks,
    clean_players,
    clean_roster_weeks,
    clean_snap_counts,
)


def _raw_stats(**overrides):
    row = {"player_id": "00-1", "player_name": "T.Hill", "player_display_name": "Tyreek Hill",
           "position": "WR", "season": 2024, "week": 1, "season_type": "REG",
           "game_id": "2024_01_JAX_MIA", "team": "MIA", "opponent_team": "JAX",
           "receptions": 7, "receiving_yards": 130, "receiving_tds": 1,
           "fantasy_points_ppr": 26.0}
    row.update(overrides)
    return row


def test_player_weeks_filters_positions_and_scores():
    raw = pd.DataFrame([_raw_stats(), _raw_stats(player_id="00-2", position="K")])
    out = clean_player_weeks(raw)
    assert out["player_id"].tolist() == ["00-1"]
    assert out["player_name"].iloc[0] == "Tyreek Hill"  # full name, not the abbreviation
    assert out["fantasy_points_ppr"].iloc[0] == 26.0  # 7 + 13 + 6
    assert out["fantasy_points_ppr_nflverse"].iloc[0] == 26.0
    assert out["opponent"].iloc[0] == "JAX"


def test_player_weeks_unique_natural_key():
    raw = pd.DataFrame([_raw_stats(), _raw_stats(receptions=8)])
    out = clean_player_weeks(raw)
    assert len(out) == 1
    assert not out.duplicated(["player_id", "season", "week", "season_type"]).any()


def test_snap_counts_map_pfr_to_gsis_and_report_match_rate():
    players = pd.DataFrame({"gsis_id": ["00-1", "00-2"], "pfr_id": ["HillTy00", None]})
    raw = pd.DataFrame({
        "pfr_player_id": ["HillTy00", "Unknown00"], "position": ["WR", "WR"],
        "game_id": ["g1", "g1"], "season": [2024, 2024], "week": [1, 1],
        "game_type": ["REG", "REG"], "team": ["MIA", "MIA"],
        "offense_snaps": [50, 10], "offense_pct": [0.8, 0.15],
    })
    out, rate = clean_snap_counts(raw, players)
    assert out["player_id"].tolist() == ["00-1"]
    assert rate == 0.5


def test_roster_weeks_dedupes_mid_week_trades():
    raw = pd.DataFrame({
        "gsis_id": ["00-1", "00-1"], "season": [2024, 2024], "week": [9, 9],
        "game_type": ["REG", "REG"], "team": ["OLD", "NEW"], "position": ["WR", "WR"],
        "status": ["ACT", "ACT"],
    })
    out = clean_roster_weeks(raw)
    assert out["team"].tolist() == ["NEW"]


def test_players_merges_directory_and_roster_ids():
    directory = pd.DataFrame({
        "gsis_id": ["00-1"], "display_name": ["Tyreek Hill"], "position": ["WR"],
        "birth_date": ["1994-03-01"], "pfr_id": [None], "espn_id": [3116406.0],
    })
    rosters = pd.DataFrame({
        "gsis_id": ["00-1", "00-1"], "season": [2023, 2024], "week": [1, 1],
        "full_name": ["Tyreek Hill"] * 2, "position": ["WR"] * 2,
        "birth_date": ["1994-03-01"] * 2, "pfr_id": ["HillTy00"] * 2,
        "espn_id": [None, None], "sleeper_id": ["3321", "3321"],
    })
    out = clean_players(directory, rosters, {"00-1"})
    row = out.iloc[0]
    assert row["pfr_id"] == "HillTy00"   # filled from rosters
    assert row["espn_id"] == "3116406"   # float id normalised to string
    assert row["sleeper_id"] == "3321"
    assert str(row["birth_date"]) == "1994-03-01"
