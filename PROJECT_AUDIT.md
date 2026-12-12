# PROJECT_AUDIT.md

Audit for the master brief (`docs/requests/AGENT_WORLD_BRIEF.md`). Started 2026-12-11; keep it updated.

Statuses: **COMPLETE** (works, tested) · **PARTIAL** · **MOCKUP** (looks real, nothing behind it) ·
**MISSING** · **BROKEN** · **BLOCKED** (needs the user, a key or a service) · **NEEDS TESTING**.

"Tested" here means: covered by the automated suite (`pytest`, 43 test files) and/or checked by
hand in an earlier session as logged in `docs/PROGRESS.md`. Items I could not re-check in this
session say so.

## Projects found

| Folder | What it is | Use |
|---|---|---|
| `D:\CODE\JARVIS_V2.1` | The real JARVIS: Python 3.11 engine (~25k lines), WPF Windows app, PySide6 Mac/Linux app, aiohttp web command center, SQLite + Alembic, 43 test files | Base for everything |
| `D:\CODE\JARVIS_PRO_REAL`, `D:\CODE\jarvis`, `D:\CODE\JARVIS AI` | Older single-file assistants (`jarvis.py`, `jarvis_real.py`) | Read-only by the user's rule. No agent, trading or backtest code to reuse |

## 1. JARVIS (existing)

| Feature | Status | Files | What works | What's missing / next |
|---|---|---|---|---|
| Engine + RPC (JSON lines), event bus | COMPLETE | `engine.py`, `core/event_bus.py` | All three UIs talk to one engine process | — |
| Database + migrations | COMPLETE | `db/`, Alembic | SQLite, single writer, migrations, backups before updates | — |
| Permissions, approvals, audit chain | COMPLETE | `core/permissions.py`, `core/approvals.py`, `security/` | Enforced in code; JARVIS can't approve himself; hash-chained audit log | Reuse for Agent World agents |
| Local brains (Ollama) + router/queue | COMPLETE | `models/ollama.py`, `models/router.py`, `models/catalog.py` | Main / fun / coder / vision roles, streaming, health check | Ollama must be running (it was **offline** at audit time) |
| Cloud brains (Claude, ChatGPT, DeepSeek, OpenAI-compatible) | COMPLETE | `models/cloud.py` | User's own key in `.env`; Remove button | Automatic fallback local→cloud: **PARTIAL** (per-role choice, no auto failover) |
| Chat + saved conversations + tools | COMPLETE | `core/chat.py`, `tools/` | Streaming, tool calls, recall/remember tools | — |
| Memory (facts, pinned, map, search) | PARTIAL | `core/memory.py` | Add, search, pin, delete from the UI, memory map | Provenance and expiry: MISSING. "forget" tool with approval: MISSING (TODO 1) |
| Get-to-know-you interview | COMPLETE | `core/getknow.py` | Fresh installs only | — |
| Voice: wake word "Jarvis", Whisper STT, Piper TTS, interrupt, mute, states | COMPLETE (NEEDS TESTING on new mics) | `voice/listener.py`, `voice/tts.py`, `voice/service.py` | openWakeWord, VAD, interrupt, states shown on the dock | Mishearing / cutting in still reported by the user (TODO 3). Per-agent voices: MISSING |
| Desktop control (apps, files, screenshots, processes, keys/mouse) | COMPLETE | `tools/pc.py`, `tools/control.py`, `tools/desk_unix.py` | Risky actions go through approvals | — |
| Screen vision | COMPLETE | vision role | Needs a vision model installed (`gemma4:e4b` not installed at audit) | — |
| System monitor | COMPLETE | `system/metrics.py` | Real CPU/GPU/RAM/disk | — |
| Discord bot (voice + text) | COMPLETE | `discord_bot/` | Runs inside JARVIS, guests get safe tools only | — |
| Linked PCs (Tailscale) | COMPLETE | `link.py` | Pairing code, chat handoff, face copy | Windows UI to copy the face: added 2026-12-11 (ae24a52), NEEDS TESTING on the laptop |
| Picture hologram face | COMPLETE | `avatar.py`, `Controls/PhotoFace`, `qtapp/photo.py` | Talks, blinks, looks around | Never in the installer (personal art): a new PC shows the wire face until the face is copied. Now possible from Windows Settings > Linked PCs |
| Live view (web) + Live pop-up | COMPLETE | `web/`, `tools/pageshot.py`, `Views/LivePopup.cs`, `qtapp/livepop.py` | Real tool steps and real page screenshots | — |
| Project planner | PARTIAL | `core/projects.py`, web Projects page | `plan_project` tool, checklist | Not in the Windows/Mac apps; not run end to end with a real brain |
| Updates + installer | COMPLETE | `system/updates.py`, `packaging/build.ps1` | SHA-256 checked, backup first | v0.3.5 not pushed by the user yet |
| Agent HQ, Tasks, Research, Automations, File Manager pages (Windows) | MOCKUP (honest empty states) | `Views/FuturePages.cs` | They say "Arrives in M6/M7"; no fake data | Replaced by the Agent World (below) |
| Economy, Bot Lab, Stock Lab pages | MOCKUP, hidden | `Views/FuturePages.cs`, `docs/ideas/READD_ECONOMY_BOTS_STOCKS.md` | Hidden on the user's request 2026-12-09 | Superseded by the Stock Market World |
| Music production (theory, MIDI, sound search, Ableton) | MISSING | — | — | Later phase |
| 3D part design | MISSING | — | — | TODO 5 |
| Storage location setting | MISSING | — | — | TODO 2 |

