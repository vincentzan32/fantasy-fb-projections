"""Fantasy point calculation on hand-checked examples (arithmetic in each comment)."""

import numpy as np
import pandas as pd
import pytest

from ffproj.config import ScoringRules
from ffproj.ingest.scoring import compare_to_nflverse, compute_fantasy_points


def points(**stats) -> float:
    return compute_fantasy_points(pd.DataFrame([stats])).iloc[0]


def test_qb_line():
    # 300*0.04=12 + 2*4=8 - 1*2 + 20*0.1=2 + 1 two-pt pass=2  -> 22.0
    assert points(passing_yards=300, passing_tds=2, passing_interceptions=1,
                  rushing_yards=20, passing_2pt_conversions=1) == pytest.approx(22.0)


def test_wr_line_with_fumble_lost():
    # 8 rec=8 + 112*0.1=11.2 + 1 TD=6 - 1 fumble lost=2  -> 23.2
    assert points(receptions=8, receiving_yards=112, receiving_tds=1,
                  receiving_fumbles_lost=1) == pytest.approx(23.2)


def test_rb_line():
    # 87*0.1=8.7 + 6 + 4 rec=4 + 31*0.1=3.1 + rush 2pt=2  -> 23.8
    assert points(carries=18, rushing_yards=87, rushing_tds=1, receptions=4,
                  receiving_yards=31, rushing_2pt_conversions=1) == pytest.approx(23.8)


def test_sack_fumble_lost_counts():
    # 250*0.04=10 - 2  -> 8.0
    assert points(passing_yards=250, sack_fumbles_lost=1) == pytest.approx(8.0)


def test_special_teams_and_fumble_recovery_tds():
    # return TD 6 + fumble recovery TD 6 + 2 rec + 15*0.1=1.5  -> 15.5
    assert points(special_teams_tds=1, fumble_recovery_tds=1, receptions=2,
                  receiving_yards=15) == pytest.approx(15.5)


def test_negative_yards():
    assert points(rushing_yards=-3) == pytest.approx(-0.3)


def test_empty_line_is_zero():
    assert points(passing_yards=0, receptions=0) == 0.0


def test_nan_and_missing_columns_count_as_zero():
    # A WR with NaN passing stats and no rushing columns at all: 5 rec + 50*0.1  -> 10.0
    assert points(passing_yards=np.nan, receptions=5, receiving_yards=50) == pytest.approx(10.0)


def test_float_noise_is_rounded():
    # 0.04 * 287 = 11.479999999999999 in floating point
    assert points(passing_yards=287) == 11.48


def test_custom_rules():
    rules = ScoringRules(passing_tds=6.0, receptions=0.5)
    df = pd.DataFrame([{"passing_yards": 300, "passing_tds": 2},
                       {"receptions": 6, "receiving_yards": 60}])
    # 12+12=24 ; 6*0.5=3 + 6=9
    assert compute_fantasy_points(df, rules).tolist() == [24.0, 9.0]


# Real games, checked against public box scores.
def test_real_josh_allen_2024_week14():
    # 342 pass yds, 3 pass TD, 82 rush yds, 3 rush TD vs LAR
    # 13.68 + 12 + 8.2 + 18 = 51.88
    assert points(passing_yards=342, passing_tds=3, rushing_yards=82,
                  rushing_tds=3) == pytest.approx(51.88)


def test_real_jamarr_chase_2025_week2():
    # 14 rec, 165 yds, 1 TD vs JAX: 14 + 16.5 + 6 = 36.5
    assert points(receptions=14, receiving_yards=165, receiving_tds=1) == pytest.approx(36.5)


def test_compare_to_nflverse_flags_only_real_differences():
    df = pd.DataFrame({"fantasy_points_ppr": [10.0, 16.0, 5.004],
                       "fantasy_points_ppr_nflverse": [10.0, 10.0, 5.0]})
    assert compare_to_nflverse(df).index.tolist() == [1]


def test_league_scoring_interceptions_minus_one():
    from ffproj.config import LEAGUE_SCORING
    # 250*0.04=10 + 2*4=8 - 2 INT * 1 = 16 (vs 14 in standard scoring)
    df = pd.DataFrame([{"passing_yards": 250, "passing_tds": 2, "passing_interceptions": 2}])
    assert compute_fantasy_points(df, LEAGUE_SCORING).iloc[0] == pytest.approx(16.0)


# ----------------------------------------------------------------------------- kickers

def kicker_points(**stats) -> float:
    from ffproj.ingest.scoring import compute_kicker_points
    return compute_kicker_points(pd.DataFrame([stats])).iloc[0]


def test_kicker_line_by_distance():
    # FGs: 25 yd 3 + 38 yd 3 + 44 yd 4 + 52 yd 5 = 15; 3 XP = 3  -> 18.0
    assert kicker_points(fg_made_20_29=1, fg_made_30_39=1, fg_made_40_49=1, fg_made_50_59=1,
                         pat_made=3) == pytest.approx(18.0)


def test_kicker_misses_and_blocks_both_cost_a_point():
    # 2 FG made 6 + 60+ yd 6 = 12; 1 missed + 1 blocked FG = -2; 2 XP made 2 - 1 missed
    # - 1 blocked = 0  -> 10.0
    assert kicker_points(fg_made_0_19=1, fg_made_30_39=1, fg_made_60_=1, fg_missed=1,
                         fg_blocked=1, pat_made=2, pat_missed=1,
                         pat_blocked=1) == pytest.approx(10.0)


# ----------------------------------------------------------------------------- defenses

@pytest.mark.parametrize("allowed,expected", [
    (0, 10.0), (1, 7.0), (6, 7.0), (7, 4.0), (13, 4.0), (14, 1.0), (20, 1.0), (21, 0.0),
    (27, 0.0), (28, -1.0), (34, -1.0), (35, -4.0), (52, -4.0),
])
def test_points_allowed_tiers(allowed, expected):
    from ffproj.ingest.scoring import points_allowed_score
    assert points_allowed_score(pd.Series([allowed])).iloc[0] == expected


def test_defense_line():
    from ffproj.ingest.scoring import compute_defense_points
    # 4 sacks 4 + 2 INT 4 + 1 fumble recovery 2 + 2 forced fumbles 2 + 1 TD 6
    # + 1 safety 2 + 1 blocked kick 2 = 22; 10 points allowed -> +4  -> 26.0
    row = pd.DataFrame([{"def_sacks": 4, "def_interceptions": 2, "def_fumble_recoveries": 1,
                         "def_fumbles_forced": 2, "def_tds": 1, "def_safeties": 1,
                         "def_blocked_kicks": 1, "def_points_allowed": 10}])
    assert compute_defense_points(row).iloc[0] == pytest.approx(26.0)


def test_bad_defense_goes_negative():
    from ffproj.ingest.scoring import compute_defense_points
    # 1 sack 1; 38 points allowed -> -4  -> -3.0
    row = pd.DataFrame([{"def_sacks": 1, "def_interceptions": 0, "def_fumble_recoveries": 0,
                         "def_fumbles_forced": 0, "def_tds": 0, "def_safeties": 0,
                         "def_blocked_kicks": 0, "def_points_allowed": 38}])
    assert compute_defense_points(row).iloc[0] == pytest.approx(-3.0)
