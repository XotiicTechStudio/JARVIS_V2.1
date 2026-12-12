# JARVIS_V2.1: Research (M0, focused)

Date: 2026-12-08. Sources: GitHub API and READMEs, PyPI JSON, public Instagram pages, and the old project on disk. Facts only. Anything not checked is marked **unverified**.

## 1. Old project: `D:\CODE\JARVIS_PRO_REAL` (read only, not changed)

**What it is:** `jarvis_real.py` (22 KB) is a **console** voice loop: SpeechRecognition wake word → LangChain 0.1 agent on Ollama → pyttsx3. It also has a JSON memory file, a settings manager and a tool loader for `tools/*.py`. The orb colours in the settings hint at an old overlay, but no PySide6 UI is in this file. The default model in its settings is `openhermes:7b-mistral`, not qwen2.5.

**Problems found:**
- `subprocess.Popen(..., shell=True)` with model-supplied names in `app_launcher.py` and `pc_control.py`. This is command injection.
- `eval()` in `utility_tools.py`, `discord_jarvis_bot.py` and `video_tools.py`. The first two use a stripped builtins dict, which is still escapable.
- Unconfirmed `os.remove` in `file_tools.py`.
- LangChain 0.1 pins, which are long outdated.
- An "uncensored/naughty mode" setting.
- No hardcoded API keys or passwords were found by a pattern search.

**Port / rewrite / drop:**
| Old file | Verdict | Where it goes |
|---|---|---|
| `system_monitor.py`, `monitoring_tools.py` | **Rewrite** (psutil + NVML) | M3 metrics service, system bots |
| `app_launcher.py` | **Rewrite**: no `shell=True`; resolve to a known exe path or Start-menu entry; approval for unknown apps | M4 tools |
| `screenshot.py` (mss) | **Port** | M4 tools (later M9 OCR) |
| `OCR.py` (pytesseract) | **Later**: needs Tesseract installed; compare with Windows built-in OCR | after v1 |
| `file_tools.py` | **Rewrite**: read/search first; move/delete only through the approval queue; path allowlist | M4 / Bot Lab |
| `web_tools.py`, `duckduckgo.py` | **Rewrite** as the ATLAS research tool with source citations | M6 |
| `stock_tracker.py` (yfinance, 25 KB) | **Reuse ideas** for the data adapter and watchlists | M8 |
| `calendar_tools.py`, `productivity_tools.py` | **Reuse ideas** for the Task Reminder bot and scheduler | M7 |
| `utility_tools.py` calculator | **Rewrite** with a safe AST evaluator (no eval) | M4 |
| `time_tool.py`, `network_tools.py` (info only) | **Port** | M4 / M7 |
| `data_analysis.py`, `chart_generator.py` | **Later** | after v1 |
| `pc_control.py`, `automation_tools.py`, `media_tools.py`, `video_tools.py` | **Later**: computer-control phase, behind permissions | after v1 |
| `email_tools.py`, `sms_tools.py` | **Later**: sending messages always needs approval | after v1 |
| `llm_tools.py` | **Drop** (replaced by the model router) | — |
| `discord_jarvis_bot.py`, `live_stream_module.py` | **Drop from JARVIS**: a separate product; screen streaming is a privacy risk | — |
| `arp_scan.py`, `network_scanner.py` (scapy) | **Drop**: LAN scanning is out of scope | — |
| `matrix.py`, `creative_tools.py`, `security_tools.py` | **Drop** (cosmetic or trivial) | — |
| `file_manager.py`, `media_controller.py`, `smart_home_real.py` | **Drop**: empty stubs (66–106 bytes) | — |

Other folders (`D:\CODE\jarvis`, `D:\CODE\JARVIS AI`) are older single-file versions. They were not reviewed in depth.

## 2. Instagram reels (inspiration)
All 6 pages loaded logged-out. **No video content was visible.** Only captions, comments and metadata could be read, so nothing below describes what the videos show.

