# JARVIS V3 master plan: XotiicTech Autonomous AI Headquarters

Phase 0 (audit) output, written 2026-12-12. Source of the request: `docs/v3-pack/` (MASTER_PLAN.md,
AUDIT.md, START_HERE.md, reference/original_content_factory.txt, diagrams/, visuals/HQ_concept.png)
plus the user's message of 2026-12-12 (lag, beds, warehouse robots, real agents, researcher bots,
JARVIS in charge, paper trades, the ULTRON-style feature list).

The concept poster is inspiration only. Its counts ("30/30 agents online", "12 active tasks",
"65%") are illustrations; the real HQ shows only real numbers. Where the poster and the written
spec disagree (for example agents per department), the written spec wins.

## 0. Baseline

| Item | Value |
|---|---|
| Repo | `D:\CODE\JARVIS_V2.1`, branch `main` |
| Baseline commit | `a85afd6` (0.3.9 release notes), then `cdcd962` (this session: CI ruff fix) |
| Pushed? | No: `main` is 3 commits ahead of `origin/main`. The user pushes in GitHub Desktop |
| Version | 0.3.9 |
| Tests | 488 passed, 0 failed (section 9) |
| Lint | `ruff check .` clean after cdcd962 (CI failed on `packaging/blender/rig_xtech.py` long pose lines and an unused loop variable; the test-file line was already fixed in unpushed eda42e6) |
| Running now | Installed JARVIS engine serves the Worlds on 127.0.0.1:8765 (`C:\Program Files\JARVIS\engine\jarvis-engine.exe --worlds`); Ollama on 11434 |
| Local models | qwen2.5:7b, qwen2.5-coder:7b, gemma4:e4b (vision), huihui_ai/qwen3-abliterated:8b |
| GPU | RTX 3070 (8 GB) |

## 1. What exists and must be kept

Checked in code this session unless marked "reported" (from PROJECT_AUDIT.md / docs/PROGRESS.md).

| System | Where | State |
|---|---|---|
| JARVIS engine, JSON-lines RPC, event bus | `src/jarvis/engine.py`, `core/event_bus.py` | Working (reported, tests) |
| SQLite + Alembic, single writer | `src/jarvis/db/` | Working (tests) |
| Permissions, approvals, hash-chained audit log | `core/permissions.py`, `core/approvals.py`, `security/` | Working; JARVIS can't approve himself |
| Local brains (Ollama) + router | `models/ollama.py`, `models/router.py` | Working |
| Cloud brains: Claude, OpenAI, DeepSeek, any OpenAI-compatible URL | `models/cloud.py` | Working; no automatic failover |
| Chat, memory (facts, recall/remember, memory map), get-to-know-you | `core/chat.py`, `core/memory.py`, `core/getknow.py` | Working; no "forget" tool, no expiry |
| Voice: wake word, faster-whisper STT, Piper TTS, interrupt | `voice/` | Working (reported); mishearing still reported |
| PC control: apps, files, keys/mouse, volume, lock, sleep/restart/shutdown with approval | `tools/pc.py`, `tools/control.py`, `tools/apps.py` | Working |
| Everyday tools: weather, find/read files, clipboard, calculator | `tools/everyday.py` | Working |
| Web search/read, Live view, real page screenshots | `tools/web.py`, `tools/pageshot.py`, web UI | Working |
| Music help (theory, MIDI, analysis, mastering, sample search, AbletonOSC) | `src/jarvis/music/` | Working; no DAW installed to test against |
| Discord bot, Linked PCs, hologram face | `discord_bot/`, `link.py`, `avatar.py` | Working (reported) |
| Windows app (WPF), Mac/Linux app (PySide6), web command center | `desktop/`, `qtapp/`, `web/` | Working |
| Worlds service (separate process, token auth) | `src/worlds/server.py`, `__main__.py` | Working |
| Agent runtime: think/tool/answer loop, limits, retries, real file checks | `worlds/agents/runtime.py`, `tools.py`, `llm.py` | Working on Ollama; tools: notes, files, calc, web_search, web_read |
| Agent teams: manager plan, dependency order, reviewer PASS/FAIL | `worlds/agents/team.py` | Working; no agent-to-agent messages |
| Project Factory (rows of stations, crews, approvals) | `worlds/agents/factory.py`, `web/factory.js` | Working with a fake model; not tried on a real model end to end (reported) |
| Agent World planet (buildings, one robot per real agent, brain feed, job board) | `web/planet.js` | Working |
| Stock World: indicators, 15 strategies, risk manager, paper broker, backtester, supervisor, exam, starter pack, Brain Lab, live Yahoo 1-minute feed, replay | `src/worlds/trading/`, `supervisor.py`, `feed.py`, `botlab.py`, `web/city3d.js` | Working (tests) |
| Real Trading tab (Alpaca, locked) | `src/worlds/live.py` | Built, locked in builds; never tried with real keys |
| XTECH robot: rigged GLB, 17 bones, 10 animations | `web/models/xtech-rigged.glb`, `web/robot.js`, `packaging/blender/rig_xtech.py` | Working |
| three.js 0.170.0, vendored (no npm, no build step) | `web/vendor/three` | Working |

