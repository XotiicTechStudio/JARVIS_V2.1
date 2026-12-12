"""The Worlds: a standalone service next to JARVIS (runs when JARVIS is closed).

- `worlds.trading`: the Stock Market World (indicators, strategies, risk, paper broker, backtests).
- `worlds.agents`: the AI Agent World (agents, teams, tasks, media factory) - coming next.

Nothing here imports `jarvis`; JARVIS talks to the Worlds through their API.
"""

__version__ = "0.1.0"
