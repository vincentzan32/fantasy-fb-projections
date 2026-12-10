"""Advisor: recommended moves for one fantasy team.

Every number comes from our projections and the Monte Carlo simulator; nothing here calls
an LLM. The chat layer (advisor.chat) only explains these results.

Layout:
    context.py   inputs gathered into one AdvisorContext (pure data)
    sim.py       Evaluator: cached scenario simulation with common random numbers
    lineup.py    start/sit vs the lineup currently set on the platform
    waivers.py   free-agent adds/drops and K/DEF streaming
    ir.py        IR moves and stashes
    trades.py    2-team and 3-way trade search
    messages.py  drafted trade messages (templates, never sent)
    report.py    everything for one team, as JSON-ready dicts
"""