## 2. What is broken or missing (with the reason found in the code)

### The user's own reports (2026-12-12)

| Report | Cause found | Fix (phase) |
|---|---|---|
| Stock World beds are outside, not in the buildings | `city3d.js` `station()` builds every bot's desk, chair, monitors and bed in a group at `z = 11.5` in front of its tower, on the plaza | Put each bot's room inside the ground floor of its tower behind glass, and move the robot through the door (1) |
| Both worlds are laggy | Not yet measured (FPS is measured in Phase 1 before any change). Likely causes in code: every Stock bot adds its own PointLight and SpotLight (2 dynamic lights per bot, so every lit pixel loops over 20-30 lights); full-resolution UnrealBloom at pixel ratio 2; the robot is a 48k-vertex skinned mesh, one copy per robot, each casting shadows with frustum culling off; animation mixers update every frame even off screen; props are hundreds of separate meshes (70 `new THREE.Mesh` sites in city3d.js, many inside per-bot loops); `preserveDrawingBuffer: true` in planet.js and factory.js | Shared lights only, emissive glow instead of per-bot lights, half-res bloom, low-poly robot level of detail for distance, shadows only from the key light, merged/instanced props, skip far or hidden robots, adaptive resolution. Target 60 FPS measured, not promised (1, 10) |
| Warehouse bots didn't get the new model | `factory.js` still draws its own round robot (`function robot(col)`, line 169); it never imports `robot.js` | Use the shared XTECH robot in the warehouse (1) |
| Not all the bots are there | Agent templates: 6 (manager, planner, researcher, writer, analyst, reviewer) in `worlds/agents/models.py`. The V3 roster needs 30 roles | 30 role templates, created on demand, not 30 running models (3) |
| Want to see what everyone is thinking and doing | Real thoughts exist (agent tool events carry a "thought"; Brain feed, Brain Lab), but agents sit idle unless a job is started by hand, so there is little to see | Every robot has a live panel from real events; JARVIS and schedules give agents real work (3, 5, 7) |
| Real AI agents on Ollama, smart, with web search | They are real: `worlds/agents/llm.py` calls Ollama `/api/chat`; tools include `web_search` and `web_read`. Default brain qwen2.5:7b is small for planning | Per-role model choice (qwen3 8B for planners/reviewers, qwen2.5-coder for code, gemma4 for vision), optional cloud brain with the user's key, plus verification so a weak answer can't pass (3, 4) |
| A researcher bot that learns on the internet | A "researcher" template exists, but nothing it learns is kept between jobs | Research department: PLAN, INVESTIGATE, REVIEW, WRITE, VERIFY with citations; findings saved to a shared, searchable knowledge base (6) |
| "I say what I want and JARVIS sets them off" | No JARVIS-to-Worlds client: nothing in `src/jarvis` calls the Worlds API (only the persona text mentions it) | `jarvis/tools/worlds.py` + JARVIS as the executive manager (5) |
| When do paper trades start showing data? | (a) The live feed only has bars in US market hours: Monday to Friday 9:30 AM to 4:00 PM New York = 6:30 AM to 1:00 PM Pacific. Today is Saturday, so nothing trades until Monday 6:30 AM PT. (b) Running bots are not remembered: after the Worlds server restarts (or the PC reboots) every bot is stopped until someone presses Start, Paper Test or Starter pack | Remember running paper bots and resume them after a restart; a clear "Market closed, opens Mon 6:30 AM PT" banner; weekend practice on a labelled replay (quick fix, with Phase 1) |
| A bot just for researching stocks and strategies | Missing | Trading department "Stock Researcher" agent: web research + the existing exam/backtester on real recorded bars; writes cited strategy reports; can propose a bot to Bot Lab, never deploy it without the user (6) |

