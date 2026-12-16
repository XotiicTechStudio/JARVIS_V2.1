# JARVIS_V2.1: Roadmap

Status: **APPROVED** (2026-12-08).
Small steps, each one testable. Tick them off only when done **and tested**. You OK each milestone (M) before the next starts.

## M0. Focused research (docs only, nothing installed)
- [x] 0.1 Read the old `D:\CODE\JARVIS_PRO_REAL` tools. List what to port, rewrite or drop.
- [x] 0.2 Try the 6 Instagram reels. Report honestly what was and wasn't accessible.
- [x] 0.3 Check the GitHub starting points (awesome-jarvis, PersonalJarvis, jarvis-desktop, crewAI, LangGraph + a few agent frameworks): features, maintenance, licence, security.
- [x] 0.4 Confirm the library picks in PLAN.md (openWakeWord, faster-whisper, Piper, sqlite-vec, backtest engine, toast lib).
- [x] 0.5 Write `research/RESEARCH.md`, `PROJECT_COMPARISON.md`, `FEATURE_ROADMAP.md` and update PLAN/DECISIONS.

## M1. Install + scaffold (needs your installs)
- [x] 1.1 **You:** install Python 3.11 (python.org, "Add to PATH") and Ollama. Then run `ollama pull qwen2.5:7b`.
- [x] 1.2 `git init`, `.gitignore`, `.env.example`, `pyproject.toml`, venv, minimal deps, README, `install.bat` and `run.bat`.
- [~] 1.3 Empty PySide6 window opens. pytest, ruff and mypy run green. ✅ Private GitHub repo for backup (with your OK): **waiting for the user**.
- [x] 1.4 Update `CLAUDE.md` "This kind of project" for Python/PySide6 (pytest, ruff, run.bat).

## M2. Foundation
- [x] 2.1 Config, logging, event bus (tests).
- [x] 2.2 SQLite + SQLAlchemy + Alembic, first migration, write queue (tests incl. concurrent writers).
- [x] 2.3 Permission manager, audit log, approval queue (tests: an agent can't self-grant, JARVIS can't self-approve).

## M3. HUD + Home (real data)
- [x] 3.1 Theme (palette, fonts, glass panels) + main window + navigation.
- [x] 3.2 QML reactor with 8 states, driven by events, low idle CPU.
- [x] 3.2b **Holographic JARVIS avatar** (user request 2026-12-08, inspired by the MIRA reel but male and original): glowing light-strand bust in QML (flowing light, breathing, particles), same 8 states as the reactor; switchable with the reactor on Home. Voice-reactive in M5 (audio level drives glow/"speech"), call-style transcript strip + controls in M5.
- [x] 3.3 Metrics service (psutil + NVML) → Home tiles and charts. System Monitor page.
- [x] 3.4 Notifications center + tray, Activity Log page, Approvals page.

## M4. JARVIS chat + memory
- [x] 4.1 Model router + Ollama adapter + inference queue + model list/switch/test.
- [x] 4.2 Chat page with streaming, JARVIS persona prompt, persistent conversations.
- [x] 4.3 Memory: long-term notes (fact/preference/person/note), FTS5 keyword search, pinning, "remember that …" in chat, Memory page. Later: meaning search (sqlite-vec + embedding model, needs disk space), export/import, agent namespaces (M6).
- [ ] 4.4 Tool registry + first safe tools, incl. `ui.presence_mode` (SAFE) so "Jarvis, switch to human form" / "back to reactor" plays the transformation (system info, time, file search read-only, app launch with approval). Port the best of the old tools.

## M4D. Product design + desktop companion (user spec, 2026-12-08)
Spec: "no AI-generated look": solid dark surfaces, real typography and spacing, professional icons,
restrained blue/cyan, subtle shadows, intentional animation only. Reference image from the user
(main window with icon nav, assistant mini-window, setup guide, overview widget). Only real data is
shown (no made-up J-COINS, agent states or metrics). No movie art or movie audio: own reactor art,
original synthesized sounds.
- [ ] D1 Design system v2: tokens (surfaces, type scale, 4/8 px spacing, radii, shadows), custom
  line-icon set drawn in code, restyle every page and the nav; reduced-motion setting.