| # | Creator | What the caption says | Usable for us |
|---|---|---|---|
| 1 | zubair_trabzada | Own JARVIS running 100% locally on local models, open source, no API costs | Confirms the local-first goal |
| 2 | darwinaiassistant | "Darwin" (Win/Mac): agents, persistent memory, automations, email, tasks, voice, files and apps, futuristic UI, hand gestures | Closest feature list; a commercial product with no code |
| 3 | mylittleplanet.ai | No-code "AI planet": idea lab → brain → builders → exam hall → phone message | A pipeline idea similar to our research flow (ATLAS → CRITIC → ARCHIVE) |
| 4 | blakeestephens | "If you want your own JARVIS, check my profile" | Nothing concrete |
| 5 | iam.yungceo (+ infinibotos) | No caption visible | Nothing concrete |
| 6 | nickafischer | "1DTE Python Bots" (#daytrading #optionstrading) | Only the topic. 1DTE options are real-money day trading, so Stock Lab stays paper only |

**To see the videos themselves, the user can screen-record them or describe them.** The reference image in `references/` is the main visual target.

## 3. Library checks (PyPI + GitHub, 2026-12-08)
| Library | Version | Licence | Win / py3.11 | Status | Decision |
|---|---|---|---|---|---|
| PySide6 | 6.12.1 | LGPL-3 / GPL | abi3 wheels (6.12.1 wheel **unverified**) | active | ✅ keep. Pin at install |
| qasync | 0.28.0 | BSD-2 | pure | active, supports PySide6 | ✅ keep |
| pyqtgraph | 0.14.0 | MIT | pure | active. PySide6 support **not confirmed from the fetched text** | ✅ keep, with an M1 smoke test. Fallback: QtGraphs |
| ollama (python) | ~0.6.5 | MIT | pure | active | ✅ keep (or plain httpx) |
| faster-whisper | ~1.2.1 | MIT | yes (CTranslate2) | active | ✅ keep. CPU int8 works. Has a **built-in VAD** (`vad_filter=True`) |
| openwakeword | 0.6.0 (repo newer) | Apache-2 code; **pretrained models CC BY-NC-SA 4.0** | pure, **ONNX on Windows** (no tflite) | active repo, old PyPI release | ✅ keep. The model phrase is **"hey jarvis"**, not "jarvis". Plain "Jarvis" needs custom training (Colab notebook). Non-commercial model licence is fine for personal use |
| silero-vad | 6.3 | MIT | pure, **needs torch** | active | ❌ not on its own. PyTorch is ~2 GB. Use the VAD built into faster-whisper and openWakeWord |
| piper-tts | 1.9.0 (Alpha) | **GPL-3.0** (rhasspy/piper archived; now OHF-Voice/piper1-gpl) | abi3 win wheel | active | ⚠️ fine for personal use. GPL matters only if the app is ever distributed. Keep it behind a TTS interface |
| kokoro | ~0.9.4 | Apache-2 | pure, needs espeak-ng installed | **stale** (last push 2025-08) | Alternative TTS. Second choice |
| RealtimeSTT / RealtimeTTS | 1.2.0 / ~0.8.10 | Apache-2 / MIT·Apache (conflicting) | pure | active | Not used as the core (big dependency surface). Read for barge-in patterns |
| pyttsx3 | — | MPL | — | — | ✅ fallback TTS |
| sqlite-vec | 0.1.9 stable (0.1.10a4 alpha) | MIT/Apache-2 | win wheel | last push 2026-05 | ✅ pin 0.1.9 |
| APScheduler | 3.11.3 (4.0 alpha) | MIT | pure | active | ✅ pin 3.x |
| nvidia-ml-py | ~13.x | BSD | pure | active | ✅ keep |
| windows-toasts | 1.4.0 | Apache-2 | pure, py≥3.11 | active | ✅ keep (needs winrt-runtime) |
| keyring | 25.7.0 | MIT | pywin32-ctypes | active | ✅ keep |
| yfinance | — | Apache-2 | pure | active, unofficial Yahoo API | ✅ keep, with a cache and data-gap flags |
| quantstats | — | Apache-2 | pure | active; pulls matplotlib and seaborn | Optional, later, for HTML tear sheets |
| backtesting.py | — | **AGPL-3.0** | — | active | ❌ don't copy code. Borrow the Strategy `init/next` API idea |
| vectorbt | — | **Apache-2 + Commons Clause**, numba | — | active | ❌ not as a dependency |

## 4. Agent frameworks: decision
Checked: CrewAI, LangGraph, Microsoft Agent Framework, AutoGen, CAMEL, AgentVerse, AgentScope, smolagents, OpenAI Agents SDK, OpenClaw, Hermes Agent. Details are in `PROJECT_COMPARISON.md`.

**Decision: build our own small orchestrator** (as planned) and borrow these patterns:
- **LangGraph:** checkpointed task state and human-in-the-loop *interrupts*. These become our approval queue and resumable tasks.
- **CrewAI Flows:** deterministic code drives the workflow, and the LLM handles individual steps only.
- **OpenAI Agents SDK:** handoffs (delegation), guardrails on input and output, tracing.
- **Personal Jarvis (Dodaios fork):** a 4-level per-tool risk policy (**safe / monitor / ask / block**). Adopted for our permission manager.
- **b1-loop/jarvis-desktop:** per-turn **tool selection** for small models (only the relevant tools are sent to the 7B model), spoken confirmation before state-changing tools, barge-in (stop TTS the moment the user speaks).
- **Hermes Agent:** FTS5 session search, cron with delivery, skills learned from experience (idea for later).
- **AgentScope:** leader/worker team and permission bypass mode (we won't add a bypass).

Why not adopt one: AutoGen is **archived**. smolagents runs LLM-written Python and is **not a sandbox**, per its own README. CrewAI turns on **telemetry by default** and has a big dependency tree. Agent Framework's quickstart is Azure-centred. None of them has a credit economy or our permission rules. Their main value is cloud-model plumbing we don't need.

## 5. Risks found in research
- Wake word: "hey jarvis" ships pretrained. Plain "Jarvis" needs a custom model (training in Colab). Plan: ship with "hey jarvis", add custom training later as an option.
- Piper is GPL: no problem for personal use. Recorded in DECISIONS.
- Prompt injection from web pages and agent output: confirmed as a real issue by OpenClaw's and smolagents' own security notes. Our permission checks live in code, never in prompts.
- yfinance is unofficial and can break. Use a cache and adapter, and show a clear "data unavailable" state.

## 6. GitHub + YouTube search: holographic avatars and JARVIS apps (2026-12-08)
Unauthenticated GitHub search API. All star counts and licences are from the API on this date.

**MIRA / Reznikov Engineering**
- `RubenM1990/APEX-UI` (191★, MIT): the front interface of APEX by Reznikov Engineering. Its README says the "Apex Humanoid" particle figure is **not included** and lives in a separate repo, which we did not find. No public MIRA code was found. MIRA itself is sold commercially.

**Avatar techniques found** (none morphs an orb into a human figure; our transformation is original)
- `NadavRosenberg/3DAgent`: three.js GLB head with ARKit blendshapes. Lip-sync from TTS audio energy plus phoneme visemes. No licence, so ideas only.
- `SLxnoat/JARVIS-Mark-LVII`: PyQt6 HUD with an 8,000-particle face drawn by QPainter and NumPy on the CPU. Viseme mouth sync. CC BY-NC 4.0, so ideas only.
- `authrain-cloud-abdullahformuli/Mark-LVI`: QPainter 3D head from the MediaPipe face mesh, about 50 mouth shapes a second from audio formants. CC BY-NC 4.0, so ideas only.
- `atulyaai/Atulya-Tantra` (MIT): particle-hologram web UI; the renderer isn't named.
- Takeaway for M5: drive the avatar's mouth from TTS **visemes and audio energy**, not just volume. Our GPU QML pipeline already beats CPU QPainter for performance.

**JARVIS desktop apps on a similar stack** (for later reference)
- `bertrandmbanwi/Jarvis` (48★, MIT): Python + Next.js + Three.js, 109+ tools.
- `vincenzo-afk/BASIC-JARVIS` (35★): Electron + FastAPI + Ollama.
- PySide6 + Ollama: `putbullet/CatchAI` ("Hey Jarvis" wake word), `wissem-ben-khalifa/jarvis_local` (MIT), `Amanbig/friday` (GPL-3.0, PySide6 + QML).

**YouTube:** all 6 search-results pages came back as an empty shell through the fetcher, so no videos were read and nothing was assumed about their contents. To use a video, the user must share its link.

## 7. M4 prior art: Ollama chat and memory (GitHub + official docs, 2026-12-08)
- **Ollama API (official docs):**
  - Chat history is kept by the client: the app re-sends `messages` on every call.
  - Streaming sends JSON objects. The final one has `done`, `done_reason`, `eval_count` and `eval_duration` (in ns, so tokens/s = count / duration × 1e9).
  - Tool calls come back in `message.tool_calls[].function{name, arguments}`. Results go back as `{"role": "tool", "content", "tool_name"}`.
  - `options.num_ctx` sets the context size. `keep_alive` defaults to 5m.
  - Our client (`models/ollama.py`) follows all of this. Some models return `arguments` as a JSON string; we accept both.
- **sqlite-vec** (Apache-2.0 OR MIT):
  - It uses `vec0` virtual tables, with KNN search as `WHERE emb MATCH ? ORDER BY distance LIMIT k`.
  - It is pre-v1, so we pin the version (decided in M0).
- **Memory designs to borrow (ideas only):**
  - `MakiDevelop/memory-hall` (Apache-2.0): hybrid BM25 + vector search, dedupe by content hash, SQLite WAL. Its README says it's "comfortable to ~100k" entries.
  - `philadelfic/LLM-second-brain` (MIT): SQLite + sqlite-vec + FTS5 with Ollama embeddings, the same stack we planned for M4.3.
- **PySide6 + Ollama chat apps:**
  - `rillToMe/local-ai-assistant` keeps the last N messages in JSON files. It's unmaintained and no licence file is confirmed.
  - `Xeakaes/NexaDesk` (MIT) supports several providers.
  - No project found builds a permission-checked tool registry like ours.
- No ready-made "JARVIS persona" prompt repos were found, so we write our own persona (M4.2).

## 8. JARVIS tools: what other assistants have (GitHub API, 2026-12-12)
Licences and stars from the GitHub API today. Ideas only; no code copied.
- `leon-ai/leon` (17.8k★, MIT): native skills for controlled actions + SKILL.md agent skills. Idea kept: skills as small, permission-checked units (we already do this as tools).
- `isair/jarvis` (2.5k★, licence NOASSERTION, so ideas only): built-ins for web search, weather, time, screenshot OCR, file access inside home, opt-in search of text/Markdown folders, MCP tools.
- `Surajkumar5050/zyron-assistant` (123★, MIT): "find that PDF I opened yesterday", clipboard history, system health, process reaper, Telegram remote.
- `bertrandmbanwi/Jarvis` (48★, MIT): 106-tool registry, MCP both ways (use MCP servers, and offer its tools to other agents), Playwright browser automation.
- `MohitRawat017/ASSISTANT` (MIT), `hasan-murad1/personal-ai-agent` (MIT): Gmail/Calendar tools, confirmation before risky actions, email only to approved recipients.
**Gaps JARVIS had, now built (tools/everyday.py):** weather (Open-Meteo, free, no key; only the place name is sent), find_files (own folders, by name/kind/age, read-only), read_file (text/docx; PDF needs pypdf, not installed), read_clipboard, calculate (AST, never eval; unit conversions).
**Next candidates:** MCP client (use any MCP server's tools; biggest jump in usefulness, needs care with permissions), opt-in document search over chosen folders (we have memory search already), Gmail/Calendar (needs OAuth: user's call), clipboard history.
