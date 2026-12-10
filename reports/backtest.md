# Backtest report

Generated 2026-12-10 by `scripts/train.py`.

## Setup
- **Target:** full-PPR fantasy points for one player in one regular-season game.
- **Split (time-based):** train 2018-2023, validate 2024, test 2025.
  The test season is used once, for the numbers below.
- **Features:** 62, all computed from games strictly before the predicted week
  (enforced by `tests/test_features.py::test_no_leakage...`).
- **Rows:** every player-game where the player recorded a stat. The model predicts points
  *given that the player plays*; injuries/inactives are not modelled.

## Model selection (validation season 2024, mean-model MAE)
| model | valid MAE |
|---|---|
| global | 4.445 |
| per-position | 4.449 |

Chosen: **global**.

## Test season 2025: all player-games
- MAE (median model) **4.101** vs best baseline 4.441: **7.6%** better
- RMSE (mean model) **5.941** vs best baseline 6.379: **6.9%** better
- Weekly within-position Spearman **0.640** vs 0.567 (last-3) / 0.587 (season avg)

| position   | model           |    n |   mae |   rmse |   spearman |
|:-----------|:----------------|-----:|------:|-------:|-----------:|
| ALL        | LightGBM        | 6041 | 4.365 |  5.941 |      0.64  |
| ALL        | LightGBM median | 6041 | 4.101 |  6     |      0.637 |
| ALL        | Last-3 avg      | 6041 | 4.678 |  6.661 |      0.567 |
| ALL        | Season avg      | 6041 | 4.441 |  6.379 |      0.587 |
| QB         | LightGBM        |  664 | 6.169 |  7.676 |      0.527 |
| QB         | LightGBM median |  664 | 6.069 |  7.762 |      0.51  |
| QB         | Last-3 avg      |  664 | 6.862 |  8.823 |      0.427 |
| QB         | Season avg      |  664 | 6.629 |  8.646 |      0.437 |
| RB         | LightGBM        | 1584 | 4.422 |  6.106 |      0.731 |
| RB         | LightGBM median | 1584 | 4.104 |  6.205 |      0.73  |
| RB         | Last-3 avg      | 1584 | 4.662 |  6.805 |      0.676 |
| RB         | Season avg      | 1584 | 4.307 |  6.399 |      0.706 |
| WR         | LightGBM        | 2506 | 4.289 |  5.771 |      0.664 |
| WR         | LightGBM median | 2506 | 3.974 |  5.776 |      0.667 |
| WR         | Last-3 avg      | 2506 | 4.534 |  6.393 |      0.603 |
| WR         | Season avg      | 2506 | 4.382 |  6.184 |      0.614 |
| TE         | LightGBM        | 1287 | 3.512 |  4.952 |      0.638 |
| TE         | LightGBM median | 1287 | 3.333 |  5.057 |      0.641 |
| TE         | Last-3 avg      | 1287 | 3.854 |  5.614 |      0.561 |
| TE         | Season avg      | 1287 | 3.588 |  5.25  |      0.593 |

## Test season 2025: fantasy-relevant players
Top {'QB': 16, 'RB': 36, 'WR': 48, 'TE': 16} per position each week, ranked by the pre-game season-average
baseline (selection never looks at the outcome).

- MAE (median model) **5.864** vs best baseline 6.377: **8.0%** better
- RMSE (mean model) **7.609** vs best baseline 8.083: **5.9%** better
- Weekly within-position Spearman **0.344** vs 0.237 (last-3) / 0.233 (season avg)

| position   | model           |    n |   mae |   rmse |   spearman |
|:-----------|:----------------|-----:|------:|-------:|-----------:|
| ALL        | LightGBM        | 2088 | 6.007 |  7.609 |      0.344 |
| ALL        | LightGBM median | 2088 | 5.864 |  7.634 |      0.341 |
| ALL        | Last-3 avg      | 2088 | 6.727 |  8.571 |      0.237 |
| ALL        | Season avg      | 2088 | 6.377 |  8.083 |      0.233 |
| QB         | LightGBM        |  288 | 6.221 |  7.741 |      0.313 |
| QB         | LightGBM median |  288 | 6.202 |  7.73  |      0.299 |
| QB         | Last-3 avg      |  288 | 7.025 |  8.971 |      0.137 |
| QB         | Season avg      |  288 | 6.831 |  8.724 |      0.112 |
| RB         | LightGBM        |  648 | 6.079 |  7.814 |      0.428 |
| RB         | LightGBM median |  648 | 5.917 |  7.898 |      0.426 |
| RB         | Last-3 avg      |  648 | 6.749 |  8.769 |      0.361 |
| RB         | Season avg      |  648 | 6.213 |  8.067 |      0.413 |
| WR         | LightGBM        |  864 | 6.076 |  7.56  |      0.35  |
| WR         | LightGBM median |  864 | 5.878 |  7.517 |      0.353 |
| WR         | Last-3 avg      |  864 | 6.736 |  8.419 |      0.272 |
| WR         | Season avg      |  864 | 6.506 |  8.064 |      0.256 |
| TE         | LightGBM        |  288 | 5.422 |  7.143 |      0.285 |
| TE         | LightGBM median |  288 | 5.365 |  7.272 |      0.283 |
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
|       0.05 |                  0.049 |     0.356 |
|       0.1  |                  0.103 |     0.663 |
|       0.25 |                  0.258 |     1.392 |
|       0.5  |                  0.526 |     2.051 |
|       0.75 |                  0.768 |     1.929 |
|       0.9  |                  0.904 |     1.215 |
|       0.95 |                  0.954 |     0.759 |

- 80% interval (q10-q90) coverage: **80.1%** (target 80%)
- 50% interval (q25-q75) coverage: **50.9%** (target 50%)

![Calibration](calibration.png)

## Feature importance (gain, mean model)
![Feature importance](feature_importance.png)