## 2. AI Agent World

| Feature | Status | Notes / next |
|---|---|---|
| Standalone service (runs with JARVIS closed) | PARTIAL | Agents live inside `python -m worlds` (same token-protected server as Stock Market World): `/api/agents`, `/api/agents/templates`, `/api/agents/models`, `/api/agents/stream` (SSE), `/api/agents/{id}/files`, `/api/runs`, `/api/runs/{id}`, `/api/runs/{id}/events`, `/api/runs/{id}/cancel`. Saved in worlds.db (`worlds/agents/store.py`). Tested, and tried live on qwen2.5:7b. No screen yet |
| Agent creation studio + templates | PARTIAL | `worlds/agents/models.py`: strict config validation + 6 role templates (tested). No storage, API or screen yet |
| Agent runtime (plan, tools, memory, verify, retry, delegate, budgets, timeouts) | PARTIAL | `worlds/agents/runtime.py`, `tools.py`, `llm.py`: think/tool/answer loop, step/time/token limits, real result checks (file must exist), retries, sandboxed workspace tools (notes, files, calc, web search/read), local Ollama. Tested with a scripted model and tried live on qwen2.5:7b (a real file-writing run passed review). Copying the example answer is rejected. Long-term memory and approvals for risky tools still to do |
| Teams, task board, dependencies, messages | PARTIAL | `worlds/agents/team.py`: manager plans, tasks run in dependency order (parallel when independent), failures cancel dependents, reviewer PASS/FAIL, honest manager report. Saved per run with events; a run cut off by a restart is marked interrupted. A reviewer is required and checks the real files written. No agent-to-agent messages yet |
| Workspaces (history, tools, tokens, time, files) | MISSING | |
| Skills with versions, reviewed self-changes | MISSING | |
| General World factory view (2.5D) driven by real events | MISSING | Hand-drawn canvas renderer; idle when nothing runs |
| Media Production Factory (20 agents, 22-step pipeline) | MISSING | FFmpeg **not installed** (BLOCKED for rendering until the user OKs installing it) |
| JARVIS Control (JARVIS ↔ World API) | MISSING | |

## 3. Stock Market World

