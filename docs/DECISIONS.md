# JARVIS_V2.1: Decisions

| Date | Decision | Why | Alternatives |
|---|---|---|---|
| 2026-12-08 | Project created with XVault Code Builder (desktop app) | | |
| 2026-12-08 | Stack: Python 3.11 + PySide6 (Widgets shell) + QML for the animated HUD (user chose PySide6 + QML hybrid) | Matches the brief. One language for UI, agents, bots and finance. QML is GPU-drawn and light next to local inference. | Tauri + React with a Python sidecar (template default; two runtimes); embedded web view (heavier) |
| 2026-12-08 | v1 includes Core/HUD, chat, voice, agents + J-COINS, Bot Lab, Stock Lab, built as sequential thin slices | User picked all four areas | Smaller v1 |
| 2026-12-08 | Focused research (M0) before scaffold | User choice: verify key libraries and repos without a days-long survey | Full research pass; skip |
| 2026-12-08 | User installs Python 3.11 + Ollama themself; Claude gives exact steps | Neither is installed now (old venv points to a deleted profile) | winget by Claude |
| 2026-12-08 | (proposed) Own lightweight agent orchestrator, not CrewAI/LangGraph | Economy, permissions and supervisor must sit in the core; fewer deps | CrewAI, LangGraph; to confirm in M0 |
| 2026-12-08 | User approved the plan ("keep going") | — | — |
| 2026-12-08 | Own orchestrator confirmed (M0); borrow patterns only | AutoGen archived; smolagents not sandboxed; CrewAI telemetry on by default; none has an economy or our approval rules | CrewAI, LangGraph, Agent Framework |
| 2026-12-08 | Wake word "hey jarvis" (pretrained openWakeWord, ONNX); custom "Jarvis" model later | Plain "Jarvis" needs training; the pretrained model is CC BY-NC-SA (personal use OK) | Porcupine (key + licence limits) |
| 2026-12-08 | No standalone silero-vad; use the VAD built into faster-whisper and openWakeWord | silero-vad pulls in PyTorch (~2 GB) | silero-vad |
| 2026-12-08 | Piper TTS kept despite its GPL-3.0 move, behind a TTS interface; Kokoro as an alternative | Personal use only, not distributed | Kokoro (stale repo, needs espeak-ng) |
| 2026-12-08 | Own backtest engine; no backtesting.py/vectorbt | AGPL-3 / Commons Clause | backtesting.py, vectorbt |
| 2026-12-08 | Pins: APScheduler 3.11.x, sqlite-vec 0.1.9 | 4.0 and 0.1.10 are alphas | — |
| 2026-12-08 | Old project: port/rewrite list in research/RESEARCH.md §1; drop LAN scanners, Discord streaming, eval/shell=True code | Security and scope | Copy it as-is |
| 2026-12-08 | Add a holographic male JARVIS avatar (presence view) next to the reactor | User request with the MIRA reel (reznikov_engineer) as reference; made original (own vector strands, no copied art) | Pre-rendered video loop; Qt Quick 3D model (needs a licensed asset); a Blender render later if the QML look isn't enough |
| 2026-12-08 | Metrics: psutil + nvidia-ml-py (both BSD); CPU temperature "unavailable" on Windows | psutil has no Windows CPU sensor; WMI thermal zones need admin and are often wrong; LibreHardwareMonitor needs admin + a kernel driver | WMI, LibreHardwareMonitor (maybe later as an opt-in) |
| 2026-12-08 | Windows pop-ups via Qt's tray `showMessage`, not windows-toasts | Already in PySide6, no extra dependency; shows as a native Windows notification | windows-toasts (richer buttons; maybe later for "Approve" in the toast, but approvals stay in-app for safety) |
| 2026-12-08 | httpx for Ollama (not the `ollama` package); one inference at a time by default | Full control over streaming, timeouts and errors, and easy to fake in tests; an 8 GB GPU runs one 7B generation well | `ollama` Python client |
| 2026-12-08 | Qt Fusion base style under the stylesheet | Windows 11 style draws its own selection marks and fights the HUD look | Default windows11 style |
| 2026-12-08 | Fonts: Windows' built-in Bahnschrift (headings) + Segoe UI (body) | No download needed; DIN-style techy look | Bundled OFL fonts (Orbitron/Rajdhani) later if wanted |
| 2026-12-08 | UI rebuilt in WPF (.NET 8), like CrimsonCheck; the Python core becomes a headless engine (`python -m jarvis.engine`) the WPF app starts as a child and talks to over stdin/stdout JSON lines | User: "the ui is ugly use a dif ui builder almost like crimson check" + "revamp the whole ui"; must copy the reference image's look. A pipe opens no port, so nothing else on the PC/network can reach the engine; the pipe's owner is the user's own window | Web UI in QWebEngine (fastest); Tauri + React (adds Rust); keep restyling PySide6 |
| 2026-12-08 | Voice (M5) is fully local: Piper TTS (en_GB "Alan"), openWakeWord "hey_jarvis", faster-whisper base.en on the CPU (GPU stays free for Ollama), sounddevice. Files download only on the user's OK into data/voice (git-ignored). | Private, free, no cloud speech (the old projects sent audio to Google). Note: "Alan" is all-rights-reserved / non-commercial, so it is downloaded by the user, never bundled; User decided (2026-12-08): personal, free use only, so Alan stays. |
| 2026-12-12 | Port Roamies' draw tool and glass cards to Python (`src/jarvis/visuals/`), AGPL-3.0 | User asked for Roamies' visual answers (timelines, charts, flows) and chose to port its code after being told what AGPL means | Own cards inspired by it (no code copied); skip visuals |
| 2026-12-12 | Because of the AGPL port: any JARVIS build shared with others (the public exe) must offer its complete source under the AGPL-3.0 | Licence condition; see THIRD_PARTY_NOTICES.md | Keep builds private; remove src/jarvis/visuals before a public release |

## 2026-12-14: Worlds removed for a rebuild
The user chose to remove the Stock World and Agent World completely, front end and backend
(paper bots, agent team, lab, research, Worlds server, their app pages and JARVIS's agent tools).
The user is redesigning them with ChatGPT (prompt: docs/WORLDS_REBUILD_PROMPT.md); Claude will
build the new server to match. Everything is kept in git: tag `before-worlds-removal`
(`git checkout before-worlds-removal -- src/worlds` brings the code back). The XTECH robot model
moved to assets/models/xtech-rigged.glb. Scheduled "job" reminders went with the agent tools.

## 2026-12-15: XPRINT inside the JARVIS repo
XPRINT is its own PySide6 + QML app in `src/xprint` (own window/exe later), importing `jarvis.making`
for slicing, checks and the printer link, so nothing is duplicated. Chosen over growing the WPF app
(no 3D plate toolkit there) and a separate repo (would copy jarvis.making). User OK'd 2026-12-15.

## 2026-12-15: name stays XPRINT
The user's Xotiic3D kit is a visual reference only (X emblem icon, blade-X direction). The app keeps
the name XPRINT; the kit's website/store/payments/XSlice parts are not being built.
