"""Drafted trade messages. Templates, not an LLM: the numbers in them are exactly the
simulated ones, and the same trade always gets the same text. Nothing is ever sent; the
app shows the draft with a copy button.

The pitch talks about what the other manager gains (their lineup, their odds), never how
much I gain: that's how trade offers get accepted.
"""

from ffproj.advisor.context import AdvisorContext


def _names(cards: list[dict]) -> str:
    names = [f"{c['name']} ({c['position']})" for c in cards]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _pitch(ctx: AdvisorContext, side: dict) -> str:
    """One honest sentence about what the trade does for the other team."""
    weeks = max(1, len(ctx.weeks))
    per_week = side["sim_points_delta"] / weeks
    title_b, title_a = side["champion_prob_before"], side["champion_prob_after"]
    po_b, po_a = side["playoff_prob_before"], side["playoff_prob_after"]
    if per_week >= 0.5:
        s = f"by my projections it adds about {per_week:.1f} points a week to your lineup"
    elif per_week > -0.5:
        s = "by my projections it's about even for your lineup"
    else:
        s = (f"by my projections it costs your lineup about {-per_week:.1f} points a week, "
             "but it balances your roster")
    if po_b is not None and po_a is not None and 0.02 < po_b < 0.98 and po_a - po_b >= 0.01:
        s += f" and moves your playoff odds from {po_b:.0%} to {po_a:.0%}"
    elif title_b is not None and title_a is not None and title_a - title_b >= 0.005:
        s += f" and nudges your title odds from {title_b:.0%} to {title_a:.0%}"
    return s


def two_team(ctx: AdvisorContext, trade: dict) -> str:
    owner = trade["partner"]["owner"]
    drops = trade.get("partner_drops") or []
    lines = [
        f"Hey {owner}! Trade idea: I send you {_names(trade['give'])} for "
        f"{_names(trade['get'])}.",
        f"{_pitch(ctx, trade['them']).capitalize()}.",
    ]
    if drops:
        lines.append(f"(You'd need to free a roster spot, e.g. by dropping {_names(drops)}.)")
    lines.append("Let me know what you think. Happy to tweak it.")
    return " ".join(lines)


def three_way(ctx: AdvisorContext, trade: dict) -> str:
    b, c = trade["teams"]
    moves = "; ".join(f"{m['from']['owner']} sends {_names([m['player']])} to "
                      f"{m['to']['owner']}" for m in trade["moves"])
    lines = [f"Hey {b['owner']} and {c['owner']}! I've got a 3-way trade idea: {moves}."]
    for t in (b, c):
        lines.append(f"{t['owner']}: {_pitch(ctx, trade['others'][t['team_id']])}.")
    lines.append("Everyone gives one player and gets one, so no one has to drop anybody. "
                 "Interested?")
    return " ".join(lines)
