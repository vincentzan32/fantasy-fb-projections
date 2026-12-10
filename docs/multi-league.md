# Connecting any league

Until now the app served one league, set in `.env` (`LEAGUE_PLATFORM`, `LEAGUE_ID`). This
lets anyone connect their own league from the browser, while the site's league stays the
default.

## Checklist

- [x] Design (this doc)
- [x] Backend: every league endpoint takes `league=`; connect endpoints; scoring detection
- [x] Per-format features, models and projections (full PPR, half PPR, standard)
- [x] Frontend: league switcher and connect dialog; every page league- and format-aware
- [x] Tests (unit, API, integration, e2e), docs, README
- [ ] Release: all layers green, merge to `main`, CI green

## Decisions

**Platforms: Sleeper and public ESPN leagues.**
- Sleeper's API is public. A manager types their username and picks one of their leagues
  (or pastes a league ID or URL), then picks their team. Their own roster is preselected.
- ESPN works by league ID, but only for leagues set to public. Private ESPN leagues need
  the user's login cookies (`espn_s2`, `SWID`). Those are account credentials, and a public
  site shouldn't collect them, so a private league gets a clear "make it public or use
  Sleeper" message. The site's own league can still use cookies from `.env`, as before.

**Scoring: one model set per format, not per league.**
- Formats: full PPR (1 point per reception), half PPR (0.5) and standard (0). Together
  they cover the large majority of leagues.
- Each league uses the format closest to its reception scoring. Every other difference
  from that format (6-point passing TDs, TE premium, −2 interceptions) is listed as a note
  in the UI, the same way scoring drift was reported before.
- Alternatives considered:
  - *Warn only:* cheap, but pass-catchers would be overvalued in half-PPR and standard
    leagues, skewing start/sit and trade numbers.
  - *Predict each stat and score it per league:* the most flexible, but it means redoing
    the model, the uncertainty method and the backtest.
- No re-ingest is needed. The stored points are full PPR (with −1 interceptions, this
  league's rule), and `player_weeks` keeps raw receptions. So:
  - half PPR = PPR − 0.5 × receptions
  - standard = PPR − receptions

  Features, training targets, models and projections are built per format from that.
  Kickers and defenses don't catch passes, so their model is shared across formats.

**No accounts.** The browser remembers the chosen league and team (`localStorage`), and
every request names its league (`?league=sleeper:123…`). The server stays stateless.

## How it works

- **League key:** `sleeper:<id>`, `espn:<id>` or `demo`. No key means the site's league.
- **API:**
  - League endpoints (`/league`, `/league/owners`, `/league/playoff-odds`,
    `/trade/evaluate`, `/advisor/*`) take `league=`.
  - Projection endpoints take `scoring=` (`ppr`, `half` or `std`).
  - `GET /connect/sleeper/{username}` lists a user's leagues for the season.
  - To check a league before connecting it, the UI loads `GET /league/owners?league=<key>`:
    it fails the way the league would (404, 403 for a private ESPN league) and returns the
    teams with their platform user ids, so a Sleeper user's own team can be preselected.
    No separate endpoint was needed.
- **Caching:** each league is fetched at most every 10 minutes and the cache holds the 64
  most recent leagues. Advisor reports are cached per league, team, projection batch and
  league state, as before.
- **Validation:** league IDs must be digits (at most 25). Usernames are checked against
  Sleeper's allowed characters. A malformed key returns 400, a private ESPN league 403, a
  missing league 404 and an unreachable platform 502, each with a message the UI shows
  as-is.
- **Your team:** MY_TEAM only applies to the site's own league. For a connected league the
  browser stores the team you picked (preselected by your Sleeper user id).
- **Frontend:** `LeagueProvider` keeps the active league, loads its owners once and points
  every API call at it (`league=` on league calls, `scoring=` on projection calls). Pages
  remount when the league or format changes, so nothing shows the previous league's data.
- **Models:** `model_artifacts/current/{ppr,half,std}` hold the offense models and
  `current/special` the shared K/DEF model. Projections are stored with a `scoring` column
  (migration `5c0f3e2a9b71`); a format that was never projected falls back to full PPR.

## Results

Held-out 2025 season, fantasy-relevant players, median-model MAE vs the best baseline:

| Format | Model | Best baseline | Better by | 80% interval coverage |
|---|---|---|---|---|
| Full PPR | 5.854 | 6.376 | 8.2% | 80.2% |
| Half PPR | 5.372 | 5.882 | 8.7% | 79.3% |
| Standard | 4.949 | 5.499 | 10.0% | 78.8% |

Full-PPR numbers are identical to before the change (the features didn't change, only
their names).

## Tests

- Unit: league keys and their errors, scoring-format detection and notes (Sleeper and
  ESPN), per-format points and features (K/DEF unchanged across formats), the API's
  `league=` and `scoring=` parameters and error statuses, Sleeper connect against a mocked
  API, advice cached per league, projections stored and replaced per format (test DB).
- Integration: every format covers the same player-weeks, receivers project lower with
  fewer points per catch, K/DEF are equal across formats, migrations round-trip.
- E2E (`frontend/e2e/league.spec.ts`): demo league round trip, connecting by Sleeper
  username (team found by user id, half-PPR projections requested), league links and IDs,
  a private ESPN league's message. Sleeper and ESPN are mocked at `/api`.
