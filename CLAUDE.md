# Fantasy Football Projection & League Assistant

## How to work with me

I'm building this to learn and to talk about it confidently in SWE interviews. Follow these rules:

- **Work in phases** (below). Don't build ahead of the current phase.
- **Before writing significant code, propose the approach** (data model, file layout, library choice) and the tradeoffs. Wait for my OK on design decisions.
- **Explain non-obvious code** briefly as you write it, especially ML and stats choices.
- Keep code simple and readable. Prefer clear functions over clever abstractions.
- Write tests for data processing, feature engineering, and simulation logic.
- Never commit secrets. Use a `.env` file (gitignored) and provide `.env.example`.

## Project summary

A web app for my 8-team full-PPR fantasy football league that:

1. Predicts each player's weekly fantasy points with an ML model trained on historical NFL data.
2. Quantifies uncertainty in those predictions.
3. Uses Monte Carlo simulation for start/sit decisions, trade evaluation, and league playoff odds.
4. Evaluates the model against baselines with honest, reproducible metrics.

## Tech stack

- **Language:** Python 3.11+
- **Data:** `nflreadpy` (nflverse) for play-by-play, weekly player stats, rosters, snap counts, schedules. Fall back to `nfl_data_py` only if needed.
- **ML:** LightGBM (or XGBoost), scikit-learn for splits and metrics, pandas/numpy
- **API:** FastAPI + Pydantic
- **Database:** PostgreSQL via SQLAlchemy, with Alembic migrations
- **Frontend:** React + TypeScript (Vite), TailwindCSS
- **League data:** platform API (ESPN via `espn-api`, or Sleeper's public API; set in config)
- **Testing:** pytest
- **Deployment:** Railway (API + Postgres), frontend on Vercel or Railway
- **CI:** GitHub Actions running lint (ruff) and tests on every push

## Repo structure

```
fantasy-fb-projections/
├── CLAUDE.md
├── README.md
├── .env.example
├── .gitignore
├── pyproject.toml
├── data/                  # local cache, gitignored
├── notebooks/             # exploration only, not production code
├── src/ffproj/
│   ├── config.py
│   ├── ingest/            # nflverse + league API loaders
│   ├── features/          # feature engineering
│   ├── models/            # training, prediction, evaluation
│   ├── simulate/          # Monte Carlo engine
│   ├── db/                # SQLAlchemy models, session, migrations
│   └── api/               # FastAPI app and routes
├── scripts/               # CLI entry points: ingest, train, backtest
├── tests/
└── frontend/
```

## Phases

### Phase 1: Data ingestion
- Load weekly player stats, rosters, snap counts, and schedules for the 2018–2025 seasons.
- Compute full-PPR fantasy points from raw stats myself (don't trust a precomputed column without checking it).
- Store cleaned data in Postgres. Make the ingest script idempotent, so re-running doesn't duplicate rows.
- Tests: fantasy point calculation on hand-checked examples.

### Phase 2: Features + baselines
- One row per player-week. Features must use **only information available before that week's games** (no leakage). Candidates:
  - rolling averages of points, targets, carries, snap share, target share (last 3 / 5 / season)
  - opponent's points allowed to the position (rolling)
  - home/away, rest days
  - Vegas implied team total and spread, if available in nflverse schedules
  - position, age, games played
- Baselines to beat:
  1. last-3-week average
  2. season-to-date average
- Tests: a leakage test that asserts no feature for week N uses week N or later data.

### Phase 3: Model + evaluation
- Train one LightGBM model per position (QB/RB/WR/TE), or one model with position as a feature. Propose which and why.
- **Time-based split only:** train on earlier seasons, validate on a later season, test on the most recent full season. Never random-split.
- Metrics: MAE and RMSE overall and by position, compared to both baselines. Also report rank correlation (Spearman) within position per week, since start/sit decisions depend on ranking.
- Uncertainty: quantile regression (e.g., 10th/50th/90th percentiles) or empirical residual distributions by position. Propose which.
- Save a backtest report (markdown + plots) to `reports/`.

### Phase 4: Monte Carlo simulation
- Sample player outcomes from the uncertainty distributions.
- **Start/sit:** probability that player A outscores player B.
- **Trade evaluator:** simulated rest-of-season points for each team before and after a trade.
- **Playoff odds:** simulate the remaining league schedule N times (e.g., 10,000) using league rosters and the league's tiebreakers.
- Tests: the simulation is deterministic with a fixed seed, and probabilities sum correctly.

### Phase 5: API + league integration
- Pull league rosters, matchups, and schedule from the league platform API.
- Endpoints (draft):
  - `GET /players/{id}/projection?week=`
  - `GET /startsit?a=&b=&week=`
  - `POST /trade/evaluate`
  - `GET /league/playoff-odds`
- Scheduled job to refresh data and predictions weekly.

### Phase 6: Frontend + deploy
- Pages: player search with projection ranges, start/sit compare, trade evaluator, playoff odds table.
- Deploy API, database, and frontend. Add the live URL to the README.

### Phase 7: Polish
- README with an architecture diagram, model results table vs baselines, and screenshots.
- CI passing. Clean commit history.

## Definition of done

- Model beats both baselines on the held-out test season, with numbers in the README.
- Live deployed URL used by my league.
- I can explain every design decision: features, split, model choice, uncertainty method, simulation.
