"""Every recommendation for one team, as JSON-ready dicts (what GET /advisor returns)."""

from ffproj.advisor import ir, lineup, trades, waivers
from ffproj.advisor.context import AdvisorContext
from ffproj.advisor.sim import Evaluator


def advise(ctx: AdvisorContext, include_trades: bool = True) -> dict:
    ev = Evaluator(ctx.league, ctx.book, ctx.n_sims, ctx.seed)
    base = ev.odds()
    me = ctx.me
    row = base.loc[ctx.team_id]
    league = ctx.league
    notes = list(league.notes)
    if not league.trades_open:
        notes.append(f"The trade deadline (week {league.trade_deadline}) has passed, so the "
                     "platform won't process trades this season. Trade ideas are shown for "
                     "reference only.")
    if ctx.league.current_week in ctx.league.playoff_weeks:
        notes.append("Playoff weeks: head-to-head win chances need the bracket matchup, "
                     "which isn't modeled; title odds are.")
    notes.append("Free agents may still be on waivers (claims process on the platform's "
                 "schedule).")
    return {
        "team": {"team_id": me.team_id, "name": me.name, "owner": me.owner or me.name},
        "season": ctx.season, "week": ctx.next_week, "weeks": ctx.weeks,
        "n_sims": ctx.n_sims, "seed": ctx.seed,
        "odds": {"playoff_prob": _f(row["playoff_prob"]),
                 "champion_prob": _f(row["champion_prob"]),
                 "sim_points": _f(row["sim_points"])},
        "roster": {"active": len(ctx.active_roster()),
                   "max_active": league.max_active,
                   "open_spots": ctx.open_roster_spots(),
                   "ir_slots": league.ir_slots, "open_ir_slots": ctx.open_ir_slots()},
        "start_sit": lineup.start_sit(ctx, ev),
        "waivers": waivers.waivers(ctx, ev),
        "streaming": waivers.streaming(ctx, ev),
        "ir": {"open_slots": ctx.open_ir_slots(), "move_to_ir": ir.move_to_ir(ctx),
               "stashes": ir.stashes(ctx, ev)},
        "trades": {
            "open": league.trades_open, "deadline": league.trade_deadline,
            "two_team": trades.two_team(ctx, ev) if include_trades else [],
            "three_way": trades.three_way(ctx, ev) if include_trades else [],
        },
        "notes": notes,
    }


def _f(v):
    try:
        return None if v is None or v != v else float(v)
    except TypeError:
        return None