### Other gaps found

- README.md and PROJECT_STATUS.md are stale (README still says "M1 scaffold").
- No bot or agent run resumes after a restart (runs are marked "interrupted").
- Agents have no persistent identity beyond a config row: no private memory, skills, history,
  budgets or supervisor (V3 Phase 3).
- No agent-to-agent messages, task leases or idempotent actions (V3 Phase 4).
- Events have no sequence numbers, so a reconnecting page can't tell what it missed (V3 Phase 7).
- The robot has 10 animations; V3 needs run, inspect, talk, charge, warn, wait, deliver and power
  down too (V3 Phase 2).
- FFmpeg is not installed (the media factory can't render until the user OKs installing it).

## 3. Contradictions to settle

| # | Contradiction | Recommendation |
|---|---|---|
| C1 | Secrets: README says Windows Credential Manager; the code and HANDOFF use `.env` (git-ignored); V3 Phase 9 asks for Credential Manager; the factory spec uses `~/.content-factory/` files with Unix permission 600 | Move secrets to Windows Credential Manager (Keychain on Mac, Secret Service on Linux) through one `secrets` module, with `.env` read once and migrated; fix the README. Needs the `keyring` package: ask first |
| C2 | The factory spec is Node.js 20 on ports 4330/4319; JARVIS is Python/aiohttp | Keep Python. Serve the same JSON shapes (`/api/conveyor`, `/api/videos`, `/api/revise`, `/api/posts`...) from the Worlds server, documented as interface-compatible. No Node |
| C3 | The factory's doorbell wakes a Claude Code session; JARVIS's workers are its own agents on Ollama | JARVIS's own agents do the work; the doorbell API stays so a Claude Code session can also take requests if the user wants |
| C4 | Trading: V3 says paper only; the 2026-12-11 brief allowed live trading behind a clear control; a locked Real Trading tab exists; the "unlock real money?" question is still open | V3 stays paper only. The Real Trading tab stays locked and untouched |
| C5 | PROJECT_AUDIT.md says "no three.js, hand-written canvas"; the worlds now use vendored three.js | three.js stays (vendored, pinned 0.170.0, no npm). Update the audit |
| C6 | V3 Phase 1 asks for demo data; the user's rule is no fake data | Demo data only behind a visible DEMO label and a switch, never mixed with real data (the Stock World Demo show already works this way) |
| C7 | Three separate worlds today (Agent World planet, Project Factory warehouse, Stock City) versus one HQ building | Build the HQ as the main world; keep the planet and the city reachable from it (a door or elevator) until the user says to retire them. Nothing deleted |
| C8 | Poster department sizes (6/5/4/4/4/3/4) vs the written roster (4/5/5/3/3/4/3/3 incl. Executive) | Written roster wins |
| C9 | V3 Phase 9 "service continues after the UI closes" vs current behaviour | Already true for the Worlds process; Windows startup only with the user's permission |

## 4. Target architecture

```
You (voice / text)
   |
JARVIS engine (src/jarvis)  --- tools/worlds.py: authenticated local API (Bearer token, 127.0.0.1)
   |                                        |
   |                              Worlds service (src/worlds, runs with JARVIS closed)
   |                                 Orchestrator: projects, task graph, queue with leases,
   |                                 approvals, verification
   |                                 Departments: Development, Content, Security, Research,
   |                                 Trading (paper), Operations, Agent Lab
   |                                 Infrastructure: SQLite, memory, permissions, event log
   |                                 Brains: Ollama (default, free), cloud with the user's key
   |                                        |
   |                              Events (SSE today, with sequence numbers + snapshot)
   |                                        |
   +---- WPF / Qt / browser  <----  three.js HQ (/hq) and the existing pages
```

- One source of truth: the Worlds database. The 3D world only draws what events say.
- Every robot = one persistent agent. No random movement presented as work. An idle company
  looks idle.
- Safety stays in code: permissions, approvals and the paper-only order path, never prompts.

## 5. The HQ building (Phase 1 layout)

Dark metal and glass, one building, departments as glass-walled rooms off a central atrium:

| Area | Contents |
|---|---|
| Executive command center (atrium) | JARVIS hologram globe, company status wall (real counts only), project board |
| Software development | Desks with real screens (current file, test results), build/test/debug/deploy board |
| Media production factory | Two belts, nine stations (the factory spec's names and colours), review room |
| Research | Terminals, source wall, report shelf |
| Cybersecurity | Wall map, audit/dependency/monitor screens (authorised scans of the user's own code only) |
| Paper trading | Chart walls fed by the existing Stock World data, a desk per bot, PAPER ONLY sign |
| Automation | Schedules board, file-processing bench |
| Agent Lab | Glass tube for new agents, skills bench, evaluation screens |
| Charging area | One charging pod per agent (where idle robots rest; beds/sleep at night) |
| Server room, meeting rooms, storage, delivery dock | Meeting room for agent-to-agent messages; delivery dock where finished artifacts are handed over |

Controls: orbit, free fly, first and third person, click to focus, teleport list, doors that open,
minimap, fullscreen, graphics settings (low/medium/high), smooth camera flights, saved camera and
settings.

## 6. Migration plan (each phase ends at the acceptance gate in section 8)

| Phase | Build | Main files |
|---|---|---|
| 1 | **First the fixes you asked for**: measure FPS in all three worlds; cut the lag; beds and desks inside the towers; XTECH robots in the warehouse; paper bots resume after a restart + market-hours banner. **Then the HQ**: `/hq` page with the building, departments, cameras, minimap, settings, persistence, DEMO-labelled data | `web/city3d.js`, `planet.js`, `factory.js`, `robot.js`, `supervisor.py`, new `web/hq/*.js`, `server.py` route |
| 2 | Robot states and animations (add run, inspect, talk, charge, warn, wait, deliver, power down in `rig_xtech.py`), low-poly level of detail, waypoint navigation with doors, robot detail panel (unknown shown as unknown) | `packaging/blender/rig_xtech.py`, `robot.js`, `web/hq/nav.js` |
| 3 | Persistent agents: id, name, role, department, model, personality, instructions, private memory and workspace, permissions, versioned skills, history, budgets, supervisor, state, logs, artifacts; Agent Studio (create, edit, pause, restart, duplicate, archive); 30 role templates | `worlds/agents/models.py`, `store.py` (migration), new `studio` API + page |
| 4 | Multi-agent execution: task graph, delegation, messages, shared + private memory, priorities, resource-aware parallelism (one GPU model at a time by default), retries, timeouts, cancel, checkpoints, approvals, independent verification, task leases, idempotent actions, recoverable queue | `worlds/agents/team.py`, new `queue.py`, `messages.py` |
| 5 | JARVIS as executive manager: "JARVIS, build me X" creates a project, picks departments, assigns agents, watches, asks approvals, verifies, delivers, explains what each agent is doing and why; talk to one agent directly | new `src/jarvis/tools/worlds.py`, persona, engine RPC |
| 6 | Department workflows: Development (repo, branch per task, tests), Content (the nine-station factory spec, publishing test-only), Security (authorised audits), Research (5-step cited reports + knowledge base), Trading (Stock Researcher, reuse broker/risk/backtester, paper only, replay vs delayed vs live labelled), Automation (schedules, files) | `worlds/departments/*` |
| 7 | Live sync: event sequence numbers, snapshot on reconnect, every listed event type, no invented percentages | `server.py`, `world.py`, `web/hq/sync.js` |
| 8 | Improvement: reviewed, versioned skill library; proposals with tests and rollback; measured outcomes | `worlds/agents/skills.py` |
| 9 | Local first: service keeps running, Windows startup only with permission, storage location setting, Credential Manager (C1), localhost only, scoped approvals enforced in backend tools | `worlds/__main__.py`, `jarvis/security` |
| 10 | Performance pass across the HQ: instancing, shared materials, atlases, LOD, culling, limited shadows, adjustable resolution, pause when hidden, RAM/VRAM watch, one heavy model/render at a time | `web/hq/*` |

### Track B: JARVIS assistant features (the ULTRON-style list), kept as JARVIS

Name stays JARVIS. Free/local options stay the default; paid services only with the user's key.

| Feature | Status today | Plan |
|---|---|---|
| Ollama, OpenAI-compatible, Claude, OpenAI, DeepSeek | Have | Keep |
| LM Studio, llama.cpp, vLLM, Groq, Mistral, xAI, OpenRouter, Together | Possible today through "Other (OpenAI-compatible)" by typing a URL | Add each as a preset with its URL so it's one click |
| Gemini (text) | Possible through the OpenAI-compatible URL | Preset |
| Gemini Live (real-time voice) | Missing | Optional voice engine with the user's Gemini key (has a free tier with limits); local voice stays the default |
| Pick speech-in, brain and speech-out separately | Partly (Whisper / any brain / Piper) | Settings page with three independent choices |
| ElevenLabs voices | Missing | Optional, user's key (paid) |
| Windows built-in voices (SAPI), Piper voices | Piper yes, SAPI no | Add SAPI (free) and more Piper voices |
| Multilingual speech | English model only (base.en) | Multilingual Whisper model on the user's OK (bigger download) |
| Push-to-talk, audio device picker, mic test, output volume | Wake word yes; the rest missing | Add |
| Memory: past chats, preferences, search, inspect/delete | Have (no "forget" tool, no session summaries) | "forget" with approval; session summaries |
| Background agents, checkpoints, resume after restart | Runs exist; no resume | Phase 4 |
| Deep research PLAN, INVESTIGATE, REVIEW, WRITE, VERIFY | Partly (researcher + reviewer) | Phase 6 Research |
| Agents defined in Markdown files | Missing (JSON in the database) | Import/export agents as `.md` (Phase 3) |
| Desktop control: apps, windows, keys, mouse, typing | Have (with approvals) | Keep |
| Volume, lock, sleep, restart, shutdown | Have (power needs approval) | Keep |
| Screen brightness | Missing | Laptops yes (WMI); most desktop monitors can't be controlled from Windows, so JARVIS says so instead of faking it |
| Wi-Fi on/off, connect | Missing | Possible with `netsh`, behind approval |
| Browser: open sites, search, read pages | Have | Tab control only through the built-in page reader, not the user's own browser |
| Read and summarise files, clipboard actions | Have | Add one-click translate/summarise/explain/fix on copied text |
| Screen awareness | Have (needs the gemma4 vision model, installed) | Keep |
| Webcam | Missing | Possible (OpenCV, a new package: ask first), off by default |
| Routines: reminders, weekly/monthly, intervals, at startup, after inactivity | Missing (no scheduler) | APScheduler (already pinned in DECISIONS) + optional Windows Task Scheduler entries with approval |
| Opening briefing, check-ins, quiet hours, topic monitoring | Missing | Add, all off by default |
| Phone dashboard with QR pairing, sessions, revoke, optional HTTPS | Linked PCs (pairing code) exist; phone dashboard missing | LAN dashboard with QR pairing, expiring tokens, revoke; HTTPS optional |
| Plugins as Python files, auto-discovered | Missing | Plugin folder; each plugin's permissions approved by the user |
| Model fallback, timeouts, provider health | Timeouts and health yes; fallback no | Automatic fallback order the user sets |
| "Requested vs done vs verified" reporting | Partly | Every tool result says which of the three it is |
| Windows, Mac, Linux | Have (WPF + Qt) | Keep |
| Lip sync | Face talks from loudness | Keep honest wording: "mouth follows the voice", not true lip sync |

Not offered (impossible or against the rules): anything that controls real money, sends messages
or posts without the user's yes, or grants itself permissions.

## 7. The 30 roles (templates; agents are created when needed, one model loaded at a time)

| Department | Roles |
|---|---|
| Executive (4) | CEO, manager, supervisor, project planner |
| Development (5) | Python developer, web developer, Roblox developer, debugger, QA tester |
| Content (5) | Researcher, scriptwriter, video editor, thumbnail designer, publisher |
| Security (3) | Security analyst, code auditor, system monitor |
| Research (3) | Web researcher, fact checker, data analyst |
| Trading (4) | Market analyst, strategy developer (Stock Researcher), risk manager, paper trading bot |
| Operations (3) | File manager, scheduler, automation engineer |
| Agent Lab (3) | Agent creator, skills trainer, performance evaluator |

## 8. Acceptance gate (after every phase)

1. Start the app and the Worlds service.
2. Run the tests: `pytest`, `ruff check .`, `mypy`, `dotnet build` (when the desktop changes).
3. Show the feature working: a screenshot through `--snapshot` or the browser pane (never a full
   screen capture), or the command output.
4. For 3D work: the measured FPS (with the view and the number of robots).
5. List the changed files and the remaining issues; update this plan, docs/PROGRESS.md and the
   vault checkpoint; commit.
6. Wait for the user's OK before the next phase.

Phase-specific checks:

| Phase | Done when |
|---|---|
| 1 | FPS measured before and after in each world; beds/desks inside the towers; warehouse robots are XTECH; a paper bot left running is running again after a Worlds restart; the HQ loads in under 3 s, every department is reachable by teleport and minimap, every camera mode and setting works, demo data is labelled DEMO |
| 2 | Each robot state plays its animation from a real (or labelled demo) state; robots walk around obstacles and through doors; the detail panel shows real fields and "unknown" for missing ones |
| 3 | Agents survive a restart with identity, memory and history; Studio create/edit/pause/restart/duplicate/archive work; 30 templates load |
| 4 | A graph of 5+ tasks runs with dependencies, one killed mid-run resumes from its checkpoint without running a step twice; "done" needs a real artifact or passing test |
| 5 | "JARVIS, research X and write me a report" creates a project, assigns agents, and delivers a cited file; JARVIS explains each agent's job |
| 6 | Each department completes one real task end to end (Content: the spec's end-to-end check with test publishing only) |
| 7 | Closing and reopening the page mid-task shows the same state with no missed events |
| 8-10 | As listed in docs/v3-pack/MASTER_PLAN.md |

## 9. Baseline test run (Phase 0)

Run on 2026-12-12 at commit `cdcd962`, this PC (Windows 11, Python 3.11 venv):

| Check | Command | Result |
|---|---|---|
| Unit and integration tests | `.venv\Scripts\python -m pytest -q` | **488 passed**, 0 failed, 1 warning (discord.py imports `audioop`, deprecated for Python 3.13; harmless on 3.11), 6 min 53 s |
| Lint | `.venv\Scripts\python -m ruff check .` | All checks passed |
| Types | `.venv\Scripts\python -m mypy` | No issues in 203 source files |
| Desktop build | `dotnet build` | Not run (no desktop change in Phase 0) |
| FPS | browser | Not measured yet: first step of Phase 1, before any change |

## 10. Questions for the user before Phase 1

1. HQ and the old worlds: build the HQ as the main world and keep the planet and Stock City
   reachable from it (recommended), or replace them?
2. Secrets: move API keys to Windows Credential Manager (adds the `keyring` package)?
3. FFmpeg: OK to install it (needed for the media factory's rendering, Phase 6)?
