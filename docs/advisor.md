# Advisor

## Morning summary (Dec 10, 2026)

**Done.** The Advisor is built, tested and merged to `main` (CI green). Every checklist
item below is ticked. It's running locally at http://localhost:5173/advisor.

- **Engine** (no LLM): start/sit against your actual Sleeper lineup, waiver adds and
  drops, K/DEF streaming, IR moves and stashes, 2-team and 3-way trade ideas, and drafted
  trade messages. Messages are copy-only; nothing is ever sent.
- **API:** `GET /advisor/teams`, `GET /advisor/{team_id}` (about 7 s the first time, then
  cached per projection version and league state, under 0.5 s), `POST /advisor/chat`.
- **Chat:** Gemini with function calling over our own numbers, at most two LLM calls per
  question. It has "busy" and "not configured" handling and falls back to Flash-Lite when
  Flash is overloaded. A Claude provider is written, and a fake provider serves the tests.
- **Page:** a team picker (defaults to vzhang49), cards for every section with Copy
  buttons, and a chat panel, in the existing design, light and dark.
- **Tests:** 197 pytest tests (unit, API with the fake LLM, integration on the real
  league) and 13 Playwright tests (the 9 existing plus 4 for the Advisor, using the fake
  LLM). All pass, and CI is green on `main`.
- **Bug fixed along the way:** projections for weeks 16+ were about 25% too low because
  those weeks have no Vegas lines yet (see the note under Advisor engine). This skewed
  playoff odds and trade values.

**What it says for vzhang49 this morning** (20,000 simulations):
- 100% playoff odds, 44% title odds.
- Start **Sam LaPorta** over Woody Marks at FLEX: +3.4 points, and your win chance vs
  Chalsey goes from 66% to 70%. Jahmyr Gibbs is Questionable, so check the news.
- Add **Emmett Johnson**, drop J.K. Dobbins: title odds go from 44% to 47%.
- Stream the **Browns D/ST** over the Vikings this week (+2.6 points).
- No IR stash is worth a roster spot. The trade deadline (week 13) has passed, so the
  trade ideas are for reference only.

**Key decisions** (details below):
- The LLM never produces numbers. Projections and the simulator make every
  recommendation; the LLM can only call five tools over them and explain the results.
- Moves are judged by **title odds**, not points. You're already in the playoffs, so
  points in weeks that don't matter count for nothing. The screen weights each week by the
  chance it matters (the bye week, the rounds you might play).
- **Screen, then simulate:** a cheap expected-points pass ranks thousands of options, then
  full Monte Carlo runs on the top dozen, with common random numbers so before and after
  differ only by the move.
- **Realistic trades:** the other manager must not lose (win-win ideas first), and the
  deal must not look lopsided on paper.

**Left / caveats:**
- The Claude provider is unit-tested but has never been called live (no
  `ANTHROPIC_API_KEY`).
- Gemini's free tier is flaky. This morning every full Flash model (3.5 to 3.8) returned
  503 "high demand", and chat answered via Flash-Lite. If both are busy, the page says
  "Advisor is busy, try again in a minute".
- Waiver priority and FAAB aren't modeled. An IR player's return date is unknown, so a
  stash card is a labeled what-if. Players are simulated independently, so a QB and his WR
  don't move together.
- Not deployed yet (Phase 6). On Railway, set `GEMINI_API_KEY` and `MY_TEAM` as variables.
- `uvicorn --reload` hangs on this Windows machine after a change, so the dev API runs
  without `--reload`. Restart it after backend changes.

**Try it locally:**

```
docker compose up -d                                    # Postgres on :5433 (data is loaded)
.venv/Scripts/uvicorn ffproj.api.main:app --port 8000   # API; restart after backend changes
cd frontend && npm run dev                              # app on :5173
```

Open http://localhost:5173/advisor and pick any team from the dropdown. In `.env`:
`GEMINI_API_KEY` turns on chat, `LLM_PROVIDER=fake` gives canned answers with no network,
and `GEMINI_MODEL` / `GEMINI_FALLBACK_MODELS` change the models. Tests: `pytest`,
`cd frontend && npm run e2e`, and opt-in
`FFPROJ_LIVE_LLM=1 pytest tests/integration/test_live_llm.py`.

