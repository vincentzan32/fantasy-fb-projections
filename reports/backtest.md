# Backtest report

Generated 2026-12-10 by `scripts/train.py`.

## Setup
- **Target:** full-PPR fantasy points for one player in one regular-season game (half-PPR
  and standard models are summarized at the end).
- **Split (time-based):** train 2018-2023, validate 2024, test 2025.
  The test season is used once, for the numbers below.
- **Features:** 62, all computed from games strictly before the predicted week
  (enforced by `tests/test_features.py::test_no_leakage...`).
- **Rows:** every player-game where the player recorded a stat. The model predicts points
  *given that the player plays*; injuries/inactives are not modelled.

## Model selection (validation season 2024, mean-model MAE)
| model | valid MAE |
|---|---|
| global | 4.444 |
| per-position | 4.458 |

Chosen: **global**.

## Test season 2025: all player-games
- MAE (median model) **4.091** vs best baseline 4.441: **7.9%** better
- RMSE (mean model) **5.940** vs best baseline 6.379: **6.9%** better
- Weekly within-position Spearman **0.639** vs 0.567 (last-3) / 0.587 (season avg)

| position   | model           |    n |   mae |   rmse |   spearman |
|:-----------|:----------------|-----:|------:|-------:|-----------:|
| ALL        | LightGBM        | 6041 | 4.363 |  5.94  |      0.639 |
| ALL        | LightGBM median | 6041 | 4.091 |  5.991 |      0.639 |
| ALL        | Last-3 avg      | 6041 | 4.678 |  6.661 |      0.567 |
| ALL        | Season avg      | 6041 | 4.441 |  6.379 |      0.587 |
| QB         | LightGBM        |  664 | 6.185 |  7.695 |      0.522 |
| QB         | LightGBM median |  664 | 6.043 |  7.739 |      0.513 |
| QB         | Last-3 avg      |  664 | 6.862 |  8.823 |      0.427 |
| QB         | Season avg      |  664 | 6.629 |  8.646 |      0.437 |
| RB         | LightGBM        | 1584 | 4.426 |  6.107 |      0.732 |
| RB         | LightGBM median | 1584 | 4.104 |  6.213 |      0.731 |
| RB         | Last-3 avg      | 1584 | 4.662 |  6.805 |      0.676 |
| RB         | Season avg      | 1584 | 4.307 |  6.399 |      0.706 |
| WR         | LightGBM        | 2506 | 4.276 |  5.759 |      0.665 |
| WR         | LightGBM median | 2506 | 3.961 |  5.764 |      0.669 |
| WR         | Last-3 avg      | 2506 | 4.534 |  6.393 |      0.603 |
| WR         | Season avg      | 2506 | 4.382 |  6.184 |      0.614 |
| TE         | LightGBM        | 1287 | 3.515 |  4.96  |      0.639 |
| TE         | LightGBM median | 1287 | 3.32  |  5.036 |      0.643 |
| TE         | Last-3 avg      | 1287 | 3.854 |  5.614 |      0.561 |
| TE         | Season avg      | 1287 | 3.588 |  5.25  |      0.593 |

## Test season 2025: fantasy-relevant players
Top {'QB': 16, 'RB': 36, 'WR': 48, 'TE': 16} per position each week, ranked by the pre-game season-average
baseline (selection never looks at the outcome).

- MAE (median model) **5.854** vs best baseline 6.376: **8.2%** better
- RMSE (mean model) **7.604** vs best baseline 8.083: **5.9%** better
- Weekly within-position Spearman **0.345** vs 0.237 (last-3) / 0.233 (season avg)

| position   | model           |    n |   mae |   rmse |   spearman |
|:-----------|:----------------|-----:|------:|-------:|-----------:|
| ALL        | LightGBM        | 2088 | 5.998 |  7.604 |      0.345 |
| ALL        | LightGBM median | 2088 | 5.854 |  7.625 |      0.35  |
| ALL        | Last-3 avg      | 2088 | 6.728 |  8.571 |      0.237 |
| ALL        | Season avg      | 2088 | 6.376 |  8.083 |      0.233 |
| QB         | LightGBM        |  288 | 6.236 |  7.758 |      0.305 |
| QB         | LightGBM median |  288 | 6.189 |  7.729 |      0.306 |
| QB         | Last-3 avg      |  288 | 7.025 |  8.971 |      0.137 |
| QB         | Season avg      |  288 | 6.831 |  8.724 |      0.112 |
| RB         | LightGBM        |  648 | 6.071 |  7.802 |      0.431 |
| RB         | LightGBM median |  648 | 5.928 |  7.913 |      0.424 |
| RB         | Last-3 avg      |  648 | 6.749 |  8.769 |      0.361 |
| RB         | Season avg      |  648 | 6.213 |  8.067 |      0.413 |
| WR         | LightGBM        |  864 | 6.052 |  7.541 |      0.355 |
| WR         | LightGBM median |  864 | 5.858 |  7.5   |      0.361 |
| WR         | Last-3 avg      |  864 | 6.737 |  8.419 |      0.273 |
| WR         | Season avg      |  864 | 6.503 |  8.063 |      0.258 |
| TE         | LightGBM        |  288 | 5.432 |  7.17  |      0.287 |
| TE         | LightGBM median |  288 | 5.337 |  7.218 |      0.311 |
| TE         | Last-3 avg      |  288 | 6.353 |  8.153 |      0.177 |
| TE         | Season avg      |  288 | 5.908 |  7.49  |      0.149 |

