# JARVIS_V2.1: Brief

Kind: desktop app · Started: 2026-12-08 · Full idea: `../PROJECT_BRIEF.md`

## One sentence
For me (one user, one Windows PC): a local-first personal AI command center, JARVIS, that I talk to by voice or text. It runs a small, permission-controlled workforce of AI agents with a simulated J-COINS economy, a Bot Lab of isolated Python bots and a paper-only Stock Lab, all shown in a futuristic animated HUD with real data only.

## Must-have features (version 1)
Built as thin working slices in this order. Each slice must really work before the next one starts.
1. **Core + HUD:** PySide6 app shell, animated reactor (QML) with 8 states, Home dashboard with *real* CPU/GPU/RAM/VRAM/temperature, navigation, settings, activity log, notifications, approval queue.
2. **JARVIS chat:** Ollama (qwen2.5:7b) with streaming replies, JARVIS personality, model switching, persistent conversations and memory (SQLite + semantic search).
3. **Voice:** wake word "Jarvis" (configurable), push-to-talk, speech-to-text, natural local TTS, interruptible speech, optional ElevenLabs.
4. **Agents + J-COINS:** persistent task queue, structured agent messages, supervisor with limits, a first set of working agents (JARVIS, ATLAS, CRITIC, ARCHIVE, then the rest), wallets, append-only ledger, rewards, economy dashboard.
5. **Bot Lab:** bot framework where each bot runs in its own process with timeouts and limits, start/stop/restart, logs, scheduling, a first batch of real bots (system, info and productivity).
6. **Stock Lab:** historical data, indicator strategies, backtests with fees, slippage and out-of-sample checks, paper portfolio, strategy comparison. **Paper only.**

## Later (not in version 1)
- Marketplace bidding and negotiation, contracts between agents, the animated virtual office.
- The full set of 10 agents with user-created agents, and all 40 bots.
- Computer control: keyboard and mouse, pywinauto, Playwright browser automation, OCR, window management.
- Cloud model adapters beyond one (Anthropic/OpenAI/Gemini/OpenRouter).
- AI Market Analyst, News Research Bot, Strategy Competition Bot.
- Installer polish (`update.bat`, `diagnostics.bat`), optional packaged .exe.

## Look and feel
Iron Man JARVIS meets a premium sci-fi command center (see `references/16abb785-…webp`): central glowing reactor, glass panels left and right (stats, charts, activity feed), bottom dock. Black and deep navy, electric blue and cyan, subtle red for warnings, custom typography, smooth but lightweight animation. No generic admin-dashboard look, no emoji UI, no fake numbers.

## Platform / where it runs
Windows 11, RTX 3070 (8 GB VRAM), local-first through Ollama. Works offline for core features. One shared inference queue, so only one LLM is loaded at a time.

**Current machine state (checked 2026-12-08):** Python and Ollama are **not installed**. The old venv points to a deleted user profile. Node 26 and Rust are present but not needed. The user installs Python 3.11 and Ollama themself.

## Anything paid, public or risky?
- **Paid (optional only):** ElevenLabs and cloud LLM APIs. Off by default, keys in Windows Credential Manager or `.env`.
- **Large downloads (each one asked about first):** qwen2.5:7b (~4.7 GB), an embedding model (~0.3 GB), Whisper and Piper voice models (~0.1–0.5 GB).
- **Risky:** computer control and running agent-written code. Everything goes through a central permission manager and approval queue, and JARVIS cannot approve its own sensitive actions.
- **Finance:** paper trading only. No broker connections, no order placement, no real-money wallets. J-COINS have no real value.
- **Nothing public:** no web server exposed and no telemetry.