## Checklist

Each item lands on its own branch, merged into `dev` with ruff and tests passing.

- [x] 1. Data: Sleeper player directory (injuries), cached and refreshed at most daily
- [x] 1. Data: current starters, IR list, roster limits and trade deadline from Sleeper
- [x] 2. Engine: faster lineups + simulator split into "draw scores" and "season from scores"
- [x] 2. Engine: multi-team transfers (2- and 3-way trades, adds and drops)
- [x] 2. Advisor: start/sit vs current Sleeper starters
- [x] 2. Advisor: waiver adds/drops + K/DEF streaming
- [x] 2. Advisor: IR stashes
- [x] 2. Advisor: 2-team trades
- [x] 2. Advisor: 3-way trades
- [x] 2. Advisor: drafted trade messages
- [x] 3. API: `GET /advisor/{team_id}` (cached) and `POST /advisor/chat`
- [x] 4. LLM: provider interface (Gemini, Claude, fake) with function calling and error handling
- [x] 5. Frontend: Advisor page (cards, copy buttons, chat panel)
- [x] 6. Tests: unit, API (fake LLM), integration (real data), Playwright (fake provider)
- [x] 6. Release: all layers green, merge to `main`, CI green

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

### Advisor engine (`src/ffproj/advisor/`)

Pure functions over one `AdvisorContext` (league, masked projections, player info, free
agents, recent form). No database or network inside, so the unit tests build a 4-team league
by hand. One call, `report.advise(ctx)`, returns everything as JSON-ready dicts in about 6 s
for the real league at 20,000 simulations.

- **Unavailable players are removed from the projections**, not just flagged: Sleeper
  Out/IR/PUP/Sus/NA/DNR/COV players miss the current week, IR/PUP/NFI players (no return
  date) miss every week, and IR-slot players miss the current week. A removed player scores
  zero and is never started, so every recommendation sees the same reality.
- **Scenario evaluator (`sim.py`).** Each player's draws come from a generator seeded by
  `(seed, crc32(player), week)`. So a player scores the same in every scenario, adding a free
  agent doesn't shift anyone else's draws, and a scenario copy (the IR "if he returns" book)
  shares the baseline exactly. Team scores are cached by roster (a frozenset), so a trade
  re-scores only the teams it touches. `season_odds` turns scores into playoff and title
  odds; deltas below about 0.1 pp are noise.
- **Screen, then simulate.** Simulating every option (437 free agents x 17 room options, or
  1,400 trade pairs) is too slow, so candidates are screened with expected lineup points
  (sum of projected means of the best lineup each week, about 70 µs per roster-week), and
  only the best 8 to 12 per section are simulated.
- **Weeks are weighted by whether they can matter.** The first version's screen counted
  week 14 like week 16, and its top trade ideas were "+5 points" moves that changed nothing:
  my seed was locked, and seeds 1-2 have a first-round bye in week 15. The screen now
  weights each playoff week by the simulated chance the team plays that week (from the
  bracket, recorded by `season_odds` as `round_play_prob`), and regular-season weeks by how
  unsettled the team's seed is. The final ranking always uses simulated title odds.
- **Start/sit:** the best lineup by projection vs Sleeper's `starters`, paired into "start X
  over Y" swaps (same-slot pairs first). Each swap gets its projected gain and the
  head-to-head win probability with just that swap made, against the opponent's best
  lineup. It also flags starters who won't play (bye, Out, IR) and Questionable/Doubtful
  starters, since the model doesn't read injury news.
- **Waivers:** for each free agent (top 15 per position by projected points), the best way
  to make room: drop a player, use an open bench spot, or move an IR-eligible player to an
  open IR slot. Ties prefer open spot, then IR, then the drop with the fewest projected
  points. Positional need and byes come free with lineup-based value. The top 12 are
  simulated and ranked by title odds, then playoff odds, then points, with at most two per
  position since same-position adds are alternatives. **Streaming** lists K/DEF free agents
  who beat my current one next week, using their opponent from the schedule.
