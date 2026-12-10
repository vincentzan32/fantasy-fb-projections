"""Start/sit: the best lineup for next week vs the lineup currently set on the platform."""

from ffproj.advisor.context import AdvisorContext
from ffproj.advisor.sim import Evaluator
from ffproj.simulate.engine import assign_slots
from ffproj.simulate.league import SLOT_ELIGIBILITY

RISKY = {"Questionable", "Doubtful"}


def opponent(ctx: AdvisorContext, week: int, team_id: str | None = None) -> str | None:
    """The team `team_id` plays in a regular-season `week`, if the schedule says."""
    tid = team_id or ctx.team_id
    for m in ctx.league.schedule:
        if m.week == week and tid in (m.team_a, m.team_b):
            return m.team_b if m.team_a == tid else m.team_a
    return None


def best_lineup(ctx: AdvisorContext, ev: Evaluator, team_id: str, week: int
                ) -> list[tuple[str, str]]:
    """[(slot, player_id)] of the best lineup by mean projection, in the platform's slot
    order when it's known."""
    lk = ev.lookups.get(week, {})
    roster = ctx.active_roster(team_id)
    filled = assign_slots([(lk[p][1], lk[p][0], p) for p in roster if p in lk],
                          ctx.league.slots)
    order = ctx.league.starter_slots or list(ctx.league.slots)
    rank = {s: i for i, s in enumerate(dict.fromkeys(order))}
    return sorted(filled, key=lambda sp: rank.get(sp[0], len(rank)))


def start_sit(ctx: AdvisorContext, ev: Evaluator) -> dict:
    """Swaps that turn the current lineup into the best one.

    Each swap carries its projected gain and the head-to-head win probability with just that
    swap made. The opponent is assumed to start their own best lineup by our projections.
    """
    week = ctx.next_week
    lk = ev.lookups.get(week, {})
    me = ctx.me
    slots_order = ctx.league.starter_slots
    current = list(me.starters) if me.starters else []
    have_current = bool(current) and len(current) == len(slots_order)

    best = best_lineup(ctx, ev, ctx.team_id, week)
    best_ids = [p for _, p in best]
    proj = {p: lk[p][1] if p in lk else 0.0 for p in set(best_ids) | {p for p in current if p}}

    opp = opponent(ctx, week)
    opp_lineup = ev.lineup(ctx.active_roster(opp), week) if opp else None

    def win(lineup):
        return None if opp_lineup is None else round(ev.win_prob(lineup, opp_lineup, week), 4)

    alerts = []
    swaps = []
    if have_current:
        cur_ids = [p for p in current if p]
        for slot, p in zip(slots_order, current, strict=True):
            if p is None:
                alerts.append(f"Your {slot} slot is empty.")
            elif p not in lk:
                why = ctx.why_no_projection(p, week)
                alerts.append(f"{ctx.info(p).name} is in your lineup but won't play ({why}).")
            elif ctx.info(p).injury_status in RISKY:
                alerts.append(f"{ctx.info(p).name} is {ctx.info(p).injury_status}: check news "
                              "before kickoff (projections don't account for it).")
        ins = [p for p in best_ids if p not in cur_ids]
        outs = [(slot, p) for slot, p in zip(slots_order, current, strict=True)
                if p is None or p not in best_ids]
        for p_in in sorted(ins, key=lambda p: -proj[p]):
            pos = lk[p_in][0]
            fits = [o for o in outs if pos in SLOT_ELIGIBILITY.get(o[0], set())]
            pick = min(fits or outs, key=lambda o: proj.get(o[1], 0.0) if o[1] else -1.0,
                       default=None)
            if pick is None:
                continue
            outs.remove(pick)
            slot, p_out = pick
            lineup = [p_in if q == p_out else q for q in cur_ids] if p_out else cur_ids + [p_in]
            swaps.append({
                "start": ctx.card(p_in, week),
                "bench": ctx.card(p_out, week) if p_out else None,
                "slot": slot,
                "gain": round(proj[p_in] - (proj.get(p_out, 0.0) if p_out else 0.0), 2),
                "win_prob_after": win(lineup),
            })
        current_pts = sum(proj.get(p, 0.0) for p in cur_ids)
        win_current = win(cur_ids)
    else:
        current_pts, win_current = None, None
        alerts.append("Couldn't read your current lineup from the league platform; showing "
                      "the best lineup only.")

    best_pts = sum(proj[p] for p in best_ids)
    if len(best_ids) < sum(ctx.league.slots.values()):
        alerts.append("You don't have enough healthy players to fill every slot: "
                      "see the waiver adds.")
    return {
        "week": week,
        "opponent": None if opp is None else {"team_id": opp,
                                              "name": ctx.league.team(opp).name},
        "current": ([{"slot": s, "player": ctx.card(p, week) if p else None}
                     for s, p in zip(slots_order, current, strict=True)]
                    if have_current else []),
        "best": [{"slot": s, "player": ctx.card(p, week)} for s, p in best],
        "swaps": swaps,
        "projected_current": None if current_pts is None else round(current_pts, 2),
        "projected_best": round(best_pts, 2),
        "win_prob_current": win_current,
        "win_prob_best": win(best_ids),
        "alerts": alerts,
    }