| Feature | Status | Notes / next |
|---|---|---|
| Indicators (EMA, VWAP, RSI, ATR, volume, trend, chop) | COMPLETE | `src/worlds/trading/indicators.py`. Known values + no-look-ahead tests (recompute on truncated data) |
| Strategies (EMA50 cross, VWAP cross, EMA9/21, trend continuation, mean reversion, momentum, breakout, ORB) | PARTIAL | `strategies.py`: 8 distinct rule sets + trend/chop/session filters + Scalp/Trend/Both. Scanner, volatility and portfolio-monitor bots still MISSING |
| Risk manager (profiles with explicit numbers, brakes, kill switches, stale data, duplicates) | COMPLETE (engine) | `risk.py`: low/medium/high numbers, loss & profit brakes, loss-streak cooldown, global + per-bot kill, halt, stale data, duplicate ids, exposure, no borrowing, shorts off by default. Every rule tested. Not yet wired to a UI |
| Paper broker + paper runner | COMPLETE (replay) | `broker.py`, `trading/engine.py` (one bar engine for backtests and bots, shared paper `Book`). Runs on recorded data; live-market paper needs a live feed (BLOCKED, below) |
| Alpaca adapter (paper endpoint) | BLOCKED | Needs the user's Alpaca **paper** keys in `.env`. Live endpoint will not be wired to any control |
| Market data | COMPLETE (CSV replay) / BLOCKED (live) | `feed.py`: CSV replay labelled "paper-replay · not live" everywhere, 5-min resampling. Live Alpaca data needs paper keys. The user must supply real recorded bars (CSV) to use it today |
| Backtester (walk-forward, out-of-sample, fees, slippage) | COMPLETE (engine) | `backtest.py`, `metrics.py`: next-bar-open fills, stop-first rule, trailing stop, profit lock, quick target, end-of-day exit, reasons for every event; walk-forward reports only unseen days. CSV import in `models.load_csv` |
| Bot supervisor (isolated bots, combined exposure) | COMPLETE | `supervisor.py`: task per bot (a crash marks only that bot "error"), shared account limits, start/stop (flatten at next open)/pause/resume, per-bot + global kill (flatten at next open, survives restart), stale-feed halt until Resume. Tested |
| Trade records + performance metrics | COMPLETE | `store.py` (own SQLite, D:\JARVIS Files\Worlds), `/api/trades` (+CSV), `/api/performance` (per bot / period, equity curve, daily P/L). Paper cash rebuilt from recorded trades on restart |
| Discord notifications (after a confirmed fill) | MISSING | Webhook URL in `.env` |
| API server + dashboard + trading city | COMPLETE (first version) | `server.py` (`python -m worlds`, token auth, host check), `web/`: City, Dashboard, Setup Card, Strategies, Charts, Trades, Performance, Backtest, Market Data. Checked in the browser on a synthetic replay (2026-12-11). Win/loss calendar, strategy comparison and drawdown chart still MISSING |

## Architecture decision (2026-12-11)

- **New package `src/worlds`** in this repo, separate from `src/jarvis`, run as its own process
  (`python -m worlds`). It does not import JARVIS, so it runs when JARVIS is closed. Reuses the
  same stack (Python 3.11, SQLite, aiohttp, httpx) so nothing new has to be installed.
  - `worlds/trading/` — indicators, strategies, risk, brokers, backtest, supervisor, store.
  - `worlds/agents/` — agent runtime, teams, tasks, skills, media pipeline.
  - `worlds/server.py` + `worlds/web/` — API (token auth, token in `.env`) and the world UI.
- JARVIS gets a small client (`jarvis/tools/worlds.py`) later; every command maps to an API call.
- **Trading safety is in code:** the order path has one gate (`RiskManager.approve`), the paper
  broker is the only broker the bot runner can construct unless `TRADING_MODE=live` AND a live
  authorisation file signed by the user exists. Live is not built in this pass at all; the
  existing JARVIS rule ("paper trading only, no broker orders") still stands until the user says
  otherwise. Alpaca's **paper** endpoint is allowed.
- Why not microservices / React / three.js: one user, one PC, low cost, and the user's rule
  against pulling in outside code. The world view is hand-written canvas.

## Order of work

1. Trading core (pure, testable, no keys needed) → 2. Paper runner + supervisor + store →
3. API + trading dashboard/city → 4. Agent runtime + General World → 5. Media factory →
6. JARVIS integration → 7. Alpaca/Discord adapters (ready for keys) → 8. polish + FINAL_PROJECT_REPORT.md.

## Log

- 2026-12-11: audit written. Baseline test run started.
- 2026-12-11 (later): bots, replay feed, supervisor, API server and dashboard (commits ebcfdc0, 42f26ab, 36671b3). 59 worlds/trading tests pass; ruff + mypy clean. Still to do: Alpaca paper + Discord (need keys), scanner/volatility/portfolio bots, options (paper, needs a broker that supports them), JARVIS client, Agent World.
- 2026-12-11: trading core built (`src/worlds/trading`), tests/test_trading.py 32 passed, ruff + mypy clean.
  No network, no keys, no new packages (US DST rule written by hand instead of installing tzdata).