![MAE by position](mae_by_position.png)

**Which point estimate?** The mean model (L2 loss) is the projection the app shows and the
simulations use, because expected points are what add up across a lineup. Fantasy points
are right-skewed, so the mean sits above the median; that costs some MAE, which is why the
median model (q0.50) is listed for an apples-to-apples MAE comparison.

## Uncertainty (quantile regression + conformal calibration)
Quantile models are shifted by per-quantile offsets learned on the 2024 validation
season (`ffproj.models.train.calibrate`), then evaluated on 2025.
If the quantiles are calibrated, the share of outcomes at or below the q-th quantile is q.

|   quantile |   observed_share_below |   pinball |
|-----------:|-----------------------:|----------:|
|       0.05 |                  0.05  |     0.355 |
|       0.1  |                  0.102 |     0.663 |
|       0.25 |                  0.254 |     1.392 |
|       0.5  |                  0.525 |     2.045 |
|       0.75 |                  0.766 |     1.923 |
|       0.9  |                  0.904 |     1.218 |
|       0.95 |                  0.954 |     0.759 |

- 80% interval (q10-q90) coverage: **80.2%** (target 80%)
- 50% interval (q25-q75) coverage: **51.3%** (target 50%)

![Calibration](calibration.png)

## Feature importance (gain, mean model)
![Feature importance](feature_importance.png)

## Kickers and team defenses (test season 2025)
A separate LightGBM model (position K / DEF as a feature) on 23 features: recent
scoring, the opponent's history against the position, and Vegas lines (the team's implied
total drives kicker volume; the opponent's implied total drives points allowed). Same split,
baselines and quantile calibration as above.

| position   | model      |    n |   mae |   rmse |   spearman |
|:-----------|:-----------|-----:|------:|-------:|-----------:|
| ALL        | LightGBM   | 1087 | 4.291 |  5.402 |      0.214 |
| ALL        | Last-3 avg | 1087 | 4.892 |  6.302 |      0.075 |
| ALL        | Season avg | 1087 | 4.63  |  5.927 |      0.103 |
| K          | LightGBM   |  543 | 3.841 |  4.805 |      0.142 |
| K          | Last-3 avg |  543 | 4.387 |  5.504 |      0.09  |
| K          | Season avg |  543 | 4.16  |  5.231 |      0.124 |
| DEF        | LightGBM   |  544 | 4.739 |  5.938 |      0.286 |
| DEF        | Last-3 avg |  544 | 5.397 |  7.009 |      0.061 |
| DEF        | Season avg |  544 | 5.098 |  6.549 |      0.083 |

- MAE **4.291** vs best baseline 4.630: **7.3%** better
- 80% interval coverage: **78.3%** (target 80%)
- Weekly rank correlation stays low for every method: a kicker's or defense's week is mostly
  noise. The model's edge is matchup awareness (Vegas totals, opponent history), which the
  averages can't see; it shows most for defenses.

## Every scoring format (test season 2025, fantasy-relevant players)
Leagues use the model set for the nearest format (points per reception 1 / 0.5 / 0). Each
format is trained, selected, calibrated and tested exactly like the full-PPR model above,
on labels and point features in that format. Kickers and defenses share one model: their
scoring has no receptions.

| format   | model   |   MAE (median) |   best baseline MAE | MAE gain   |   Spearman | 80% coverage   |
|:---------|:--------|---------------:|--------------------:|:-----------|-----------:|:---------------|
| full PPR | global  |          5.854 |               6.376 | 8.2%       |      0.345 | 80.2%          |
| half PPR | global  |          5.372 |               5.882 | 8.7%       |      0.345 | 79.3%          |
| standard | global  |          4.949 |               5.499 | 10.0%      |      0.338 | 78.8%          |
