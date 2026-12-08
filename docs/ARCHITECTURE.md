# JARVIS_V2.1: Architecture

Status: **APPROVED** (2026-12-08). Adapted from the brief's section 16 layout. It uses `src/` layout and drops the files the plan doesn't need yet.

## Folders and modules
```
JARVIS_V2.1/
├── src/jarvis/
│   ├── app.py                 # entry: starts qasync loop, services, window
│   ├── services.py            # builds/owns core services (no globals)
│   ├── logging_setup.py       # JSON log files + console, secret redaction
│   ├── config/                # settings (pydantic-settings), model_config, permission policy files
│   ├── core/
│   │   ├── actors.py          # user / agent / system identities
│   │   ├── event_bus.py       # in-process async pub/sub (typed events); events.py
│   │   ├── approvals.py       # approval queue (only the user decides)
│   │   ├── task_manager.py    # persistent task queue, states, deadlines, priorities
│   │   ├── supervisor.py      # limits: steps, tokens, time, failures, loops
│   │   ├── scheduler.py       # APScheduler wrapper
│   │   ├── permissions.py     # central permission manager + approval queue
│   │   ├── model_router.py    # provider adapters + single inference queue
│   │   └── process_manager.py # bot/worker subprocesses, Job Objects, timeouts
│   ├── agents/                # base_agent, registry, messages (schemas), roles/, prompts/
│   ├── economy/               # wallets, ledger (append-only, hash-chained), rewards, (later) marketplace/contracts
│   ├── memory/                # memory_manager, vector_store (sqlite-vec), namespaces, export/import
│   ├── voice/                 # wake_word, stt, tts, audio_manager (interruptible output queue)
│   ├── tools/                 # tool registry; system/, files/, research/, (later) computer/, browser/
│   ├── bots/                  # base_bot, registry, runner protocol; builtin/ bot scripts
│   ├── stock_lab/             # data/, strategies/, backtest/, paper/, analytics/
│   ├── db/                    # engine, models, write queue, migrations/ (Alembic)
│   ├── (core/notifications.py: stored alerts + NotificationPosted; ui/tray.py: tray + toasts)
│   ├── system/                # metrics.py (psutil + NVML sampler), monitor.py (history, events, pressure warnings)
│   ├── security/              # audit, secrets (keyring), path policy, command allowlist
│   └── ui/
│       ├── main_window.py, theme.py (palette, fonts, QSS)
│       ├── pages/             # one module per screen
│       ├── widgets/           # glass panel, stat tile, approval card…
│       └── qml/               # Reactor.qml, Gauge.qml, Waveform.qml, (later) Office.qml
├── bots/user/                 # user-created bot definitions (outside the package)
├── tests/                     # pytest + pytest-qt, mirrors src/
├── research/                  # RESEARCH.md, PROJECT_COMPARISON.md, FEATURE_ROADMAP.md
├── data/  logs/  reports/     # git-ignored runtime folders
├── pyproject.toml  .env.example  .gitignore  README.md
└── install.bat  run.bat
```

## How the parts talk to each other
- **UI ↔ core:** the UI only talks to services through the **event bus** and service methods. Services emit events (`TaskUpdated`, `MetricSample`, `LedgerEntry`, `ReactorState`…) and the UI listens. The reactor's state comes from real events (listening, thinking, speaking, delegating, error), never from timers that fake activity.
- **Chat/voice → JARVIS:** voice turns audio into text and puts it on the same path as typed chat. JARVIS (orchestrator agent) answers directly or creates **tasks**.
- **Tasks and agents:** every task is a DB row (id, agent, description, priority, deadline, budget, status, results, logs, timestamps). Agents exchange **structured messages** (`delegate`, `accept`, `reject`, `progress`, `result`, `review_request`, `escalate`). Agents are **event-driven**: they wake when a task or message arrives, with a worker limit. They never run idle loops.
- **LLM calls:** every agent call goes through `model_router`. It holds a single inference queue (configurable to 2 for cloud providers), applies per-task token budgets and reports usage to the supervisor and economy.
- **Tools and permissions:** agents call tools through the tool registry. Before running, each call is checked by `permissions` against that agent's grants and the action's risk level. Risky calls go to the **approval queue**, and only you can approve them (JARVIS can't approve its own). Every call is written to the **audit** log.
- **Economy:** rewards and spending are posted to the ledger as append-only, hash-chained rows inside the same DB transaction as the event that caused them. Wallet balances are derived from or checked against the ledger.
- **Bots:** `process_manager` starts each bot as its own Python process (Job Object limits, timeout). The bot sends JSON-lines on stdout (`log`, `metric`, `result`, `error`). A crash marks only that bot as failed.
- **Stock Lab:** data adapter (yfinance → parquet cache) → strategies (pure functions on past data only) → backtest engine → metrics → DB. Heavy runs go to a worker process. Paper portfolio is simulated only. No broker code exists anywhere.

## Config and secrets
Every setting is listed in `.env.example` (no real values): paths, Ollama URL, default model, concurrency caps, voice options, wake-word threshold, backup folder. API keys (ElevenLabs, cloud LLMs) live **only** in Windows Credential Manager through `keyring`, entered from Settings. They are never logged and never stored in memory.

## Error handling and logging
- Structured logging (stdlib `logging`, JSON file handler + rotating) to `logs/`. Separate files for app, agents and bots.
- Every service boundary catches its own errors, emits an `Error` event (reactor shows the error state, a notification is raised) and keeps the app running.
- Bots and stock workers are separate processes, so their crashes are contained.
- The supervisor cancels stuck or looping tasks and records why.
- The audit table records every tool call, approval, permission change and ledger entry.
