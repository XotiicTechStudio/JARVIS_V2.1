# JARVIS_V2.1: Plan

Status: **APPROVED** (2026-12-08). Library picks checked in M0 (see `research/RESEARCH.md`). Versions get pinned at install in M1.

## Stack (and why)
| Layer | Choice | Why |
|---|---|---|
| Language | **Python 3.11** (64-bit) | Brief asks for it. Best support across the voice and ML libraries. Same language for UI, agents, bots and finance. |
| Desktop UI | **PySide6 (Qt 6)**: Qt Widgets for the shell and data pages | Native, fast, LGPL. Matches the brief. Replaces the template's Tauri default (see DECISIONS). |
| Animated HUD | **QML / Qt Quick** in `QQuickWidget`s: reactor, gauges, waveform, later the office | GPU-drawn, smooth, and far lighter than an embedded browser. Runs comfortably next to local inference. |
| Charts | **pyqtgraph** 0.14 (PySide6 smoke test in M1; fallback QtGraphs) | Fast live charts with dark styling. Handles price charts and live metrics. |
| Async | **asyncio + qasync** | One event loop shared by Qt and async I/O (Ollama streaming, schedulers) without freezing the UI. |
| Local LLM | **Ollama** HTTP API via `httpx` (or `ollama` client) | qwen2.5:7b by default. Native tool-calling and streaming. |
| Inference control | Own **ModelRouter + single inference queue** | Only one model generates at a time, which stops 8 GB of VRAM thrashing. Each agent's model is set in config. |
| Cloud LLMs (optional) | Thin adapters behind one interface; one provider in v1 | Off by default. Keys live in the OS keychain. |
| Database | **SQLite (WAL)** + **SQLAlchemy 2** + **Alembic** migrations | Brief requires SQLite and migrations. WAL plus one write queue keeps concurrent agents from corrupting data. |
| Semantic memory | **sqlite-vec 0.1.9** (pinned, not the alpha) + SQLite FTS5 + Ollama embeddings (`nomic-embed-text`) | Vectors and keyword search live in the same DB file, with no extra server. |
| Wake word | **openWakeWord** (ONNX on Windows); pretrained **"hey jarvis"** model; plain "Jarvis" needs a custom-trained model (later) | Free and offline. Code is Apache-2.0; the pretrained model is CC BY-NC-SA (fine for personal use). |
| Speech-to-text | **faster-whisper** (small/base, int8; CPU by default, GPU optional) | Accurate and offline. Running it on the CPU keeps VRAM free for qwen. |
| VAD | The VAD built into faster-whisper (`vad_filter`) and openWakeWord. **No standalone silero-vad package** (it pulls in PyTorch, ~2 GB) | Detects when you start and stop talking. |
| Text-to-speech | **Piper** (`piper-tts`, now GPL-3.0; fine for personal use) behind a TTS interface; **pyttsx3** fallback; **Kokoro** as an alternative engine; **ElevenLabs** optional | Piper sounds natural and runs offline. Playback goes through an interruptible audio queue with barge-in. |
| Audio I/O | **sounddevice** | Simple and reliable on Windows. Replaces pyaudio. |
| Scheduling | **APScheduler 3.11.x** (not the 4.0 alpha) with SQLAlchemy job store | Persistent one-time, interval and cron jobs. |
| Bot isolation | `subprocess` per bot, JSON-lines protocol, **Windows Job Objects** for memory/CPU limits (pywin32), timeouts | One crashed bot can never take down JARVIS. |
| System metrics | **psutil** + **nvidia-ml-py** (NVML) | Real CPU, RAM, disk, network, GPU, VRAM and temperature numbers. |
| Agents | **Own lightweight orchestrator** (confirmed in M0) | The economy, permissions, budgets and supervisor have to be built into the core. Borrowed patterns: checkpointed tasks and interrupts (LangGraph), flows (CrewAI), handoffs and guardrails (OpenAI Agents), safe/monitor/ask/block risk levels (Personal Jarvis), per-turn tool selection (jarvis-desktop). |
| Finance | **yfinance**, **pandas**, **numpy**; **own small backtest engine** (fees, slippage, walk-forward, no look-ahead) | backtesting.py is AGPL and vectorbt has a Commons Clause, so neither is used. QuantStats (Apache-2) is optional after v1. |
| Secrets | **keyring** (Windows Credential Manager) + `.env` for non-secret config | Brief: secrets never go in memory or code. |
| Notifications | Qt system tray + in-app center; Windows toasts via **windows-toasts** 1.4 | Priority levels and quiet rules. |
| Quality | **pytest**, **pytest-qt**, **ruff**, **mypy** (core packages) | Test loop after every change. |
| Run/install | `install.bat`, `run.bat` (later `update.bat`, `diagnostics.bat`); optional PyInstaller | Matches the brief. |

