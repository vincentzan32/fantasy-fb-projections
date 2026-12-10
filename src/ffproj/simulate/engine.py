"""Monte Carlo engine: start/sit, team scores, playoff odds, and trade evaluation.

Projections come in as a "book": {week: DataFrame indexed by player_id with columns
position, mean, q0.05 ... q0.95}. Players missing from a week (bye, injured, unmodeled)
score zero that week and are never started.

Determinism: everything takes a `seed` and draws from one numpy Generator in a fixed order
(players sorted by id, weeks ascending), so identical inputs give identical outputs.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ffproj.simulate.distributions import sample
from ffproj.simulate.league import SLOT_ELIGIBILITY, UNMODELED_SLOTS, League

QCOLS = ["q0.05", "q0.10", "q0.25", "q0.50", "q0.75", "q0.90", "q0.95"]
DEFAULT_SIMS = 10_000

Book = dict[int, pd.DataFrame]


# --------------------------------------------------------------------------- sampling
@dataclass
class Draws:
    """Sampled points: draws[week][player_id] -> array of n_sims outcomes."""
    by_week: dict[int, dict[str, np.ndarray]]
    n_sims: int

    def get(self, week: int, player_id: str) -> np.ndarray:
        return self.by_week[week].get(player_id, np.zeros(self.n_sims))


def draw_players(book: Book, player_ids: set[str], weeks: list[int], n_sims: int,
                 rng: np.random.Generator) -> Draws:
    ids = sorted(player_ids)
    by_week = {}
    for w in weeks:
        proj = book.get(w, pd.DataFrame(columns=["mean", *QCOLS]))
        p = proj.reindex(ids)
        s = sample(p[QCOLS].to_numpy(dtype=float), p["mean"].to_numpy(dtype=float), n_sims, rng)
        by_week[w] = dict(zip(ids, s, strict=True))
    return Draws(by_week, n_sims)


# --------------------------------------------------------------------------- start/sit
def start_sit(proj_a: pd.Series, proj_b: pd.Series, n_sims: int = DEFAULT_SIMS,
              seed: int = 0) -> dict:
    """P(player A outscores player B) in one week. Ties split evenly so p_a + p_b = 1."""
    rng = np.random.default_rng(seed)
    q = np.vstack([proj_a[QCOLS].to_numpy(float), proj_b[QCOLS].to_numpy(float)])
    m = np.array([proj_a["mean"], proj_b["mean"]], dtype=float)
    a, b = sample(q, m, n_sims, rng)
    p_a = float(np.mean(a > b) + 0.5 * np.mean(a == b))
    return {
        "p_a": p_a, "p_b": 1.0 - p_a, "n_sims": n_sims,
        "a": _summary(a), "b": _summary(b),
        "margin": _summary(a - b),
    }


def _summary(x: np.ndarray) -> dict:
    return {"mean": float(x.mean()), "p10": float(np.percentile(x, 10)),
            "p50": float(np.percentile(x, 50)), "p90": float(np.percentile(x, 90))}


# --------------------------------------------------------------------------- lineups
def choose_lineup(player_ids: list[str], week_proj: pd.DataFrame, slots: dict) -> list[str]:
    """Start the highest-projected eligible player in each slot (by mean projection).

    Fixed slots (QB, RB, ...) are filled before flex slots so a flex never steals a player
    a dedicated slot needed. Decisions use projections only, never sampled outcomes, as a
    real manager would.
    """
    avail = week_proj.reindex([p for p in player_ids if p in week_proj.index])
    avail = avail.sort_values("mean", ascending=False)
    starters: list[str] = []
    order = sorted((s for s in slots if s in SLOT_ELIGIBILITY),
                   key=lambda s: len(SLOT_ELIGIBILITY[s]))  # most restrictive first
    for slot in order:
        elig = SLOT_ELIGIBILITY[slot]
        for _ in range(slots[slot]):
            pick = avail[avail["position"].isin(elig) & ~avail.index.isin(starters)]
            if not pick.empty:
                starters.append(pick.index[0])
    return starters


def team_scores(rosters: dict[str, list[str]], book: Book, draws: Draws, weeks: list[int],
                slots: dict, rng: np.random.Generator,
                unavailable_first_week: set | None = None) -> dict[str, np.ndarray]:
    """Simulated points per team: {team_id: array (n_weeks, n_sims)}."""
    out = {}
    for tid in sorted(rosters):
        weekly = []
        for wi, w in enumerate(weeks):
            proj = book.get(w, pd.DataFrame(columns=["position", "mean"]))
            roster = rosters[tid]
            if wi == 0 and unavailable_first_week:
                roster = [p for p in roster if p not in unavailable_first_week]
            starters = choose_lineup(roster, proj, slots)
            pts = np.zeros(draws.n_sims)
            for pid in starters:
                pts += draws.get(w, pid)
            for slot, (mu, sd) in UNMODELED_SLOTS.items():
                for _ in range(slots.get(slot, 0)):
                    pts += rng.normal(mu, sd, draws.n_sims)
            weekly.append(pts)
        out[tid] = np.array(weekly).reshape(len(weeks), draws.n_sims)
    return out


# --------------------------------------------------------------------------- playoff odds
def playoff_odds(league: League, book: Book, n_sims: int = DEFAULT_SIMS, seed: int = 0,
                 rosters: dict[str, list[str]] | None = None, draws: Draws | None = None,
                 ) -> pd.DataFrame:
    """Simulate the rest of the season: regular season -> seeds -> playoff bracket."""
    rosters = rosters or {t.team_id: t.player_ids for t in league.teams}
    weeks = league.remaining_weeks
    sim_weeks = league.sim_weeks
    rng = np.random.default_rng(seed)
    if draws is None:
        draws = draw_players(book, {p for r in rosters.values() for p in r}, sim_weeks, n_sims,
                             rng)
    scores = team_scores(rosters, book, draws, sim_weeks, league.slots,
                         np.random.default_rng(seed + 1), league.unavailable_now)
    n_reg = len(weeks)

    team_ids = sorted(rosters)
    ix = {t: i for i, t in enumerate(team_ids)}
    n_t = len(team_ids)
    wins = np.array([[league.team(t).wins + 0.5 * league.team(t).ties] for t in team_ids],
                    dtype=float).repeat(n_sims, axis=1)
    pf = np.array([[league.team(t).points_for] for t in team_ids],
                  dtype=float).repeat(n_sims, axis=1)
    h2h = np.zeros((n_t, n_t, n_sims))  # h2h[i, j] = wins of i over j (remaining games)

    for wi, w in enumerate(weeks):
        for m in (m for m in league.schedule if m.week == w):
            a, b = ix[m.team_a], ix[m.team_b]
            sa, sb = scores[m.team_a][wi], scores[m.team_b][wi]
            a_win = (sa > sb) + 0.5 * (sa == sb)
            wins[a] += a_win
            wins[b] += 1 - a_win
            h2h[a, b] += a_win
            h2h[b, a] += 1 - a_win
    for t in team_ids:
        pf[ix[t]] += scores[t][:n_reg].sum(axis=0)

    seeds = _rank(wins, pf, h2h, league.tiebreaker)  # (n_teams, n_sims), 1 = best
    k = league.playoff_teams

    champ = finals = None
    if league.playoff_weeks and k in BRACKETS:
        # Playoff scores per team and round: real points for completed weeks, else simulated.
        po = np.zeros((n_t, len(league.playoff_weeks), n_sims))
        for r, w in enumerate(league.playoff_weeks):
            for t in team_ids:
                if (t, w) in league.actual_scores:
                    po[ix[t], r] = league.actual_scores[(t, w)]
                elif w in sim_weeks:
                    po[ix[t], r] = scores[t][sim_weeks.index(w)]
        champ, finals = _simulate_bracket(seeds, po, k)

    rows = []
    for t in team_ids:
        i = ix[t]
        row = {
            "team_id": t, "name": league.team(t).name,
            "wins": league.team(t).wins, "losses": league.team(t).losses,
            "ties": league.team(t).ties, "points_for": league.team(t).points_for,
            "playoff_prob": float(np.mean(seeds[i] <= k)),
            "first_seed_prob": float(np.mean(seeds[i] == 1)),
            "expected_wins": float(wins[i].mean()),
            "expected_seed": float(seeds[i].mean()),
            "ros_points_mean": float(scores[t][:n_reg].sum(axis=0).mean()),
            "seed_dist": [float(np.mean(seeds[i] == s)) for s in range(1, n_t + 1)],
            "finals_prob": None if finals is None else float(np.mean((finals == i).any(axis=0))),
            "champion_prob": None if champ is None else float(np.mean(champ == i)),
        }
        rows.append(row)
    df = pd.DataFrame(rows)
    sort = ["champion_prob", "playoff_prob"] if champ is not None else ["playoff_prob"]
    return df.sort_values(sort, ascending=False).reset_index(drop=True)


# Fixed (non-reseeding) brackets by playoff size. Each round is a list of games; an int is a
# seed, "Wk" is the winner of game k in the previous round. Matches Sleeper/ESPN defaults:
# with 6 teams, seeds 1-2 get byes and play the winners of 4v5 and 3v6.
BRACKETS = {
    4: [[(1, 4), (2, 3)], [("W0", "W1")]],
    6: [[(3, 6), (4, 5)], [(1, "W1"), (2, "W0")], [("W0", "W1")]],
    8: [[(1, 8), (4, 5), (2, 7), (3, 6)], [("W0", "W1"), ("W2", "W3")], [("W0", "W1")]],
}


def _simulate_bracket(seeds: np.ndarray, po: np.ndarray, k: int):
    """Play the bracket in every simulation at once.

    seeds: (n_teams, n_sims) final seed of each team. po: (n_teams, n_rounds, n_sims) scores.
    Returns (champion team index per sim, finalists array (2, n_sims)). Ties go to the
    higher seed.
    """
    n_sims = seeds.shape[1]
    sims = np.arange(n_sims)
    team_at_seed = np.argsort(seeds, axis=0)  # [seed-1, sim] -> team index
    prev: list[np.ndarray] = []
    finalists = None
    for r, games in enumerate(BRACKETS[k]):
        winners = []
        for a, b in games:
            ta = prev[int(a[1:])] if isinstance(a, str) else team_at_seed[a - 1]
            tb = prev[int(b[1:])] if isinstance(b, str) else team_at_seed[b - 1]
            sa, sb = po[ta, r, sims], po[tb, r, sims]
            a_better_seed = seeds[ta, sims] < seeds[tb, sims]
            a_wins = (sa > sb) | ((sa == sb) & a_better_seed)
            winners.append(np.where(a_wins, ta, tb))
            finalists = np.vstack([ta, tb])
        prev = winners
    return prev[0], finalists


def _rank(wins: np.ndarray, pf: np.ndarray, h2h: np.ndarray, tiebreaker: str) -> np.ndarray:
    """Final standings per simulation. Returns seeds (1 = best), shape (n_teams, n_sims)."""
    n_t, n_sims = wins.shape
    if tiebreaker == "points_for":
        # Sort by wins, then points-for. lexsort uses the last key as primary.
        order = np.lexsort((-pf, -wins), axis=0)  # (n_teams, n_sims): team index by rank
        seeds = np.empty_like(order)
        np.put_along_axis(seeds, order, np.arange(1, n_t + 1)[:, None].repeat(n_sims, 1), 0)
        return seeds
    if tiebreaker == "head_to_head":
        seeds = np.empty((n_t, n_sims), dtype=int)
        for s in range(n_sims):
            # Among teams tied on wins, h2h wins vs the other tied teams, then points-for.
            keys = []
            for i in range(n_t):
                tied = np.flatnonzero(wins[:, s] == wins[i, s])
                keys.append((-wins[i, s], -h2h[i, tied, s].sum(), -pf[i, s], i))
            for rank, (*_, i) in enumerate(sorted(keys), start=1):
                seeds[i, s] = rank
        return seeds
    raise ValueError(f"unknown tiebreaker {tiebreaker!r}")


# --------------------------------------------------------------------------- trades
def evaluate_trade(league: League, book: Book, team_a: str, team_b: str,
                   a_gives: list[str], b_gives: list[str], n_sims: int = DEFAULT_SIMS,
                   seed: int = 0) -> dict:
    """Rest-of-season points and playoff odds for both teams, before vs after a trade.

    Both scenarios reuse the same player draws (common random numbers), so the difference
    reflects the roster change rather than simulation noise.
    """
    before = {t.team_id: list(t.player_ids) for t in league.teams}
    for pid in a_gives:
        if pid not in before[team_a]:
            raise ValueError(f"{pid} is not on team {team_a}")
    for pid in b_gives:
        if pid not in before[team_b]:
            raise ValueError(f"{pid} is not on team {team_b}")
    after = {k: list(v) for k, v in before.items()}
    after[team_a] = [p for p in after[team_a] if p not in a_gives] + list(b_gives)
    after[team_b] = [p for p in after[team_b] if p not in b_gives] + list(a_gives)

    weeks = league.remaining_weeks
    rng = np.random.default_rng(seed)
    draws = draw_players(book, {p for r in after.values() for p in r}, league.sim_weeks,
                         n_sims, rng)
    odds_before = playoff_odds(league, book, n_sims, seed, before, draws).set_index("team_id")
    odds_after = playoff_odds(league, book, n_sims, seed, after, draws).set_index("team_id")

    def side(t):
        b, a = odds_before.loc[t], odds_after.loc[t]
        return {
            "team_id": t, "name": b["name"],
            "ros_points_before": b["ros_points_mean"], "ros_points_after": a["ros_points_mean"],
            "ros_points_delta": a["ros_points_mean"] - b["ros_points_mean"],
            "playoff_prob_before": b["playoff_prob"], "playoff_prob_after": a["playoff_prob"],
            "playoff_prob_delta": a["playoff_prob"] - b["playoff_prob"],
            "champion_prob_before": _opt(b["champion_prob"]),
            "champion_prob_after": _opt(a["champion_prob"]),
        }

    return {"team_a": side(team_a), "team_b": side(team_b), "weeks": weeks, "n_sims": n_sims}


def _opt(v):
    return None if v is None or pd.isna(v) else float(v)
