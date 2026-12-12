# Master brief (from the user, 2026-12-11): JARVIS + AI Agent World + Media Factory + Stock Market World

Condensed from the user's "MASTER CLAUDE PROMPT". Reference screenshots: a 3D "Conveyor" factory
(stations 01 Fresh idea → 02 Skeleton built → B-roll → Recorded → Approved, robot agents at desks,
"The floor right now" board, "Type / for commands" bar, Forge | Both | Arena tabs) and a purple
3D trading city (one tower per bot: QQQ, QQQ OG, QQQ TREND, SPY, VWAP, BUY THE DIP; robot at a desk
with SIGNAL SCANNER "EMA50 cross ▲ CALL · 0.49 ATR away · 31% charged", THOUGHTS log "FIRE ▲ CALL ×7
@ 3.53 … rode the trail +$161", QQQ 1-MIN chart with VWAP + EMA50, "EARNED · 23 TRADING DAYS",
day strip, trade ticker). The figures in the screenshots are examples only, never defaults.

## Three systems, independent but connected
1. **JARVIS** (exists): personal desktop assistant.
2. **AI Agent World** (standalone, runs with JARVIS closed): General World = futuristic factory
   with departments (research, planning, development, automation, media production, QA, data,
   agent management, command room, storage, workstations) + **Media Production Factory**.
3. **Stock Market World**: independent Python trading bots, market data, risk, supervisor.
Secure API between them; JARVIS can control the Agent World when it is running.

## Rules that matter most
- Audit first (PROJECT_AUDIT.md: COMPLETE / PARTIAL / MOCKUP / MISSING / BROKEN / BLOCKED /
  NEEDS TESTING, with files, what works, what's missing, next). Then build, don't stop to ask
  about ordinary decisions. Keep the audit updated. FINAL_PROJECT_REPORT.md at the end.
- No fake data, no decorative buttons, no fake activity (idle world looks idle), nothing marked
  complete without verification. Animations reflect real backend events.
- Low cost: free/local first (Ollama), document any paid service before using it.
- Don't break working JARVIS features; checkpoint before big structural changes.

## JARVIS asks
Model providers with fallback, per-task models, streaming, tools, health checks; voice (wake word
"Jarvis", VAD, interruptible TTS, mute, states, per-agent voices); controlled desktop tools with
confirmation; memory with provenance, expiry, user deletion; music help (theory, chords, MIDI,
sound library search by description, Ableton where possible).

## Agent World asks
Agent creation studio (name, avatar, personality, role, department, instructions, model, tools,
skills, memory, permissions, work/spend limits, templates). Runtime: planning, tool use, memory,
decomposition, verification, retries, delegation, messages, reporting. Statuses: idle, thinking,
planning, working, researching, executing, communicating, waiting, needs approval, completed,
failed, paused. Teams (manager → planner → researchers → specialists → reviewer → manager), task
board, dependencies, budgets, max iterations, timeouts. Workspaces per agent (task, history,
messages, tools, files, errors, tokens, time). Skills with versions; agent self-changes reviewed.
Media factory: 20 specialist agents (creative director … analytics) and a 22-step pipeline (brief →
research → script → storyboard → assets → voice → music → edit → captions → preview → QA → review
→ revisions → final → publish only when authorised). FFmpeg etc. where available. Not complete
until the output file exists and passes checks.
UI modes: Immersive world (3D/2.5D), Modular workspace (dockable panels), Command center. Three
destinations: General World, Stock Market World, JARVIS Control. Premium, not generic.

## Stock Market World asks
Modular backend: data, indicators (EMA 9/21/50, VWAP, RSI 14, ATR, volume, trend, volatility; no
look-ahead), strategies (trend, mean reversion, momentum, breakout, ORB, VWAP, EMA cross, scalp,
trend continuation, scanner, volatility, portfolio monitor, paper test), signals, risk manager
approves every order, portfolio, broker adapters (Alpaca official API; options only where the
account supports it), execution, trade records, backtesting (walk-forward, out-of-sample, fees,
slippage), paper trading, analytics, Discord notifications (only after a confirmed fill), bot
supervisor (one bot crashing doesn't crash the rest). Features from the video as configurable
options: EMA50 cross, VWAP cross, trend filter, chop filter, trailing stop, profit lock, loss brake,
profit brake, quick target, Low/Medium/High risk profiles with explicit numbers, Scalp/Trend/Both
styles, daily loss limit, per-bot and global kill switch, stale-data and duplicate-order guards.
Dashboard: Dashboard, Setup Card, Bots, Strategies, Charts, Trades, Performance, Portfolio, Market
Data, Discord, Settings. Every metric computed from real records.

## Safety (the user's own words, plus JARVIS hard rules)
Paper trading is the default; live trading stays disabled until the user explicitly authorises it
through a clear control. Never: auto-enable live, transfer/withdraw, change account permissions,
raise risk without approval, leverage, borrowed money, hide losses, fake results, promise returns.
Secrets only in .env / keychain, never in the frontend or logs.