- **IR stashes** (only with an open IR slot): unrostered injured players the league lets
  straight into IR, with at least 8 points a game when healthy. The value is explicitly a
  scenario, "if he plays every playoff week", because return dates are unknown. It uses his
  model projection if he has one, otherwise his per-game average (this season, or last
  season if he played fewer than 3 games), rescaled to the model's level for that position
  and week (`form_scale`), with a typical spread. It's paired with the drop needed when he's
  activated. Players on my active roster who are IR-eligible get a "move to IR" card.
- **2-team trades:** 1-for-1 pairs screened for complementary needs (my lineup up, theirs
  not noticeably down); 2-for-2 built from the best 1-for-1 seeds; 2-for-1 adds one of my
  spare bench players as a sweetener. Realism has two parts. Lineup math: their raw lineup
  points drop at most 2, and their title and playoff odds at most 1 pp. Perceived value: a
  team can't send away more than 125% (+2 pts) of the projected points it gets back
  (`balanced`), since managers judge offers by player totals. Trades must raise my title
  odds by at least 0.3 pp. Win-win trades (they gain too) rank first. Kickers and defenses
  aren't traded, and a team that receives more players than it sends drops its weakest
  bench player.
- **3-way trades:** cycles (I send to B, B sends to C, C sends to me) over each team's 5 or 6
  most tradeable players (high projected points, low loss to their own lineup), with the same
  realism rules for both partners. Roster sizes never change.
- **Messages** are templates, not LLM output, so the numbers are exactly the simulated
  ones. The pitch is about the other manager's gain, never mine, and is honest when the
  trade is about even for them. Nothing is ever sent.

**Projection bug found while building this (fixed in `fix/future-week-lines`):**
projections for weeks without Vegas lines yet (16+) were about 25% lower across the board
(top-60 average 12.3 vs 16.4), because the model, trained on games that all had lines, read
"no line" as a bad sign. Comparisons across weeks were skewed (a week-15 bye cost more than
a week-16 bye), and IR stashes judged by per-game average looked too good. Missing lines
are now filled with each team's average implied total from its earlier games that season,
combined into a total and spread the same way real lines are. Weeks 14-18 now average
15.9 / 16.5 / 16.4 / 16.3 / 16.3. `form_scale` stays as a guard.

### API

- `GET /advisor/teams`: the league's teams plus `default_team_id`, from `MY_TEAM` (team name
  or manager name, any case).
- `GET /advisor/{team_id}`: the whole report, typed with Pydantic schemas (visible at
  `/docs`). It's cached by projection batch, team, and a fingerprint of the league (rosters,
  lineups, IR, records, week). Keying on projections alone would keep showing a player you
  just dropped until the next weekly predict. The first request takes about 8 s (league fetch,
  simulations) and repeats about 0.4 s. One lock means two tabs never compute the same report
  twice.
- `POST /advisor/chat` `{team_id, message, history}` returns `{reply, tools_used, provider,
  model}`. 429 "Advisor is busy, try again in a minute." when the LLM is rate limited or
  overloaded, 503 when no key is set, 502 for other LLM failures. Without a key, everything
  else still works.

### Chat (`advisor/llm.py`, `advisor/chat.py`)

- **The LLM explains; it never computes.** Its instructions include a compact JSON summary of
  the cached report (top 3 per section, odds as percentages), and it can call five tools that
  run our code: `get_recommendations(section)`, `compare_players(a, b, week)` (start/sit
  simulation), `evaluate_trade(give, get)` (full-league simulation with the realism rules),
  `get_playoff_odds()`, and `get_player(name)` (weekly projections, Sleeper injury status,
  who rosters him). The prompt requires every number to come from those, and tool errors
  come back as `{"error": ...}` so the model can explain them ("Ja'Marr Chase isn't on your
  team").
- **At most two LLM calls per question.** Call 1 may ask for tools (up to 4 run; any extra
  call still gets an error result, since both APIs need a result for every call). Call 2
  answers with tool calling switched off (`mode=NONE` / `tool_choice: none`). With the
  summary in the prompt, many questions are answered in one call.
- **Provider-agnostic.** `Provider.generate(system, history, tools, allow_tools)` over a
  neutral history (user / assistant / tool results). Each provider replays its own raw
  assistant turn unchanged within a request, since Gemini thought signatures and Claude
  thinking blocks must come back as they were sent.
  - **Gemini** (`google-genai`): default model `gemini-3.5-flash`, the newest Flash that
    answered on the key's free tier (3.7 and 3.8 Flash returned "high demand" 503s when I
    tested). Override with `GEMINI_MODEL`. 429 and 503 map to "busy".
  - **Gemini fallback:** on a 429/503 the same call is retried on `GEMINI_FALLBACK_MODELS`
    (default `gemini-3.5-flash-lite`), and only when all of them are busy does the user see
    "busy". On the morning of Dec 10 every full Flash model (3.5 to 3.8) answered 503 "high
    demand" while Flash-Lite answered in about a second. A question's second call stays on
    the model that made the first, because it replays that model's thought signatures. The
    response's `model` field says which model answered.
  - **Claude** (`anthropic`): `ANTHROPIC_MODEL` defaults to `claude-opus-5-5`, at low effort
    for short chat answers. Server-side refusal fallback is on
    (`server-side-fallback-2026-07-01`, `fallbacks="default"`), and 429/529 map to "busy".
    Not exercised live yet (no key).
  - **Fake**: picks a tool by keyword and summarizes its result. It's used by the unit/API
    tests and the Playwright run (`LLM_PROVIDER=fake`), so CI never touches the network or
    quota.
