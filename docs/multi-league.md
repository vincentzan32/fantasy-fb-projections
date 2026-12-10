# Connecting any league

Until now the app served one league, set in `.env` (`LEAGUE_PLATFORM`, `LEAGUE_ID`). This
lets anyone connect their own league from the browser, while the site's league stays the
default.

## Checklist

- [x] Design (this doc)
- [x] Backend: every league endpoint takes `league=`; connect endpoints; scoring detection
- [ ] Per-format features, models and projections (full PPR, half PPR, standard)
- [ ] Frontend: league switcher and connect dialog; every page league- and format-aware
- [ ] Tests (unit, API, integration, e2e), docs, README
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
  - `GET /connect/{platform}/{league_id}` checks that a league loads and returns its
    teams, scoring format and notes.
- **Caching:** each league is fetched at most every 10 minutes and the cache holds the 64
  most recent leagues. Advisor reports are cached per league, team, projection batch and
  league state, as before.
- **Validation:** league IDs must be digits (at most 25). Usernames are checked against
  Sleeper's allowed characters. A bad or private league returns 404 or 403 with a message
  the UI shows as-is.
