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
| Standalone service (runs with JARVIS closed) | MISSING | New process `python -m worlds`, own SQLite, aiohttp API with a token |
| Agent creation studio + templates | MISSING | Agents stored as rows; config validated; no code edits needed |
| Agent runtime (plan, tools, memory, verify, retry, delegate, budgets, timeouts) | MISSING | Reuse JARVIS's model router idea and permissions; local Ollama first |
| Teams, task board, dependencies, messages | MISSING | |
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
| Paper broker (simulated fills, fees, slippage) | COMPLETE (backtest use) | `broker.py`. Live-market paper runner still MISSING |
| Alpaca adapter (paper endpoint) | BLOCKED | Needs the user's Alpaca **paper** keys in `.env`. Live endpoint will not be wired to any control |
| Market data | BLOCKED (live) / MISSING (CSV import) | CSV import works offline; Alpaca data needs keys |
| Backtester (walk-forward, out-of-sample, fees, slippage) | COMPLETE (engine) | `backtest.py`, `metrics.py`: next-bar-open fills, stop-first rule, trailing stop, profit lock, quick target, end-of-day exit, reasons for every event; walk-forward reports only unseen days. CSV import in `models.load_csv` |
| Bot supervisor (isolated bots, combined exposure) | MISSING | |
| Trade records + performance metrics | MISSING | Only from real records |
| Discord notifications (after a confirmed fill) | MISSING | Webhook URL in `.env` |
| Dashboard (bot cards, Setup Card, charts, trades, performance) and trading city view | MISSING | |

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
- 2026-12-11: trading core built (`src/worlds/trading`), tests/test_trading.py 32 passed, ruff + mypy clean.
  No network, no keys, no new packages (US DST rule written by hand instead of installing tzdata).