- Keys live in Settings (`.env`) and are only read by the backend. History from the browser
  is plain text (last 10 turns); messages are capped at 1,000 characters.

### Frontend (`frontend/src/pages/Advisor.tsx`)

- **One request per team.** The page fetches `GET /advisor/{team_id}` once and renders
  every card from it. The first load takes about 7 s (20,000 sims); after that the
  report is cached per projection version and loads in under half a second.
- **The team is in the URL** (`/advisor?team=3`), so a view can be linked or reloaded.
  With no `team` param the server picks `MY_TEAM` (`vzhang49`).
- **Cards follow the report's sections**: start/sit swaps (with injury alerts), waiver
  adds, K/DEF streaming, IR stashes, then 2-team and 3-way trade ideas. Each trade card
  shows both sides' title-odds change so a lopsided idea is visible at a glance.
- **Drafted messages are text plus a Copy button**, nothing more. The app has no way to
  send anything to Sleeper. The clipboard API has an `execCommand` fallback for
  non-HTTPS origins.
- **Chat panel** sits on the right (sticky on wide screens, below the report on narrow
  ones). It sends the last 10 turns as history and is reset when the team changes. A 429
  shows "Advisor is busy, try again in a minute"; a 503 says chat isn't configured, while
  the rest of the page keeps working.
- Deltas that round to zero print as `0.0` in neutral grey, so "+0.0 pp" never reads as a
  gain.

### Tests

| Layer | Where | What it checks |
|---|---|---|
| Unit | `tests/test_advisor.py` | A 4-team synthetic league with a fixed seed: identical reports on rerun, legal best lineups, waiver/IR room logic, trades only between owned players within roster limits, 3-way trades where each team gives and gets one, drafted messages that name the partner and every player and never read "8% to 8%" |
| API + chat | `tests/test_api.py`, `tests/test_chat.py` | Every advisor endpoint and error path (404, 503 no projections, 503 no key, 429 busy with `Retry-After`, 502) through a fake service; the two-call chat loop, tool errors fed back to the model, and both providers' message conversion. Fake LLM only, so no network in CI |
| Integration | `tests/integration/test_live_advisor.py` | The real league and projections: every recommendation is legal there (eligible, available starters in the platform's slots; adds are free agents; trades move owned players and fit roster limits; messages name the players), the report is cached, chat answers from the real report via the fake provider. Skips without the app database |
| Live LLM | `tests/integration/test_live_llm.py` | One real Gemini function-calling round trip. Opt-in (`FFPROJ_LIVE_LLM=1`) so it never spends quota by accident |
| End-to-end | `frontend/e2e/advisor.spec.ts` | Edge via Playwright against its own API (:8001, `LLM_PROVIDER=fake`) and a production build (:5174): every section renders, switching teams updates the URL and survives a reload, Copy puts the exact message on the clipboard, a suggestion and a follow-up get answers, a 429 shows the busy message. Fails on any console error |

Tests never touch the app database except read-only integration tests; the migration test
still refuses to run when `TEST_DATABASE_URL` equals `DATABASE_URL`.
