# Advisor

> **Morning summary:** _in progress; written when the work finishes._

## Checklist

Each item lands on its own branch, merged into `dev` with ruff and tests passing.

- [x] 1. Data: Sleeper player directory (injuries), cached and refreshed at most daily
- [x] 1. Data: current starters, IR list, roster limits and trade deadline from Sleeper
- [x] 2. Engine: faster lineups + simulator split into "draw scores" and "season from scores"
- [x] 2. Engine: multi-team transfers (2- and 3-way trades, adds and drops)
- [ ] 2. Advisor: start/sit vs current Sleeper starters
- [ ] 2. Advisor: waiver adds/drops + K/DEF streaming
- [ ] 2. Advisor: IR stashes
- [ ] 2. Advisor: 2-team trades
- [ ] 2. Advisor: 3-way trades
- [ ] 2. Advisor: drafted trade messages
- [ ] 3. API: `GET /advisor/{team_id}` (cached) and `POST /advisor/chat`
- [ ] 4. LLM: provider interface (Gemini, Claude, fake) with function calling and error handling
- [ ] 5. Frontend: Advisor page (cards, copy buttons, chat panel)
- [ ] 6. Tests: unit, API (fake LLM), integration (real data), Playwright (fake provider)
- [ ] 6. Release: all layers green, merge to `main`, CI green

## Design and tradeoffs

### Data

- **Injury status comes from Sleeper's player directory** (`/players/nfl`, about 15 MB and
  12k players). Sleeper asks clients to fetch it at most once a day, so the raw response is
  cached in `data/raw/sleeper_players.json` and reused until it's 24 hours old
  (`ingest/sleeper_players.py`). If a refresh fails, a stale cache is used: injury data a day
  old beats none. Our nflverse data has roster status (ACT/RES), but not Sleeper's
  Out/IR/PUP labels, which are what decide IR-slot eligibility in the league.
- **IR eligibility follows the league's own settings.** IR/PUP/NFI always qualify, and Out,
  Doubtful, Sus, NA, DNR and COV qualify only if the league allows them (`reserve_allow_*`).
  This league allows Out, Sus, DNR and NA, but not Doubtful.
- **Roster state from Sleeper rosters:** `starters` (in slot order; `"0"` means an empty
  slot), `reserve` (IR), `taxi`, and the active roster size. Unmatched players still count
  toward the roster limit, so the size comes from Sleeper's raw list, not from the players we
  could match. Limits come from `roster_positions` (starters + `BN`) and
  `settings.reserve_slots` (IR slots aren't listed in `roster_positions`).
- **Better ID matching:** the directory includes GSIS IDs, used as a fallback when nflverse
  rosters don't carry a player's Sleeper ID.
- **Trade deadline:** `settings.trade_deadline` (99 means none). This league's deadline was
  week 13, so trades can't be processed in week 14. The advisor still searches for them
  (useful earlier in a season) but says so clearly.

### Simulation engine changes

- **Lineups are about 300x faster.** `choose_lineup` filtered a pandas DataFrame per slot,
  about 22 ms a call, and one season simulation makes 32 calls. It's now plain Python over
  the roster's rows (1 ms), and `lineup_from_lookup` uses a precomputed
  `{player: (position, mean)}` map per week (70 µs). Same rules (most restrictive slot
  first, best projection wins, ties to roster order). A test checks it against the original
  pandas version, kept as the spec, and the real league's 1,232 lineups were identical.
- **`playoff_odds` = `team_scores` + `season_odds`.** The advisor compares hundreds of roster
  scenarios. Splitting "simulate each team's weekly scores" from "play out standings and the
  bracket from those scores" means a scenario re-scores only the teams a move touches, while
  every other team's score arrays are reused.
- **Moves are one general thing.** `apply_moves(rosters, transfers, adds, drops)` takes
  `(player, from_team, to_team)` triples, so a 2-team trade, a 3-way trade and a waiver claim
  all go through one validated path: a player must be on the giving team, can't move twice,
  and can't be added if already rostered. `evaluate_trade` is now a thin wrapper over
  `evaluate_moves`, so the existing API is unchanged.
- **Common random numbers.** Every scenario uses the same draws for the same player, so a
  1-point difference between "before" and "after" is the move, not simulation noise. This
  is what makes small odds changes meaningful at a few thousand simulations.

## Design and tradeoffs (continued)

