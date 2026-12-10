# Backtest report

Generated 2026-12-09 by `scripts/train.py`.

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
| global | 4.449 |
| per-position | 4.461 |

Chosen: **global**.

## Test season 2025: all player-games
- MAE (median model) **4.103** vs best baseline 4.454: **7.9%** better
- RMSE (mean model) **5.954** vs best baseline 6.393: **6.9%** better
- Weekly within-position Spearman **0.637** vs 0.566 (last-3) / 0.587 (season avg)

| position   | model           |    n |   mae |   rmse |   spearman |
|:-----------|:----------------|-----:|------:|-------:|-----------:|
| ALL        | LightGBM        | 6041 | 4.369 |  5.954 |      0.637 |
| ALL        | LightGBM median | 6041 | 4.103 |  6.009 |      0.638 |
| ALL        | Last-3 avg      | 6041 | 4.688 |  6.676 |      0.566 |
| ALL        | Season avg      | 6041 | 4.454 |  6.393 |      0.587 |
| QB         | LightGBM        |  664 | 6.219 |  7.761 |      0.515 |
| QB         | LightGBM median |  664 | 6.158 |  7.85  |      0.509 |
| QB         | Last-3 avg      |  664 | 6.946 |  8.926 |      0.423 |
| QB         | Season avg      |  664 | 6.746 |  8.738 |      0.436 |
| RB         | LightGBM        | 1584 | 4.432 |  6.109 |      0.73  |
| RB         | LightGBM median | 1584 | 4.103 |  6.205 |      0.732 |
| RB         | Last-3 avg      | 1584 | 4.662 |  6.805 |      0.676 |
| RB         | Season avg      | 1584 | 4.307 |  6.399 |      0.706 |
| WR         | LightGBM        | 2506 | 4.28  |  5.763 |      0.664 |
| WR         | LightGBM median | 2506 | 3.961 |  5.769 |      0.666 |
| WR         | Last-3 avg      | 2506 | 4.535 |  6.394 |      0.603 |
| WR         | Season avg      | 2506 | 4.383 |  6.185 |      0.614 |
| TE         | LightGBM        | 1287 | 3.511 |  4.969 |      0.64  |
| TE         | LightGBM median | 1287 | 3.32  |  5.05  |      0.643 |
| TE         | Last-3 avg      | 1287 | 3.854 |  5.613 |      0.561 |
| TE         | Season avg      | 1287 | 3.588 |  5.25  |      0.593 |

## Test season 2025: fantasy-relevant players
Top {'QB': 16, 'RB': 36, 'WR': 48, 'TE': 16} per position each week, ranked by the pre-game season-average
baseline (selection never looks at the outcome).

- MAE (median model) **5.877** vs best baseline 6.404: **8.2%** better
- RMSE (mean model) **7.623** vs best baseline 8.112: **6.0%** better
- Weekly within-position Spearman **0.338** vs 0.238 (last-3) / 0.230 (season avg)

| position   | model           |    n |   mae |   rmse |   spearman |
|:-----------|:----------------|-----:|------:|-------:|-----------:|
| ALL        | LightGBM        | 2088 | 6.018 |  7.623 |      0.338 |
| ALL        | LightGBM median | 2088 | 5.877 |  7.642 |      0.336 |
| ALL        | Last-3 avg      | 2088 | 6.732 |  8.581 |      0.238 |
| ALL        | Season avg      | 2088 | 6.404 |  8.112 |      0.23  |
| QB         | LightGBM        |  288 | 6.279 |  7.83  |      0.285 |
| QB         | LightGBM median |  288 | 6.365 |  7.865 |      0.275 |
| QB         | Last-3 avg      |  288 | 7.047 |  9.035 |      0.141 |
| QB         | Season avg      |  288 | 7.019 |  8.907 |      0.103 |
| RB         | LightGBM        |  648 | 6.103 |  7.816 |      0.419 |
| RB         | LightGBM median |  648 | 5.933 |  7.895 |      0.423 |
| RB         | Last-3 avg      |  648 | 6.749 |  8.769 |      0.361 |
| RB         | Season avg      |  648 | 6.213 |  8.067 |      0.413 |
| WR         | LightGBM        |  864 | 6.062 |  7.549 |      0.353 |
| WR         | LightGBM median |  864 | 5.855 |  7.504 |      0.356 |
| WR         | Last-3 avg      |  864 | 6.741 |  8.422 |      0.271 |
| WR         | Season avg      |  864 | 6.509 |  8.066 |      0.256 |
| TE         | LightGBM        |  288 | 5.43  |  7.182 |      0.293 |
| TE         | LightGBM median |  288 | 5.331 |  7.241 |      0.291 |
| TE         | Last-3 avg      |  288 | 6.352 |  8.151 |      0.177 |
| TE         | Season avg      |  288 | 5.907 |  7.489 |      0.149 |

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
|       0.05 |                  0.053 |     0.358 |
|       0.1  |                  0.104 |     0.666 |
|       0.25 |                  0.263 |     1.393 |
|       0.5  |                  0.519 |     2.052 |
|       0.75 |                  0.762 |     1.929 |
|       0.9  |                  0.901 |     1.214 |
|       0.95 |                  0.954 |     0.76  |

- 80% interval (q10-q90) coverage: **79.7%** (target 80%)
- 50% interval (q25-q75) coverage: **49.9%** (target 50%)

![Calibration](calibration.png)

## Feature importance (gain, mean model)
![Feature importance](feature_importance.png)