- [ ] D2 Startup sequence: frameless boot screen, reactor power-on, a checklist driven by the REAL
  start-up steps (database, audit check, Ollama + model, memory, agents, health checks), original
  sounds (power-on, ready) with per-sound switches, volume, mute; spoken welcome once voice (M5) lands.
- [ ] D3 First-run setup guide + Getting Started: Python/Ollama check, model pick (Setup & Scan),
  voice + wake word + mic/speaker test (after M5), agent permissions, appearance, startup behaviour,
  data/memory folders, diagnostics. Checklist reopenable from Help. No hand-editing files.
- [ ] D4 Desktop companion: floating reactor + assistant mini-window, quick-access command bar with a
  global hotkey, always-on-top option, minimise to tray, desktop widgets (system overview,
  notifications) that expand/collapse, saved layouts per monitor, multi-monitor.
- [ ] D5 PC tools through the permission system (after 4.4): inspect/switch windows, launch apps,
  files, browser, screenshots, system functions, approved automations. Risky actions still ask.

## M5. Voice
- [x] 5.1 Audio manager + Piper TTS (pyttsx3 fallback), interruptible.
- [x] 5.2 faster-whisper STT + push-to-talk.
- [x] 5.3 openWakeWord "Jarvis" + VAD + conversation mode. Reactor reacts to the mic level.
- [x] 5.4 Voice settings (voice, speed, wake word, threshold). Optional ElevenLabs (not done: all voices are local Piper).

## M6. Agents + J-COINS  [ON HOLD, user 2026-12-15]
- [ ] 6.1 Task manager, structured messages, base agent, registry, supervisor limits.
- [ ] 6.2 Wallets + hash-chained append-only ledger + rewards/spend rules (tests: no negative balances, chain verifies).
- [ ] 6.3 Agents JARVIS, ATLAS (web/GitHub research with real citations), CRITIC, ARCHIVE. Research Center flow end-to-end.
- [ ] 6.4 Agent HQ + Task Manager + Economy dashboard (live ledger feed, charts).
- [ ] 6.5 Remaining agents (NOVA, ORACLE, SENTINEL, FORGE, SCOUT, OVERSEER) + create-agent form.

## M7. Bot Lab  [ON HOLD, user 2026-12-15]
- [ ] 7.1 Bot protocol, runner, process manager (Job Objects, timeouts), registry.
- [ ] 7.2 Bot Lab page (start/stop/restart/edit, logs, errors, performance) + scheduler + Automations page.
- [ ] 7.3 First bots: system/CPU-GPU/disk/process/network monitors, uptime, backup, folder watcher, file organizer (dry-run + approval), RSS, GitHub watcher, website change, weather, task reminder, daily report.

## M8. Stock Lab (paper only)  [ON HOLD, user 2026-12-15]
- [ ] 8.1 Data adapter (yfinance → parquet cache, gap flags) + watchlists.
- [ ] 8.2 Backtest engine (fees, slippage, no look-ahead, train/test + walk-forward, overfit warnings) with tests on known data.
- [ ] 8.3 Strategies: MA crossover, RSI, MACD, Bollinger, mean reversion, breakout, momentum, volatility.
- [ ] 8.4 Paper portfolio + Stock Lab page (charts, metrics, comparison), all labelled SIMULATED.

## Release 1.0
- [ ] Full test pass, `install.bat` checked on a clean venv, README, backup verified.

## Done outside the plan (2026-12-09/10)
- [x] Discord bot (calls, text, AI friend, mutes, spam/flood guard, self-echo filter).
- [x] Native Mac app (Qt) with the Windows pages, Setup Guide, menu-bar icon, GPU picture hologram.
- [x] Linked PCs (Windows + Mac over Tailscale): pairing code, signed requests, own permissions,
      ask the other PC, hand over a chat, copy his face.

## After 1.0 (from BRIEF "Later")
Marketplace and contracts, virtual office (QML), computer control (pywinauto/Playwright/OCR), more cloud adapters, AI market bots, remaining bots, `update.bat`/`diagnostics.bat`, packaged .exe.