## Screens / commands
| Screen | What it does | Inputs | Outputs |
|---|---|---|---|
| Home | Reactor + live status | — | JARVIS state, model, CPU/GPU/RAM/VRAM/temp, active agents and bots, tasks, J-COINS total, recent activity, notifications |
| JARVIS Chat | Text/voice conversation | Text, mic, model picker | Streaming replies, history, tool results, approval prompts |
| Agent HQ | Agents and their work | Create/edit agent, assign task | Agent cards (status, workload, task), message threads, task timelines |
| Agent Economy | J-COINS view | Filters, date range | Total supply, wallets, leaderboards, ledger feed, daily earn/spend charts |
| Bot Lab | Manage bots | Start/stop/restart/edit, config, schedule | Status, runtime, last/next run, logs, errors, performance |
| Stock Lab | Paper research | Watchlist, strategy + params, date range | Price charts, signals, backtest metrics (P&L, drawdown, win rate, trades, fees, slippage), paper portfolio, comparison. Always labelled **SIMULATED** |
| Automations | Schedules | Create/edit one-time, interval, cron, startup jobs | Job list, next run, history |
| System Monitor | Detailed metrics | Process filter | Live charts, process table |
| Memory | Browse and search memory | Search, delete, export/import | Memories by namespace, summaries, duplicates |
| Research Center | Research tasks and reports | Topic | Reports with real citations, history |
| Task Manager | All tasks | Filters, cancel, re-prioritise | Task table and event log |
| Approvals | Sensitive actions waiting for you | Approve/deny | Audit record |
| Settings | Config | Models, voice, wake word, limits, permissions, keys | Saved config |
| Activity Log | Audit trail | Filters | Everything JARVIS, agents and bots did |

File Manager and computer-control pages come after v1 (see Roadmap).

## Data
- **Where:** `data/jarvis.db` (SQLite, WAL) in the project folder. Tables: conversations, messages, agents, agent_memories (+ vectors), tasks, task_events, wallets, transactions (append-only, hash-chained), contracts, bots, bot_executions, bot_logs, schedules, notifications, watchlists, market_data_meta, strategies, backtests, paper_portfolios, approvals, audit.
- **Market data cache:** `data/market/` (parquet files).
- **Logs:** `logs/` (rotating). **Reports:** `reports/`.
- **Secrets:** Windows Credential Manager via keyring, never in the DB or memory. `.env` holds non-secret settings only.
- **Backup:** git repo pushed to a **private GitHub repo** (code and docs; `data/` and `.env` are git-ignored), plus a nightly DB backup job (SQLite online backup) to a folder you choose on another drive. Memory export/import is built in.

## Risks and how we handle them
| Risk | Handling |
|---|---|
| Scope is enormous | Thin vertical slices, each tested and usable before the next. "Later" list is enforced. |
| 8 GB VRAM: qwen 7B (~5 GB) + Whisper + embeddings | One inference queue. Whisper on the CPU by default. Small embedding model. Configurable concurrency caps. |
| UI freezes during inference or bots | qasync, all I/O async, bots in separate processes, heavy work in a worker pool. |
| Agents loop or burn budget | Supervisor with per-task step/token/time limits, wallet budgets, repeat-failure detection, kill switch. |
| Agent or web content tries to override rules (prompt injection) | Tool permissions are enforced in code, not in prompts. Web content is tagged untrusted. Agents cannot grant permissions. Sensitive actions always go to the human approval queue. |
| Bot/agent-written code is dangerous | Runs only after review and your approval. Separate process with a Job Object, timeouts, path allowlist. |
| Misleading backtests | Fees, slippage, train/test split, walk-forward, max drawdown, overfit warnings, "SIMULATED" labels everywhere, data-gap flags. |
| yfinance breaks or rate-limits | Cache to parquet, clear "data missing/delayed" states, data source behind an adapter. |
| Wake-word false triggers | Adjustable threshold, push-to-talk always available, mute hotkey. |
| Python/Ollama missing now | You install them first (exact steps in Roadmap M1). `install.bat` checks for them. |
| Old project lost | `JARVIS_PRO_REAL` is only read. Useful tools are copied, rewritten and credited, never moved or changed. |
