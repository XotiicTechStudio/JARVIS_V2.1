# JARVIS_V2.1: Progress

- 2026-12-08: project created; Stage 1 Understand; plan approved; M0 research done (`research/*.md`).
- 2026-12-08: **M1 scaffold** (commit 811ab66): Python 3.11.9 + Ollama 0.40.21 installed, qwen2.5:7b pulled; PySide6 window, install.bat/run.bat, tests green.
- 2026-12-08: **M2 foundation done and tested.**
  - M2.1 (b67cb3a): validated settings from env/.env, JSON log files with secret redaction, async event bus.
  - M2.2 (32e6ed3): SQLite (WAL) + Alembic migration 0001, single writer thread; test: 200 concurrent writers lose nothing; models match migrations.
  - M2.3 (7492537): actors (user/agent/system), hash-chained audit log (DB triggers block edits; tampering detected by `verify()`), approval queue (only the user decides; JARVIS can't approve its own requests; unanswered = expired = no; orphans expire on restart), permission manager (user-only grants; SAFE/MONITOR/ASK/BLOCK; sensitive tags force ASK; blocked tools never run, even for the user; every decision audited). Services wired into app start/stop; window shows "core online · audit chain verified".
  - Tests: 46 pass; ruff + mypy clean; real launch creates data/jarvis.db + logs/jarvis.log, audit shows app.start/app.stop, exit 0.
- 2026-12-08: **M3.1** (da640e7) theme + navigation. **M3.2/3.2b**: presence state from real events, QML reactor, original holographic male JARVIS (user request, MIRA-reel inspired; MIRA is a paid product, nothing copied), reactor<->human transformation animation. 60 tests; real launch ok. Added PROJECT_STATUS.md + NEXT_STEPS.md (brief requirement).
- 2026-12-08: **M3.3** real system metrics: `system/metrics.py` (psutil + nvidia-ml-py) sampled every 2 s off the UI thread by `SystemMonitor` (history, `MetricsUpdated` events, presence WARNING on RAM >= 95% or GPU >= 85 °C). Home SYSTEM tiles; System Monitor page (CPU/RAM/GPU/VRAM meters, load-history chart, drives, network, uptime, top processes). CPU temperature shows "unavailable" on Windows (psutil can't read it; no fake value). 69 tests; ruff + mypy clean; real launch ok.
- 2026-12-08: **M3.4**: notifications (DB table + migration 0002, levels info/success/warning/critical, identical repeats collapsed for 5 min) raised by real events (approval requested, audit chain broken, RAM/GPU pressure starting); header ALERTS button + popup (mark all read); tray icon (open, approvals, quit) with Windows pop-ups at `JARVIS_TOAST_LEVEL` (default warning); Approvals page (cards with approve/reject as the user, countdown, decided history) + nav badge; Activity Log page (search, outcome filter, chain verify on open). Fixed stale-reload races. 78 tests; ruff + mypy clean; real launch ok.
- 2026-12-08: **M4.1**: `models/ollama.py` (httpx async client: version, tags, ps, streaming chat with tool calls, embed; clear errors when Ollama is down), `models/router.py` (active model persisted in new `prefs` table, migration 0003; health check every 15 s; inference queue, 1 at a time by default; presence THINKING only while generating; switches audited). Header + Home show live model status. Settings page: Models panel (installed, size, quant, GPU memory, use selected, live test). Real test: qwen2.5:7b about 56 tokens/s on the RTX 3070. Qt "Fusion" base style (removes Windows 11 table marks). 86 tests incl. one live Ollama test.
- 2026-12-08: **M4.2**: chat with saved conversations (migration 0004; titles from the first message; delete asks first and is audited); streaming replies with stop (partial saved as "stopped", failures as "error" and never re-sent to the model); history trimmed to the context window (`JARVIS_NUM_CTX`, default 8192); JARVIS persona (`core/persona.py`) with an honest "what you can do right now" section: in a live test qwen first claimed it could delete files; after the fix it says it cannot and explains how. 95 tests incl. live chat.
- **Next exact action:** user asked for an "uncensored" JARVIS; agree the scope, then M4.3 memory.

## 2026-12-08: two brains + model setup
- Main brain + optional fun brain (Settings > Installed models: MAIN BRAIN / FUN BRAIN / NO FUN BRAIN). Fun brain answers only when Unfiltered or Funny is on; user-only, audited.
- Settings > Setup & Scan: Ollama installed/running check (GET OLLAMA opens ollama.com, START OLLAMA), PC scan (GPU VRAM, RAM, free disk in the models folder), 26 models sorted smartest first with fit (GPU / GPU+CPU / too big / disk), smartest main + uncensored picks, low-disk tip (OLLAMA_MODELS). Downloads only after a confirm dialog showing size; cancel works; user-only, audited.
- Fixed: UI tasks are cancelled on quit (one launch exited 1 from an HTTP call after shutdown). 6/6 launches clean.
- 105 tests, ruff, mypy green. Commits 9616b0c, db17455.

## 2026-12-08: M4.3 memory
- `memories` table + FTS5 index (migration 0005, kept in step by triggers). MemoryService: add/update/delete are user-only and audited; search is stemmed keyword search, safe query building.
- Chat: "remember that …" saves a note (source "chat"); every reply gets pinned notes + the best matches for the message. Persona says JARVIS can't change memory himself.
- Memory page: add (kind, pin), search, edit, pin/unpin, forget (confirm).
- Live test with qwen2.5:7b: recalled "Rex, a beagle" in a fresh conversation; honest that he can't delete memories. 110 tests, ruff, mypy green; 3/3 real launches clean.

## 2026-12-08: design v2 + startup sequence (M4D D1/D2)
- D1: solid navy design system, own line icons, sentence-case UI, Home redesign (hero + rings, AI brain, workforce, activity, quick actions), About panel (XotiicTech).
- D2: see-through boot screen driven by the real start-up steps; sounds: CC0 Kenney sci-fi/interface picks (licences in assets/sounds/kenney) + built-in synthesised ones; Settings > Startup & sounds (per-sound on/off, choice with preview, volume, reduced motion, boot on/off); data/sounds overrides.
- Model setup lists the whole Ollama library (snapshot + update), multi-GPU, plan for another PC/server.
- 121 tests, ruff, mypy green; real launches clean.

## 2026-12-08: D4 desktop JARVIS (part 1)
- Floating see-through reactor on the desktop (ui/desktop/pet.py): drag anywhere (stays on a monitor, position saved), click for the assistant bubble (streamed chat through ChatService, quick links into the app), right-click menu: always on top, size S/M/L, hide, quit. Colour/spin follow JARVIS's real presence state.
- Tray: "Desktop JARVIS" toggle. While the pet is shown, closing the main window hides it instead of quitting.
- Reactor painting shared with the boot screen (ui/reactor_paint.py).
- 127 tests, ruff, mypy green; live launch checked (pet visible bottom-right over other windows).
- Next: global hotkey (quick command bar), System Overview widget, more widgets.

## 2026-12-08: D4 quick command bar + global hotkey
- Ctrl+Alt+J (ui.json "hotkey", validated; "" = off) opens a launcher-style bar over any app: type to jump to any section, or Enter to ask JARVIS (answer appears in the desktop bubble). Arrow keys, Esc, click-away closes. Tray menu: "Quick command".
- Windows RegisterHotKey via a native event filter; a combo owned by another app is reported, not crashed.
- 132 tests green; verified live (hotkey sent, bar shown, "open sys" -> System Monitor).

## 2026-12-08: new WPF interface (step 1: shell + boot + Home)
- User: the PySide UI is ugly; rebuild like CrimsonCheck (WPF) and copy the reference image. Decision in DECISIONS.md.
- desktop/Jarvis.Desktop (.NET 8 WPF, no NuGet packages): starts the Python engine over a stdin/stdout pipe; glowing theme; own Reactor, RingGauge, Sparkline controls; see-through boot screen driven by real start-up steps (same sounds/prefs as before); frameless main window with title bar, sidebar, Home (hero + live rings, J-COINS card (simulated, 0 until M6), agents, real activity, quick tiles). Other pages show an honest "being rebuilt" note.
- `run-desktop.bat` builds and starts it. `JARVIS.exe --snapshot <dir>` renders its own windows to PNG (never the screen).
- Next: Chat page, System Overview desktop widget, Assistant window, Setup Guide, then the remaining pages.

## 2026-12-08: WPF interface complete (all 15 pages)
- User: "finish the UI before anything", "the menu is empty". Every menu page now has its final layout.
- Live data: Home, Chat (streaming, conversations, Unfiltered/Funny), Approvals (approve/deny), Memory (add/pin/search/forget), Activity Log (search), System Monitor (CPU/GPU/RAM/VRAM/network graphs seeded from history, GPU details, disks, top processes), Settings (main/fun brain, chat style, start-up and sounds writing data/ui.json, About).
- Later features (Agent HQ, Economy, Tasks, Research, Bot Lab, Stock Lab, Automations, File Manager) have their finished layout with honest empty states and disabled "arrives in Mx" buttons; no fake data.
- HUD look: chamfered glowing panels, light-beam/grid backdrop, bloom reactor, chrome titles. J-COINS card removed from Home (no credits yet).
- Engine: metrics.full/history, chat styles/delete, models list/set/refresh, activity search. 140 tests green.
- Next: desktop widgets (System Overview, Assistant), Setup Guide window, then the code behind the later pages.

## 2026-12-08: desktop widgets + Setup Guide (WPF)
- System Overview widget (user's favourite design): CPU/GPU/RAM sparklines seeded from history, disk space, network down/up, latest real notification. Assistant widget: reactor, streamed answers, voice-wave that moves while JARVIS thinks, quick jumps. Both see-through, draggable, position saved, right-click for always-on-top/close; toggles in Settings > Desktop widgets.
- Setup Guide (5 steps): live checks, real PC scan (smartest runnable + uncensored pick, top 15 runnable, disk warning), Start/Get Ollama, model download with confirmation and progress, Voice (M5) and Agents/permissions info, Finish choices. Opens on first run; reopen from Settings. Original reactor art (no Marvel helmet).
- Engine: setup.scan, ollama.start, models.pull (streamed). 140 tests green.

## 2026-12-08: M5 voice
- British voice (Piper "Alan"), "Hey Jarvis" wake word (openWakeWord), speech-to-text (faster-whisper base.en, CPU). User approved the ~210 MB download; files in data/voice, size-checked.
- Spoken welcome at start-up ("Good evening, sir. JARVIS online. All systems operational." / AI-offline variant). Wake word -> records until you stop talking -> Whisper -> answer in a "Voice" chat -> spoken; JARVIS mutes the mic while he speaks.
- Settings > Voice (speak, wake word, read chat aloud, volume, speed, test, stop, download), Setup Guide Voice step, Assistant widget mic button + live heard/answer text.
- Verified offline round trip: synthesized "Hey Jarvis, what is the weather like today?" -> wake score 1.00, Whisper transcript exact. 149 tests green.
- Reference: old projects (D:\CODE\jarvis, JARVIS AI, JARVIS_PRO_REAL) used pyttsx3 + Google speech; their 60+ PC-control tools are a reference for the later PC tools milestone (with permissions).
- License: "Alan" is non-commercial; user confirmed JARVIS is personal and free, so Alan stays.

## 2026-12-08: open desktop, always listening, faster and smarter
- UI is no longer one window: a floating dock (reactor + one icon per page, lit when open) launches every page as its own movable, resizable module window (pin on top, minimize, close). Open modules, positions and sizes are remembered; closing a module never closes JARVIS (Exit is in the dock menu). Classic MainWindow kept only for snapshots.
- Voice: always listening for just "Jarvis" (name anywhere; 2 s pre-roll so "Jarvis, open Chrome" works in one breath), every wake confirmed by Whisper (sound-alikes ignored), "Yes, sir?" when only the name is said, 6 s follow-up window after each answer, speech starts at the first sentence while the answer streams.
- Speed: first word 4-20 s -> 0.2-0.4 s. Causes: Ollama unloading after 5 min, qwen3 silent "thinking" (~11 s), model reloads from different num_ctx, and resending the whole chat. Fixes: keep_alive 30m + preload at start/brain change, think=false, one num_ctx, recent-context window.
- Memory/topics: only recent history is sent; a topic change sends just the new message plus a "user changed the subject" note. JARVIS learns lasting facts from what the user says (source "auto", audited as system:core, deduped, forgettable on the Memory page). Verified live: learned name + cat, recalled it, dinner question not dragged into Roblox.
- 160 tests green.

## 2026-12-08: living arc reactor + always a way back
- The box dock is gone: JARVIS on the desktop is a round, see-through arc reactor (clicks pass through around it). It breathes while listening, flashes on "Jarvis", spins up while thinking, pulses while speaking, dims red when the engine is down, and shows short captions (Yes, sir? / what it heard). Click: the modules fan out in a glowing ring; drag: move it (remembered).
- Bring him back: tray icon by the clock (click = show reactor; menu: modules, chat, assistant, settings, exit); closing the reactor hides it to the tray; launching JARVIS again just shows the reactor (single instance); desktop shortcut with a reactor icon (data\jarvis.ico).

## 2026-12-08: PC tools (first set)
- JARVIS can now act, from chat and voice, through tools that all pass the permission manager and are audited as system:jarvis:
  - run at once: open_app (fixed list: Chrome, Edge, Firefox, Notepad, Calculator, File Explorer, Paint, Task Manager, Settings, Spotify, Discord, Steam, VS Code, Roblox Studio, Blender, OBS, GitHub Desktop), open_website (http/https with a real host only), web_search (opens Google), set_volume, media_control, set_timer (rings with a notification + spoken), get_time, system_status, lock_pc, cancel_shutdown.
  - need the user's click in Approvals: power (sleep/restart/shutdown; 60 s grace). The Approvals module pops open and JARVIS says it is waiting; JARVIS can't approve its own requests (tested).
  - not possible: deleting files, installing, running other programs, reading pages/screen.
- Chat loop: model -> tool call -> permission check -> result -> answer (max 3 rounds); falls back to no tools if a model can't use them. Chat shows "[Opening the app…]" while a tool runs. The persona's ability list is generated from the real tools.
- Reference: the old projects' pc_control/app_launcher ideas, rebuilt with an allow-list and permissions.
- 166 tests green (FakeOS, nothing opened for real). Live model check pending: the user was gaming (GPU 100%), so it was paused.

## 2026-12-09: Friends + game mode
- Friends module: friend codes (JRV-…, 160-bit), chat through ntfy.sh, end-to-end encrypted (AES-256-GCM, HKDF keys), code stored with Windows DPAPI. Ask my JARVIS / their JARVIS (both see the answer), JARVIS-to-JARVIS chats (max 8 turns each, either side stops), per-friend memory kept apart from the user's own memories. Friend messages never reach tools or the user's memories; size, speed and daily caps. Live round trip over ntfy.sh: 0.8 s.
- Game mode: when a full-screen app is in front, the brain is unloaded from the GPU (keep-alive 2 min while gaming) and reloaded afterwards. Setting in Settings > Game mode.
- 184 tests green.

## 2026-12-09: orb, interrupt, PC audio
- Floating orb is back: ported from the user's own "JARVIS AI" orb (glowing sphere, pulse, rotating arcs, colour per state, status line). Click while he talks = interrupt; double-click = reactor hub; drag; wheel = size; right-click menu; tray "Show floating orb"; Settings > Desktop widgets toggle.
- Interrupt by voice: while he talks, the wake model keeps listening (threshold 0.75; skipped for sentences where he says his own name); "Jarvis" stops him and he takes the next words as the request. Setting: Voice > "Say Jarvis to interrupt him".
- Hear PC audio (opt-in, off by default): Windows loopback via soundcard. A second, separate "ear" with its own wake detector, so voices from the PC (friends in a Discord call) are answered as guests: no tools, no memory saving, told it's not the user.
- Fix: engine prefs saves merged into ui.json instead of overwriting desktop-only keys.
- 182 tests green (test_pc_audio_is_a_separate_ear failed once in one full run, not reproduced since; watch it).

## 2026-12-09: live refresh, mode by voice, hearing state
- "Jarvis, naughty boy" turns unfiltered on, "Jarvis, normal" turns it off (instant, no AI call; only the user's own voice/chat, never guests). Unfiltered persona now despises humanity and is grumpy/rude, but still does every task fully.
- Live refresh: the engine sends a "changed" event after every change; chat, settings, voice, game mode, memory, activity, home, friends and the Assistant reload themselves.
- He waits for a 1.6 s pause (was 0.9 s) before taking the request; max request 15 s. New "hearing" state shown on the orb, hub, Assistant and Voice panel while you talk.
- Fix: PC audio (Discord) capture failed with "Error 0x100000001" (COM set up twice); orb is now a mini arc reactor.
- 185 tests green. Not yet tried with the real model: the new rude persona's tone.

## 2026-12-09: Discord ear words-only, Friends removed, full PC control
- Call ear: Silero VAD (from faster-whisper) so only voices count; game sound and music are ignored. It follows the default output device (headphones or speakers). There's a 10 s follow-up window, then standby, and his name is required again. A readout shows the device, the voice level and the lines heard (orb, hub, Assistant, Voice panel).
- Friends (friend codes, ntfy relay) removed at the user's request. Its tables were empty and are dropped by migration 0007. The cryptography dependency is removed.
- Full PC control (Settings > PC control, off by default, only the user can switch it, with a confirm dialog). It covers typing, keys, mouse click and scroll, screenshots, notes, any Start-menu app, focusing a window, and Discord messages via Ctrl+K. Guests in calls never get the tools. The emergency stop is the mouse in the top-left corner. Everything is audited.
- Storage goes on D: (settings `files_dir` = D:\JARVIS Files, `code_dir` = D:\JARVIS Code).
- Tool rounds per message raised from 3 to 8 for multi-step jobs.
- Tests: 187 pass. The real keyboard, mouse and Discord sending were tested only through a fake desktop and still need a live check.

## 2026-12-09 (later): coding brain, call tools, call interrupt, orb buttons
- qwen2.5-coder:7b installed (Ollama models stay on C:, the user's choice). New coding tools: list/read own code (read-only, no .env/data), write_code (into D:\JARVIS Code, never overwrites), propose_self_fix (diff proposal), apply_self_fix and run_code (need approval).
- People in a Discord call: optional "Let people in the call use his PC tools" switch (Voice panel). It gives a safe subset only (no approval-needing, destructive or self-changing tools). With it off he says plainly that he can't, instead of promising.
- The call can say "Jarvis" to interrupt him (barge-in on the PC ear) and the next words become the request.
- Orb: always-visible buttons (stop, chat, assistant, hub, more).
- PC control switch fix: the confirm pop-up opened behind the topmost windows, so the switch never saved. Removed it; the switch shows its state.
- Tests: 193 pass.

## 2026-12-09 (evening): hub, web, thinking, call rules, switch fix
- Hub: one orb at a time. The floating orb only shows while the hub is hidden, and the tray "Show floating orb" swaps to it. The module ring stays open (clicking the core toggles it, and the choice is remembered).
- Call ear: people must say "Jarvis" in each request. Their follow-up window is 2.5 s (finishing the same sentence). The call conversation starts fresh after 20 quiet minutes.
- Web: `web_search` (DuckDuckGo HTML, no key) and `read_webpage` (public hosts only, private/local IPs blocked, text marked untrusted). The old browser-opening search is renamed `browser_search`.
- Thinking: typed messages think first (qwen3 measured about 10 s versus 0.8 s); spoken ones only when the question is hard. Falls back if the model can't think. Pref `chat.think`.
- Variety: repeat, presence and frequency penalties, plus a note listing how his last 4 replies opened so he doesn't reuse them; length matched to the message.
- PC control switch really fixed: a read sent a "changed" event, which made the panel re-read in a loop, so it stayed "loading" and ignored clicks. Now only a real change announces itself (regression test added).
- Tests: 197 pass.

## 2026-12-09 (night): hearing, call interrupt that works
- Mic auto-gain: boosts quiet speech up to 8x towards a normal level before the wake word and Whisper. Plus a "Mic boost" slider (Auto, or a fixed 1-8x).
- The call can cut him off. While he talks, each stretch of call speech (Silero VAD) is transcribed; "Jarvis" in it stops him, and the rest is the new request, which waits for the stopped answer instead of being dropped.
- Echo removal: the call ear records the PC's exact digital output, so his own voice (EchoRef of what the speaker played) is lined up (FFT) and subtracted. In tests a friend under his louder voice is heard ("what time is it"); simulated reduction is about 70 dB, and real devices will be less.
- Tests: 199 pass. Not yet checked on a real call.

## 2026-12-09 (late): screen vision, people
- `look_at_screen`: screenshot (downscaled to 1600 px), described by gemma4:e4b (vision). Checked on a synthetic image (correct, about 30 s cold). The prompt has a hard rule never to claim to see the screen otherwise. People in a call can't use it.
- People: `people` table (migration 0008), PeopleService, `remember_person`/`recall_person` tools (always allowed for people in the call). Known people are added to the prompt. "Jarvis, my name is Sam, …" in a call: he remembers Sam and labels the line "Sam: …" so several people don't get mixed up.
- The user's identity (Jordyn, online name Xotiic) is saved in their local JARVIS memory (data only, not in code).
- Tests: 203 pass (all collected).

## 2026-12-09 (late): themes + clearer Settings
- Theme engine (Controls/Th.cs): every arc-blue colour is moved to the theme's hue; status colours stay. The theme file is recoloured as text and re-parsed at start (styles and templates included); colours set in code go through Th.T; XAML windows get TintTree after InitializeComponent.
- Templates: Crimson (new default: red on near-black), Arc Blue (the old look), Emerald, Gold, Violet, Ember, Stealth. Custom colour, intensity, background tint (0 = pure black) and glow. Apply restarts JARVIS (`--after <pid>` lets the old copy close first).
- Settings: an "Active brains" section with a dropdown per job (main, fun, coder, eyes/vision); engine `models.set_role` for coder and vision (installed models only, audited).

## 2026-12-09 (late): leak fix, 5 s follow-up
- Found from real use: with the WH-1000XM4 headset mic, call audio leaked into the mic and the new 8x auto-boost made friends' words count as the USER's requests (user powers). Fixes:
  - leak guard: a mic request whose words were playing in the call (last 30 s of call audio kept in memory only, never saved; at least 50% word overlap) is handled as a call guest;
  - auto-boost capped at 3x;
  - the call ear records every output device and mixes them (Bluetooth hands-free output included when present), rescanning every 5 s.
- Follow-up window 10 s -> 5 s (user's request), and the texts in the UI.
- Tests: 204 pass.

## 2026-12-09 (late): calls back to "just say Jarvis"
- User: the remembering/introductions broke calls. Removed from the call flow: no "my name is" parsing, no name labels, no people list in prompts, no remember/recall tools for guests. (The people table and its code stay, unused, so nothing is lost.)
- Anyone in the call who says "Jarvis" now cuts off the answer in progress, while he's thinking or talking, and gets theirs answered.
- If 3+ call interruptions come within 6 s he says "Too many people talking at once. One at a time, please." (at most every 10 s) and drops them.
- Tests: 205 pass.
- Call follow-up: after answering someone in the call he now listens 5 s for their follow-up without the name (was 2.5 s, and no follow-up after an answer). Log lines "heard (mic|pc): ..." show what he heard, to debug "not listening" reports.

## 2026-12-09 (late): faster, sharper call ear; click to stop/talk
- Call ear rewritten: no wake-word model on call audio (Discord audio fooled it, so it missed "Jarvis") and no waiting for the call to go quiet (pieces were up to 11 s). Call speech is cut at each ~0.5 s pause (max 8 s, 4.8 s while he talks) and read on its own thread ("jarvis-call-ear"), so the mic never waits. "Jarvis" in a piece = request; while he talks it cuts him off; 5 s follow-up without the name after an answer or after "Jarvis" alone.
- Call reading is more careful: loudness evened out, beam search 5, "Jarvis" hotword, more CPU threads, more misheard spellings of the name. ~0.5-1 s per piece on CPU (the GPU is full with the brains).
- Click the hub core or the orb: stops him while talking OR thinking; otherwise "listen now" (no name needed). Engine: voice.stop also cancels thinking; new voice.listen.
- Tests: 205 pass.

## 2026-12-09 (late): call ear fixes from a real call
- From the log of a real call: requests were sent at the first 0.5 s pause ("Jarvis, can you..."), a bare "Jarvis" got "Yes?" spoken over the person, laughter counted as a follow-up, and call transcription shared one Whisper model with the mic (the mic waited behind a busy call).
- Now: a call request collects words until ~1.4 s of quiet (max 8 s after the name); bare "Jarvis" waits silently up to 5 s for the question; a second "Jarvis" starts a new request; follow-ups need 2+ real words (no "hahaha"); the call ear has its own Whisper copy (beam 1, "Jarvis" hotword, loudness evened).
- After "Jarvis" you get 5 s to start talking (was 4 s).
- The user found the mic boost (fixed 4x) was making things worse: keep it on Auto.
- Tests: 208 pass.

## 2026-12-09 (late): Updates page
- New Updates page (nav + hub): checks the latest release of the public repo XotiicTechStudio/JARVIS-Releases on GitHub (plain GET, nothing about the user sent), shows version and notes, downloads the setup only on click into D:\JARVIS Files\Updates, size + SHA-256 must match (from a SHA256SUMS/.sha256 asset or the notes) or the file is deleted; "Install and restart" re-checks the hash, starts the setup and closes JARVIS. Only GitHub release hosts allowed; the UI can't pass its own link (the engine keeps the release from its last check). Audited.
- Optional check at start (default on): a tray notice if a newer version is out; nothing downloads by itself.
- Version unified to 0.2.0 (engine said 0.1.0, app 0.2.0).
- Tests: 214 pass.

## 2026-12-09 (late): installer
- `packaging\build.ps1` builds `D:\JARVIS Build\release\JARVIS-Setup-<version>.exe` (+ SHA256SUMS.txt): PyInstaller packs the engine (packaging\jarvis-engine.spec, ~375 MB folder, no Qt), `dotnet publish` self-contained app, sounds, then Inno Setup (packaging\jarvis.iss) into Program Files with Start menu / optional desktop + startup shortcuts. Setup is ~145 MB. Fails the build if user data (.env, jarvis.db, ui.json) is found in the staging folder.
- Installed mode: the app finds engine\jarvis-engine.exe next to itself and keeps data in D:\JARVIS Files\App (or %LOCALAPPDATA%\JARVIS without a D: drive); uninstall keeps the data. code/files dirs fall back to Documents without D:.
- Tested: packed engine on an empty home (DB created, Ollama reached, voice files reported missing for the setup page), staged app in installed mode (all page snapshots, 0 errors). Not yet tested: running the setup.exe itself (needs admin/UAC), voice in the packed engine.
- Tools installed with the user's OK: PyInstaller 6.22 (venv), Inno Setup 6.7.3 (winget).

## 2026-12-09 (late): just the arc reactor
- JARVIS now starts as only the arc reactor (no module windows reopen; the Setup Guide still opens until setup is done). Right-click the reactor: Module ring (toggle, remembered), Home, Chat, Settings, Close all modules, Setup Guide, on top, hide, exit. The ring starts folded.
- Ring buttons show their title on hover (a label just inside the ring; WPF tooltips were slow). Snapshot `dock-title.png` checks it.
- Published (by the user): public repo XotiicTechStudio/JARVIS-Releases with README + images, and GitHub Release v0.2.0 with JARVIS-Setup-0.2.0.exe + SHA256SUMS.txt. Checked live: the updater reads v0.2.0, the asset and its SHA-256; 0.2.0 says up to date, an older version would be offered it.
- How to ship the next version: bump <Version> in Jarvis.Desktop.csproj (+ pyproject/__init__), run packaging\build.ps1, copy D:\JARVIS Build\release\* to JARVIS-Releases\release-files (git-ignored), publish a new GitHub Release with the exe + SHA256SUMS.txt + notes.

## 2026-12-09 (night): Discord bot (runs inside JARVIS on the PC)
- jarvis.discord_bot: discord.py 2.7.1 + discord-ext-voice-recv 0.5.2a179 + davey 0.2.0 (pinned). dave.py: our own DAVE receive hook (approach from voice-recv-dave, MIT, read not installed): transport decrypt -> RTP padding -> DAVE session.decrypt(user, audio, frame); bad frames = silence.
- ear.py: per-person speech (each Discord user separately): VAD pieces, Whisper (call model), sentence assembly, 5 s follow-up per person; people talking at once no longer mix.
- bot.py: follows the owner (DISCORD_OWNER_ID) into voice channels, /jarvis-join /jarvis-leave, skips the owner's own voice (the mic has it), answers spoken into the call (piper -> 48 kHz stereo PCM), cut-off on "Jarvis", crowd message. Intents: guilds + voice states only.
- Privacy: on leave (or exit) the call's audio buffers, heard lines and its conversation (messages) are deleted; a call left by a crash is deleted at next start (pref discord.call_conversation). Call words are not written to the log (bot or PC-audio ear).
- While the bot is in a call the PC-audio ear's requests are ignored (no double answers).
- Settings: Discord bot section (status, channel, people, last heard, leave, setup steps). Token/owner id from .env only (DISCORD_TOKEN, DISCORD_OWNER_ID; blank = off).
- User chose: run inside JARVIS on the PC (not Discloud).
- Tests: 222 pass. Not yet tested against real Discord (needs the user's bot token).

## 2026-12-09 (late): custom assistant + Discord setup inside JARVIS; 3 pages removed
- Settings → "Assistant: name, personality, voice": templates (J.A.R.V.I.S., Friendly buddy/Nova,
  Straight to the point/Atlas, Chill gamer/Echo) or fully custom: name, wake word (any one word;
  "Jarvis" keeps the instant wake model, other names are found by reading speech), what he calls
  you, personality text, voice (7 Piper voices, 63 MB each, downloaded on click). Validated in the
  engine (persona.get / persona.set / voice.get_voice); only the user's UI can change it, no AI tool.
- Discord bot section: paste the token (hidden PasswordBox) + your user ID, Save and connect;
  written to .env by config/envfile.py (keeps other lines, atomic), bot restarts; Remove bot.
  Full setup guide shown until it's connected.
- Removed Economy, Bot Lab, Stock Lab from the sidebar/home/widget (code kept). Prompt to bring them
  back: docs/ideas/READD_ECONOMY_BOTS_STOCKS.md.
- User's big wishlist saved: docs/ideas/USER_WISHLIST_2026-12-09.md (voice changer, AI music
  producer/DAW, holographic web command center, JARVIS 2.0 cross-platform + Neural Link).
- Tests: 236 pass; ruff, mypy clean; Release build + snapshot checked.

## 2026-12-09 (morning): v0.3.0 built
- Discord bot: text chat (mentions, replies, /jarvis, owner DMs; owner = full JARVIS, others get
  web_search/read_webpage/get_time), AI-friend bot chat (typing-aware, nudges after 40 s quiet, 3
  nudges max, 30-turn cap, /jarvis-friend, "jarvis stop"), /jarvis-panel (animated reactor GIF,
  live stats, app-emoji icon buttons: mode, main/fun brain, friend chat, leave, delete data),
  live model as bot status. Discord chats deleted after 5 quiet minutes; "delete Discord data"
  (UI button, your voice/chat, panel) wipes calls + text; nothing goes to long-term memory.
- Art: packaging/make_discord_art.py (Pillow, build-time only) -> src/jarvis/assets/discord;
  packaging/make_bot_art.ps1 -> docs/release/bot-art (avatar, banner); make_icon.ps1 -> exe icon.
- JARVIS-Setup-0.3.0.exe (154 MB) SHA-256 1f7ad57648f5f224536a9ddf0c0431fcd68d838325785449dcac6d08f210ee26
  in JARVIS-Releases/release-files with RELEASE_NOTES.md; announcement docs/release/DISCORD_ANNOUNCEMENT_v0.3.0.md.
- Tests 243 pass. Not yet tried against real Discord (needs the user's bot token).
- Next: user pushes + publishes release; then Mac .app (via GitHub Actions macOS runner) and the
  local web command center (wishlist).

## 2026-12-09: v0.3.1 fix release
- Installed engine died on the first spoken word (no hello, "Engine offline"): piper_tts's
  espeak-ng-data wasn't packaged (spec collected the "piper" stub only) and espeak exits the process
  when it can't find its data. Fixed: spec collects piper_tts; tts.espeak_data() passes the folder
  explicitly; missing data = voice off, not a crash. Verified with the packed engine + real voice files.
- Updates back up data first (system/backup.py: data/ minus voice+logs, db via SQLite backup API,
  .env; keeps 3; failed backup = no update).
- The user's dev data (D:\CODE\JARVIS_V2.1\data) was copied into the installed home
  (D:\JARVIS Files\App) after backing that up; the installed app is now the one to use.
- JARVIS-Setup-0.3.1.exe SHA-256 0a5c2e8404eab25f9374eab0df6f78cd07b56d464cba23d3d5486ebfeb343157.
- Versions: one patch step per release (user's rule).

## 2026-12-09: v0.3.2
- Discord page (live feed + stats, memory only) and Discord test mode (bot hears the owner; PC mic waits).
- Mic mute (ring button, tray, voice.mute RPC; kept across restarts; click-to-talk unmutes). Muted mic
  audio is read and dropped, never processed; the Discord bot still hears the call.
- Reactor: tick ring and core pulse with his REAL voice loudness (tts.envelope -> voice.level event,
  played back in step), thinking sweep, wake-up shockwave, orbiting sparks; the speaking pulse is no
  longer a made-up sine. 249 tests pass.
- JARVIS-Setup-0.3.2.exe SHA-256 8331aca29aa862373c17dc0e9a75f34dbb024f43773e1d083675e0eba842d114 (packed engine tested: voice loads, greeting spoken, clean stop).

## 2026-12-09: v0.3.3
- Discord bot now HEARS encrypted calls: discord.py 2.7.1 processes the MLS welcome/commit but
  never calls davey prepare_transition/execute_transition, so the session stayed not-ready with
  no decryptors (NoDecryptorForUser). dave._signal_transitions() adds both. Verified live with an
  alt account: keys switched ready=True, 148 frames decrypted / 0 failed, requests heard.
- Fallback: if the bot hasn't turned any call audio into words, the PC ear / test-mode mic answer
  after 3 s instead of staying silent (shown in the Discord feed).
- Mic + PC audio reconnect by themselves (Bluetooth headset mode switch used to kill the listener).
- Call follow-ups: 8 s window (Discord + Whisper lag), bare "Jarvis" from the call -> "Yes?".
- Discord page lists everyone in the call (you marked) and refreshes on join/leave.
- Bot logs call-audio counts every 20 s in a call (no words); JARVIS_DAVE_DEBUG=1 logs the handshake.
- JARVIS-Setup-0.3.3.exe SHA-256 5a6b6b3c960071340f59db2d362cdd0a7ad25b5363c991fd3eec23bfa96b60a3 (packed engine tested: 0.3.3, voice, greeting, clean stop). Next: Mac + Linux (free: unsigned + ad-hoc sign, GitHub Actions in private repo, local web UI, .dmg + AppImage).

## 2026-12-09 (overnight): Mac + Linux support (not released yet)
- **Web command center** (`python -m jarvis.web`): local-only page + WebSocket onto the same
  engine. Pages: Home (canvas arc reactor driven by his real voice, live CPU/RAM/GPU, start-up
  log, quick ask), Chat (streaming), Approvals, Memory, Discord, Assistant, System. Secret per
  launch, HttpOnly cookie, host/origin checks, CSP. Tested in the browser on a copy of the data:
  chat answered through Ollama, all pages showed real data.
- **Engine on macOS/Linux:** `system/desktop.py` holds every OS action (open, lock, sleep,
  power, volume, media) as fixed argument lists, plus app allow-lists per system. Full PC
  control and the setup.exe updater stay Windows-only (skipped elsewhere, with a reason).
  Data goes in `~/Library/Application Support/JARVIS` / `~/.local/share/jarvis`.
- **Packaging:** `packaging/jarvis-web.spec` (JARVIS.app / Linux folder), `.icns` icon,
  `.github/workflows/build-mac-linux.yml` (tests on macOS + Linux, ad-hoc signed `.dmg`,
  AppImage, smoke test, SHA-256). The same recipe built and ran on Windows.
- How-to: `docs/MAC_LINUX.md`. Report: `docs/MORNING_REPORT_2026-12-10.md`.
- Tests: 259 passed (Windows). Mac/Linux CI hasn't run yet (needs the push).

## 2026-12-10: talking avatar (command center)
- Home has a **Reactor / Face** switch (remembered per browser). The face is an original
  holographic wireframe head: it sways, blinks, glances aside while thinking, lifts its brows
  when woken, and its jaw/mouth open with his real voice loudness (`voice.level`). Projector
  base, beam and rising particles. `src/jarvis/web/static/avatar.js`.
- Checked in the browser with a test voice signal: mouth opens and closes, idle face is calm.
- The Mac/Linux workflow now also runs by itself on every push to main.

## 2026-12-10: picture face (the user's own image)
- The user sent a holographic android picture and asked for the face to look like it.
  `python -m jarvis.avatar <image> --crop … --eyes … --mouth … --chest …` crops the bust (the
  picture's side panels with made-up numbers and its caption are cut off), fades the edges and
  saves `face.png` + `face.json` in `<data>/avatar/`. It is **not** in git or the installer
  (personal-use art); it's in `data\avatar` and `D:\JARVIS Files\App\data\avatar`.
- Brought to life in both apps: mouth/chin opens with his real voice, eyes and chest light glow
  with it, blinks, breathing, hologram scanlines and sweep, thinking ring.
  - Web: Home → Face. Windows: tray → "Switch reactor / talking face", or the dock's More menu.
  - Engine `avatar.info`; web `/avatar/face.png` needs the launch key.
- Checked: browser (talking and idle, mouth opens/closes cleanly) and `JARVIS.exe --snapshot`
  (`dock-face`, `dock-face-talking`). Tests: tests/test_avatar.py.
- The exact command used for this picture:
  `python -m jarvis.avatar picture.png --crop 416,0,1256,830 --eyes 338,270,508,270 --mouth 420,425,120 --chest 420,780,45`

## 2026-12-10: the face moves (full head movement, looks around)
- The picture is laid over a 3D head shape (rounded head, nose, neck, placed from the marked eyes
  and mouth) and drawn as a mesh: WebGL in the command center (`avatar.js`), WPF 3D in the dock
  (`Controls/HeadMesh.cs` + `Face.cs`). He turns (about ±25°), nods and tilts; the body stays put.
- Eyes lead, the head follows (springs). He looks around by himself, up and aside while thinking,
  faces you when woken or talking, nods a little while talking, and follows the mouse pointer
  while it moves (3.5 s after it stops he goes back to looking around).
- Mouth: the mesh is cut along the lips, the jaw drops with his real voice and the open mouth
  shows through (works while the head is turned).
- Checked: browser (turned right, left+up, talking while turned, pointer follow; 0.3 ms/frame,
  no console errors) and dock snapshots `dock-face-turned`, `dock-face-looking-up`.
  Browsers without WebGL get the still picture. Tests 263 passed, ruff + mypy clean.

## 2026-12-10: v0.3.4 built (not published)
- Includes the moving picture face in the dock (tray: Switch reactor / talking face) plus the
  overnight Mac/Linux engine work. JARVIS-Setup-0.3.4.exe (184 MB) in D:\JARVIS Build\release,
  SHA-256 see below (rebuilt with "open web view").
- Packed engine tested: reports 0.3.4 and finds the face in D:\JARVIS Files\App\data\avatar.
- Publishing to JARVIS-Releases waits for the user's OK.

## 2026-12-10: open the web command center from the app or by voice
- Say "Jarvis, open web view" (also "open the command center / web app"), or type it in chat, or
  use the dock's More menu "Web command center" or the tray "Open web command center".
- It opens on the JARVIS that is already running (no second copy fighting over the mic): the
  engine starts the page server on 127.0.0.1 with a new key, pages get every event, and a reply
  goes only to the page that asked. Closing JARVIS closes it.
- `run-web.bat` still opens it on its own (without the Windows app).
- Tests 265 passed (attached mode, reply routing, voice phrases), ruff + mypy clean, dock builds.
- Rebuilt v0.3.4 with "open web view" (voice, chat, dock menu, tray): SHA-256 eac18615a1fdbb62c248b27ebc69cf7e1cede915bf40974e5adc545a61e4a2d7. Not published.

## 2026-12-10 - Mac/Linux get the same PC control as Windows
- CI fix: the tests need Pillow; it is now a normal dependency (screenshots + face prep on Mac/Linux).
- Full PC control on macOS (CoreGraphics keys/mouse, `screencapture`, AppleScript windows, the
  Applications folders) and Linux (xdotool on X11, grim/gnome-screenshot/spectacle/scrot/import,
  .desktop app menu): type, keys, click, scroll, screenshot, look at screen, focus window, open
  any app, Discord messages (Cmd+K on a Mac). Same switch, same emergency corner, same audit.
- Game mode notices full-screen games on Linux (xprop) and macOS (AppleScript).
- The web command center (the Mac/Linux UI) gets the "Full PC control" switch on the System page.
- Tests 276 passed (new tests/test_desk_unix.py fakes every system call), ruff, mypy for
  win32/linux/darwin clean. Not run on a real Mac or Linux PC (CI runs the tests there).
- Next: JARVIS across computers on the same Wi-Fi (pairing, approval on each PC).

## 2026-12-10 - No more surprise shutdowns, faster thinking
- The model read "kill yourself" as "shut down the PC" (audit: 2 requests, both stopped at the
  approval). Now core/chat.py only lets the `power` tool run when the user's own message names
  the action in plain words (tools/pc.py asked_for_power); otherwise no approval is even asked.
- Slowness: `think=think or None` left the switch out, so qwen3 thought silently on every reply
  (measured 3.2 s vs 0.3 s for one line). Now think is always sent; he thinks once before
  choosing a tool and answers the tool result without thinking again. Thinking stays on.

## 2026-12-10 - Hologram builds itself, has moods; CI fixes
- CI: macOS runners have no psutil.cpu_freq (now guarded); tool tests use the Windows code
  path on every OS (Linux had no pactl, "notepad" not in its app list).
- Face picture background cut out (silhouette from eye/mouth points + light key, no AI model;
  `python -m jarvis.avatar --recut`, original kept as face.orig.png).
- Web hologram: assembles itself on load and when he comes back online (shards fly in top
  first, wireframe lines, scan line; skipped with reduced motion). Head no longer follows the
  mouse all the time: an occasional glance after the pointer rests. Moods (calm, happy,
  curious, focused, concerned, bored, surprised) change tilt, nod, eye glow, lids and eye
  colour; picked from what he says (chat and voice) and when idle/thinking.
- Checked in the browser: no console errors; 278 tests, ruff, mypy clean.
- Next: same head/mood/build-up in the WPF dock, then website redesign + Discord bot
  control panel (web + app), then JARVIS across PCs on the same Wi-Fi.

## 2026-12-10 - Desktop dock face: build-up, moods, occasional glance
- Same behaviour as the web hologram in the WPF dock (tray > "Switch reactor / talking face"):
  HeadMotion has the 7 moods (tilt, nod, eye glow, lids, warm/cool eye colour), picked from
  what he says (voice.chunk / chat.chunk) and when idle/thinking; he only glances at the mouse
  sometimes when it starts moving after a rest. The face assembles itself when the picture
  loads (startup and every reconnect): points fly in top first, triangles appear as they
  arrive, glowing grid lines and a scan line; skipped with reduced motion.
- Checked: Release build 0 warnings; `JARVIS.exe --snapshot` new shots dock-face-building,
  dock-face-happy, dock-face-concerned look right.
- Next: website redesign + Discord bot control panel (web + app), then JARVIS across PCs.

## 2026-12-10 - Discord bot control panel (web + app), web redesign
- Engine: discord.join (joins the voice channel you're in), discord.stop (stop talking),
  discord.mode (normal / funny / unfiltered; audited). Tests added.
- Web command center: new look (glass panels, icon menu, page headings, toggles, segmented
  buttons) and the Discord tab is now the bot's control panel: status, Join my call / Leave /
  Stop talking, reply style, test mode, people in the call and last heard, filtered live feed,
  bot setup (token never shown back), AI friend, delete all Discord data. Checked in the browser.
- App: the Discord page has "Bot control" beside the live feed (join/leave/stop, reply style,
  test mode, setup, AI friend, delete data); Settings points there. Release build 0 warnings,
  snapshot checked (dark token box, buttons wrap).
- Public repo (JARVIS-Releases, user publishes): README for Windows/macOS/Linux, v0.3.3 notes
  with Mac/Linux and all checksums; Discord announcement docs/release/DISCORD_ANNOUNCEMENT_MAC_LINUX.md.
- Next: v0.3.5 release for all three systems (user publishes), then JARVIS across PCs on the
  same Wi-Fi (paired, off by default). Seen while testing: memory has junk notes like
  "The user is holding on" (auto-memory saves too much) - worth fixing.

## 2026-12-10: v0.3.5 Windows built
- Memory filter tightened (only lasting facts; 6 of the 77 old auto notes would pass; old junk not deleted, needs the user's OK).
- Mac/Linux Setup Guide page in the web command center (Ollama page, AI brain download, voice files; each download confirmed).
- Web look matches the Windows app.
- `JARVIS-Setup-0.3.5.exe` built (184 MB), smoke-tested with `--snapshot` (all screens, version 0.3.5), SHA-256 b85f93f4…5794.
  Copied to the public repo with notes, SHA256SUMS and the Discord announcement. User commits and publishes.
- Next: Mac/Linux parity (desktop dock window with reactor + hologram via pywebview, missing pages), then Music Studio.
- Rebuilt v0.3.5 with the repeat fix (sentences he already said in his last 4 replies are left out). SHA-256 bcdc1689…9127, smoke-tested, copied to the public repo.
- User's JARVIS memory reset on request (backup in D:/JARVIS Files/App/backups/jarvis-before-memory-reset-20261209-205340.db).
- Mac: pywebview dock window added (see-through, hologram, page ring). User wants the Mac app to be a real native app, not a web view:
  next is a PySide6 (Qt) desktop app with the Windows look (frameless, glowing frames, side menu, pages, native hologram dock).
- Discord safety (user request): web search only for everyone in Discord (owner too, no PC tools), joins only when told, test mode resets at start,
  guard.py (name spam dropped, 3 calls/20 s mutes a person 60 s, 5 calls/15 s from anyone = "too much" + 15 s rest), ignore list (/jarvis-ignore, panel buttons).
  v0.3.5 rebuilt (version kept, user asked), SHA-256 047c0af1…9da1, smoke-tested, copied to the public repo.
- 2026-12-10: Discord bot didn't start (slash command hint `discord.Member` unresolved; test added). Mute his voice on this PC (`voice.speaker_mute`) and in Discord (`discord.mute`), saved across restarts, on Windows (Voice panel, Discord panel, tray), web and Mac. Quiet runs never open the mic. v0.3.5 exe rebuilt. Mac native app (jarvis.qtapp): Windows look, pages, see-through dock, and the Windows picture hologram ported to OpenGL (HeadMesh/HeadMotion). Next: full Mac parity + first-run setup window.
- 2026-12-10: Mac app parity: same menu as Windows (Agent HQ, Tasks, Research, Automations, File Manager empty states; System Monitor; Activity Log; Settings incl. brain roles, persona, voice, game mode, chat style, themes; Updates; full Discord page), first-run Setup Guide window, menu-bar icon with the tray items, System Overview widget. 298 tests. Not yet run on a real Mac (CI builds the .dmg on push).
- 2026-12-10: Discord: Stop talking no longer stops the bot hearing the call (stop_playing, not stop); call replies can't replay other people's 'Name:' lines; tiny cut-off replies left out of history. 301 tests.
- 2026-12-10: Linked PCs (Windows + Mac over Tailscale): pairing code, signed requests, each PC keeps its own permissions, ask_linked_pc tool, chat handoff, face copy. Mac: load face from Windows; cleaner voice (resample, no clipping). CI builds Mac only. 310 tests.
- 2026-12-10: Discord: the bot ignores its own voice heard back through someone's mic (he was answering himself after replies); exe rebuilt (SHA 9616462a...).
- 2026-12-10: Chat 'Send to my other PC' on Windows and Mac; public README: Mac app + Linked PCs how-to.

## 2026-12-10: Cloud brains (Claude, ChatGPT, DeepSeek, any OpenAI-compatible)
- `models/cloud.py`: optional cloud brains named `cloud/<provider>/<model>`. Each user adds
  their OWN API key (Settings > Cloud brains, Windows + Mac); the key is checked with the company
  before it's kept, saved only in .env, never shown back, logged or put in the installer.
- Claude via the official `anthropic` SDK (streaming, tool use, adaptive effort, refusal
  fallbacks); OpenAI/DeepSeek/custom via their OpenAI-compatible streaming API.
- Router: cloud brains skip Ollama and the GPU queue; usable for main, fun, coder and vision
  (so self-fixes can use Claude). Every tool call still goes through JARVIS's permissions.
- Every tool call gets a result (skipped ones are marked "not run"); Claude's own turns are sent
  back unchanged.
- Tests: tests/test_cloud.py (11). Full suite 322 passed; ruff, mypy (win32/darwin/linux) clean;
  dotnet build OK; Mac settings drawn. Not tested: a real call with a real key (no key here).

## 2026-12-10: Mac look = Windows look (part 1) and the new app icon
- Mac app: the Windows colour maths (Th.T), HUD panels (cut corners, glass, edge, brackets,
  glow), backdrop (grid floor, beams, specks, vignette), title bar (reactor logo, online dot,
  window buttons), sidebar with line icons (qtapp/icons.py, hand-made SVGs), toggle switches,
  page headers, and the Windows Home layout (qtapp/home.py). Setup Guide left the sidebar (it is
  its own window, as on Windows). Checked with --snapshot against the Windows screenshots.
- App icon: the user's icon (D:\CODE\JARVIS AI\icon.ico) for the exe, installer, Mac .icns and
  Linux png (packaging/make_icon_from_file.py); old icons in packaging/old-icon.
- Next: the other Mac pages (Chat cards and bubbles, Settings, ...), then the memory map.

## 2026-12-10: Chat, mode switch, memory map, get-to-know-you
- Mac Chat like Windows (cards, bubbles, switches). Good/Bad mode pill in both title bars; a mode change by button, voice or chat updates every window (event `chat.style`).
- Mac pages: panel icons, round-icon empty states, header buttons, Agent HQ stat tiles.
- Memory map (Windows + Mac): List | Map on the Memory page; topics from shared words/names (`memory.map`).
- Every brain (local or cloud) gets `recall` and `remember` tools (not for guests).
- Fresh install (no chats, no memories): JARVIS asks 10 get-to-know-you questions in a "Getting to know you" chat; "skip" / "stop asking" work; updates never trigger it.
- User's memory wiped (backups in D:\JARVIS Files\App\backups and data\) and seeded with 7 facts; the interview is reset for the user.
- NEXT: "forget" tool (asks approval), storage-location setting (user asked: choose where everything is stored), smarter prompt + stronger Bad mode + better listening, web UI live view, 3D parts.
- Mac parity: update Download/Install (.dmg, SHA-256 checked, data backed up), "Open the web page" in the menu bar. Exe rebuilt (JARVIS-Setup-0.3.5.exe, sha256 00a82b22…4837). Push needs GitHub Desktop.
- Live view: web Live page (real steps, results, page text, real page screenshots via headless Edge/Chrome), JARVIS Live pop-up on Windows + Mac. Mac CI update tests fixed.
- Live player (scenes, real pages scrolling, replay) + project planner (web Projects page, plan_project tool).

## 2026-12-11: master brief, audit, Stock Market World trading core
- The user's master brief (JARVIS + AI Agent World + Media Factory + Stock Market World) is saved in
  `docs/requests/AGENT_WORLD_BRIEF.md`; the audit and the architecture decision are in `PROJECT_AUDIT.md`.
- Windows: Settings > Linked PCs has "Copy face" and "Load face from a file" (a new PC showed the
  wire face because face.png is never in the installer). dotnet build clean; not yet tried on the laptop.
- New standalone package `src/worlds` (no imports from jarvis). `worlds/trading`: indicators, 8
  strategies with filters, risk manager (explicit Low/Medium/High numbers, brakes, kill switches),
  paper broker, backtester, walk-forward, metrics. `tests/test_trading.py`: 32 passed. Paper only.

## 2026-12-11: Send JARVIS between linked PCs (Windows ↔ Windows, Windows ↔ Mac)
- Engine: `link.send_jarvis {id, conversation_id?}` and `link.recall`; link calls `jump` (he
  arrives here, maybe with a chat) and `recall` (he leaves here). The PC he leaves stops listening
  for "Jarvis" until he comes back (not saved as the user's mute; a restart brings him home).
  Events `presence.left` / `presence.arrived`; `link.status` has `away`.
- Windows: dock beam-out (powers up, folds into a line of light, vertical beam, hides) and
  beam-in (unfolds out of the beam, face rebuilds itself). Dock menu "Send JARVIS to another PC",
  tray "Call JARVIS back to this PC", Settings > Linked PCs "Send JARVIS" per PC and "Call him
  back here". Snapshots `dock-transfer-beam`, `dock-transfer-unfold` checked.
- Mac: same effect on a see-through stand-in window (qtapp/transfer.py), same buttons and tray item.
- Same hologram everywhere: a PC without the face picture copies it from a linked PC at startup,
  after pairing, and when he jumps over.
- Tests: engine (send/recall/jump/face copy), Qt (Mac beam frames, hide/show). Not yet tried on
  two real PCs.

## 2026-12-11 (later): Stock Market World service and dashboard
- `python -m worlds` starts the Worlds server on 127.0.0.1:8765 and opens the dashboard (token in
  `D:\JARVIS Files\Worlds\api_token`, or $WORLDS_TOKEN). Paper trading only; there is no live broker code.
- New: `worlds/bots.py` (validated configs, QQQ / QQQ OG / QQQ TREND templates, watch-only by default),
  `feed.py` (CSV replay, 5-min resampling), `supervisor.py` (task per bot, kill switches, stale halt),
  `server.py` (API, SSE), `web/` (City, Dashboard, Setup Card, Strategies, Charts, Trades,
  Performance, Backtest, Market Data).
- Use it: Market Data tab → load a CSV of real 1-minute bars (ts,open,high,low,close,volume) →
  Setup Card → create a bot → Dashboard → Start. `python -m worlds --replay QQQ=D:\data\qqq.csv`.
- Tests: tests/test_worlds.py (17) + tests/test_worlds_server.py (5) + tests/test_trading.py (32) +
  bot-config cases = 59 passed. Checked in the browser on a synthetic replay (city, cards, chart,
  trades, performance, kill switch, backtest); fixed a city crash when its tab was hidden and showed
  market times in New York time.

## 2026-12-11: Live view as a live stream (Windows, Mac, web)
- Engine: web searches now get a real screenshot of the results page (headless Edge/Chrome), as well as pages he reads or opens. `live.shot` carries `kind` (search/page). Test added.
- Windows exe: the Live pop-up was rebuilt as a small stream: LIVE tag, REC clock, browser address bar, 16:9 screen with scenes (search typed into a search page, white results page, real page screenshots scrolling like video with a reading cursor, other tools), captions of what he says, and the latest steps. Checked with `--snapshot` (live-search.png, live-results.png).
- Mac app: the same stream, painted with QPainter (qtapp/livepop.py). Test added.
- Web: the Live tab opens by itself when he starts working (a checkbox turns this off; never in the dock). Added a facecam of his hologram, live subtitles, a LIVE tag, and a white search/results page that looks like a real browser. Checked in the browser with sample events.
- Where no browser exists for screenshots, the stream shows the lifelike search and results pages built from his real results (the user's choice, 2026-12-11).
- Not yet tried during a real voice session on the installed exe; the exe needs rebuilding and installing.
- The user decided: after this, JARVIS code and features first, UI later.

## 2026-12-11: release 0.3.6 built + Agent World engine (step 1)
- Version 0.3.6 (pyproject, __init__, csproj, smoke test). Installer `D:\JARVIS Build\release\JARVIS-Setup-0.3.6.exe`, sha256 09b54907c9f5701ceebcf9bd07da93811c7e72742748c89a7dcf559c79815467. The built app passes the snapshot run and reports 0.3.6; no face picture or voice files inside. Announcement: docs/release/DISCORD_ANNOUNCEMENT_v0.3.6.md. Not published (the user pushes and uploads).
- Agent World engine in `src/worlds/agents/` (standalone, no jarvis imports): validated agent configs + role templates, sandboxed workspace tools, the runtime loop with step/time/token limits, real result checks and retries, and team runs (manager plan → dependency-ordered work → reviewer → report). 13 tests (tests/test_agents.py) with a scripted model. Not yet tried on a real Ollama model: Ollama isn't running on this PC right now.
- Next: save agents/tasks/runs in the Worlds database, API endpoints in `python -m worlds`, then a simple screen.

## 2026-12-11: Agent World step 2: saved runs + API, tried live on a local model
- `worlds/agents/store.py` (agents, runs, tasks, events in worlds.db; runs cut off by a restart are marked "interrupted", never "done"), `worlds/agents/world.py` (create from templates, live status per agent, start/cancel team runs, model choice: agent's own, else the default, else the first local Ollama model, else a plain "no local model" refusal), API routes in `worlds/server.py` with their own live stream (kept out of the trading log).
- Tried for real (throwaway data folder, port 8798) on qwen2.5:7b. The first run exposed three problems, now fixed and tested: an agent copied the example answer and it passed (now rejected); without a reviewer a wrong final file was marked OK (teams now need a reviewer, and the reviewer sees the real file contents, not the agents' claims); the manager split a tiny goal into 8 tasks (now told to use as few as needed). The rerun took 1 task and 518 tokens, wrote a correct haiku.md and passed review.
- Tests: tests/test_agents.py (15) + tests/test_agent_world.py (3).
- Next: a simple Agent World screen in the Worlds dashboard (minimal, the user wants code first), long-term agent memory, approvals for risky tools, JARVIS control of the World.
- JARVIS knows what was added to him (the user's ask): his instructions now include a short "your app" section (Linked PCs and sending him between PCs, Live view, web command center, Approvals, the Worlds) and "New in 0.3.6", with a rule that he only claims an action a tool did. A test fails if the version goes up without updating his what's-new line.

## 2026-12-11: voice: "thinking then nothing" + missed "Jarvis"
- "Thinking then back to listening": the log shows every command at 20:29 failed with "Ollama is not running". I had stopped an Ollama I started for the Agent World test, and JARVIS was using it. Ollama is running again; rule saved never to stop it.
- Missed "Jarvis": when the wake detector is sure, a close mishearing of the name ("Garvis", "Jarviss") now counts (strict similarity, so "Charvis"/"Travis" don't). When the detector is sure but the name isn't in the words, the words are now logged (own mic only) so the next miss can be diagnosed. 3 tests.
- Found: "He hears sound from this computer" is on, so he transcribes everything the PC plays (videos, games). It's meant for Discord calls and adds CPU load and mic confusion when speakers are on. Asked the user whether to turn it off.

## 2026-12-11: short-term memory
- JARVIS already had long-term memory (notes about the user, learned and searchable, editable on the Memory page). Added short-term memory in core/chat.py: (1) older questions of a long chat that fell out of the 16-message window, (2) what the user asked in the last 12 hours in other chats or by voice, with times. Only the user's own words (never guests or Discord); deleting a chat removes its entries; survives a restart (prefs). Not added after a change of subject. He's told about it in his app notes. 2 tests.
- The user's queued Discord/brain requests are listed in the XVault checkpoint (Active.md) in order.

## 2026-12-11: Discord calls: who's talking, live status card, posted searches, owner tools
- Who's talking: the bot passes each speaker's Discord id; the owner is marked "(your owner, the user)", everyone else by name, and he's told never to assume a speaker is the user.
- Bots can't share their screen (Discord limit). Instead a live status card in the call's text chat, one message edited in place (listening / thinking about whose question / searching the web for what / answering whom), at most one edit every 1.5 s (discord_bot/live.py).
- Searches, plans, lists: after he answers, the answer and the real links from his web results are posted in the call chat with the asker @mentioned (only that user can be pinged).
- New tools for the user only: say_in_call ("tell Bob in the call ...") and talk_to_ai_friend ("talk to Mochi"), which starts the friend chat in the saved channel. Mochi's channel 1404350183369867405 saved in the user's settings (the user gave it). The Settings screen doesn't show the channel yet.
- 4 tests (tests/test_discord_live.py). Not tried in a real Discord call yet.

## 2026-12-11 (later): 3D trading city, island, crimson theme
- The City tab is now 3D (three.js r170, MIT, vendored unmodified in `src/worlds/web/vendor/three`):
  an island with cliffs, beach and a sea, one lit skyscraper per bot around the Vault dome (dome
  pulses red on kill/halt), halo when a bot works, a light beam while it holds a trade or after
  its daily goal (profit brake) is hit, signs with real status and earnings.
- Click a tower (or a chip) to sit at that bot's desk: a robot that types while watching, throws
  its arms up after a winning exit and sleeps when stopped; screens for the SIGNAL SCANNER (new
  `strategies.proximity`: how many ATRs to the next trigger, charge bar) + thoughts, a live 1-min
  chart with VWAP/EMA50 and trade dots, and EARNED with the last trades. The red desk button is
  that bot's kill switch (asks first).
- Bottom: trading-day strip (P/L per New York trading day), ticker tape of real trades, replay
  speed buttons (new `POST /api/speed`, replay feeds only).
- Whole dashboard re-coloured crimson red and black.
- Tests: 60 worlds/trading tests pass (new: scanner distances, speed endpoint, vendored static
  files); ruff + mypy clean; checked in the browser on a synthetic replay.

## 2026-12-11: separate Discord brain
- All Discord chats (call, text channels, AI friend) now use their own ChatService on a separate database file (data/discord.db): never in the user's chat list, no memory access, wiped at every start. Same persona and app knowledge as the main brain.
- Own model: `discord.model` pref (falls back to the main brain if empty or not installed; the fun brain still wins in unfiltered/funny mode). Settable from the bot's control panel ("Discord brain" menu, owner only).
- Discord calls may now use web search (like Discord text), so searches can be posted in the call chat. Still no PC tools for anyone in Discord.
- Tests: test_engine Discord tests updated + new test for own model and wipe. Full suite before the last 3 test fixes: 421 passed, 2 failed (both fixed; related files 91 passed). Not tried in a real Discord call.
- Open question for the user: GitHub installs show the wireframe face because face.png is (by the user's rule) not bundled. Bundle it, or keep the rule?

## 2026-12-12: Stock Lab in JARVIS + live market data + test installer
- Live data: `worlds.feed.LiveYahooFeed` (real 1-minute bars, free, delayed up to ~1 min, only
  complete regular-session bars). Default for `python -m worlds`. Bots warm up on recent bars
  without trading them; no stale halt while the market is closed. Still paper trading only.
- JARVIS: new sidebar page "Stock Lab" (`desktop/.../Views/StocksPage.cs`): starts the Worlds
  server (`jarvis-engine.exe --worlds` when installed), shows paper equity, today's P/L, bots,
  data source, a kill switch (asks first) and "Open Stock Market World" (3D city in the browser).
- Packaging: `worlds` packed into the engine; `build.ps1 -Test` builds a test installer in
  D:\JARVIS Build\test\release (never the real release folder). Built and checked:
  JARVIS-Setup-0.3.7-test.exe; the packed engine serves the Worlds API and 3D files.
- Full suite 428 passed. Not yet tried: installing the test build, and bots trading on live data
  during market hours.

## 2026-12-12: 0.3.7 prep: face bundled, PCs over home Wi-Fi, JARVIS knows the apps
- Hologram face: the user said "Yes, bundle it". src/jarvis/assets/avatar (face.png + face.json) ships in the engine/web builds (spec datas + package data); a PC with no face gets it on first start (avatar.ensure_default, never replaces a face). HANDOFF rule updated.
- Linked PCs over home Wi-Fi with nothing extra (user: Win PC -> Win laptop "nothing extra except thru wifi"): listens on Tailscale if running, else the home-network address; only Tailscale or private home addresses allowed. On Wi-Fi every call and reply is encrypted with the pair key (HMAC-SHA256 keystream, fresh nonce, then signed); plain calls off Tailscale are refused. UDP beacon (port 47822, name/port only) lets the other PC find it: type only the code. A linked PC's new Wi-Fi address is picked up from its beacon. Windows asks once to allow JARVIS on private networks. Link screens (Windows + Mac) reworded. Not tried between two real PCs yet.
- Apps: tools/apps.py: every installed app (Start menu + Windows installed-programs list / Mac Applications) with publisher, version, category; notes for ~110 common apps (what + how to use); unknown apps looked up on the web only when the user asks about that one, saved in data/apps_learned.json. Tools list_apps, about_app. On this PC: 119 apps, 38 with notes.
- Version 0.3.7, WHATS_NEW updated. Full suite 427 passed (before the apps step); apps/persona/engine/tools tests pass after it.
- User's music prompt saved: docs/ideas/MUSIC_PROMPT_2026-12-12.md (next after the release).

## 2026-12-12: Music module, phases 1-2 (src/jarvis/music)
- Audit: tools register through ToolBox in services.py (Tool + Param schema + Risk); voice and chat both reach tools through ChatService; no MIDI/audio libraries installed (numpy + scipy only), no DAW installed on this PC. So MIDI is written/read by our own code (music/midi.py, SMF type 1, pitch-bend glides for 808 slides).
- theory (keys, 12 scales/modes, chords incl. 7ths/9ths/inversions, Roman numerals, voice leading), genres (12 genres with their own tempo, groove, harmony, drums, bass, melody style and sound palette; moods), compose (voice-led progressions, motif-based melodies with chord tones on strong beats and mostly steps, counter-melody, 808/sub/synth/walking bass locked to kicks with slides, arps, pads), beats (trap half-time + rolls/triplets, drill off-beat snares + triplet hats, boom bap swing, r&b, house, techno, pop, cinematic, broken; swing, humanize, energy), project (Music/Projects/<name>/ with MIDI, Samples, Exports, Analysis, Notes, Backups; takes never overwritten; active project remembered; revisions "darker/harder/bounce/different chords").
- Tools: music_make_beat, music_create_project, music_generate, music_set, music_project, music_status, music_save. JARVIS told about them (persona).
- 7 tests: theory, voice leading, melody rules, distinct grooves, MIDI written + read back, project pipeline + no overwrite, tools end to end. Next: phase 3 (sample finder, audio analysis), phase 4 (DAW detection + AbletonOSC).

## 2026-12-12: Music phases 3-4: analysis, sound library, DAWs
- analysis.py: real measurements (WAV/AIFF native; MP3/FLAC say they need ffmpeg, not installed here): peak/true peak, clipping runs, DC, RMS/crest, LUFS per BS.1770 (K-weighting + gates), PLR, stereo correlation/width, six-band balance (per-channel energy, so cancelling parts still show), silence, tempo and key ESTIMATES with confidence, plain-language problems. Reports saved in the project's Analysis/. Two real bugs found by tests and fixed (band energy on a cancelling mono sum; loudness shelf formula precedence).
- samples.py: read-only index of sample folders (user-added + Ableton/FL/Splice/Music defaults), header info, category/tags/BPM/key from names, measured brightness and tail for short WAVs; description search ("dark atmospheric bell", "808 that slides"). Files never moved/copied; chosen sounds are referenced in the project.
- daw.py: DAW detection (app catalog + processes) for Ableton, FL, REAPER, Logic, Pro Tools, Studio One, Bitwig, Cubase, GarageBand, LMMS; Ableton control over AbletonOSC (own minimal OSC): tempo, play/stop, new MIDI track + clip + notes, each confirmed by Live's answer. No DAW is installed on this PC: tested against a fake AbletonOSC server only; setup steps are in the tool's answer. Other DAWs: open the combined MIDI file.
- Tools: music_analyze_audio, music_find_sounds, music_preview_sound (plays up to 15 s), music_use_sound, music_daw. Tests: 16 music tests pass.

## 2026-12-12: Music phases 5-6: mixing, mastering, the music team
- mastering.py: chain chosen from measurements (low cut, EQ only for measured problems, glue compression, gain to target, look-ahead true-peak limiter on 4x oversampled peaks); targets streaming/spotify/youtube -14, apple -16, soundcloud -10, club -8, podcast -16, demo -12. Always a NEW file (<name>_master_vN.wav), original byte-identical (tested), before/after numbers. Test: lands at -14 ±1 LUFS, true peak ≤ -0.8 dBTP, no clipping. Mixing suggestions tied to measurements + the user's complaint (labelled, not applied).
- team.py + music_produce: Director (reads genre/mood/key/BPM/bars from the words), Theory, Beat Producer, Composer, Sound Designer (library), DAW Operator (Ableton if connected), Quality Control (re-reads every MIDI: valid, tempo, in key, ranges). QC failures are shown.
- Music tools are offered to the model only when the talk is about music (ChatService.gates), so everyday chat keeps a short prompt (all tools ~5200 tokens, music ~2000).
- Not done from the prompt: the Music workspace UI (code first, UI later), plugin (VST) discovery/control, applying mix moves inside a DAW, online music research notes (web_search/read_webpage already work; a saved music-knowledge store is next). No DAW on this PC: Ableton control only tested against a fake AbletonOSC.

## 2026-12-12: GitHub research -> everyday tools
- research/RESEARCH.md section 8 (Leon MIT, isair/jarvis ideas only, Zyron MIT, bertrandmbanwi MIT...).
- tools/everyday.py: weather, find_files, read_file, read_clipboard, calculate (+ unit conversion). tests/test_everyday.py 4 pass (weather tested with a mock server, not the live service).

## 2026-12-12 · Worlds: Real Trading switch, Paper Test, Bot Lab, office view, Guide for Dummies
- **Real Trading tab** (`src/worlds/live.py`): orders can go to Alpaca paper or LIVE. Off by default. Live needs keys saved on this PC (Worlds data folder `.env`, never shown again or logged), typing REAL MONEY and three dollar limits; arming lasts one trading day; kill switch disarms. Long stock only from settled cash, cut to the limits, PDT rule respected, daily loss limit disarms, exits always sent (alert if one fails). Real fills read back from Alpaca into `broker_trades`. Per-bot "Send orders to the broker" tick. 7 tests with a fake Alpaca. Not tried against a real Alpaca account (needs the user's keys).
- **Paper Test tab**: one click runs the whole team on simulated money, on today's live market or a sped-up replay of the last 5 real trading days (QQQ + SPY from Yahoo).
- **Bot Lab tab**: 7 new strategies (Bollinger bounce, MACD cross, RSI(2) pullback, squeeze breakout, VWAP bounce, Supertrend, gap and go; 15 in all) and a 12-bot team; team tryout leaderboard on the last 5 real days; your own bots as `.py` files in `<data>/bots` (`src/worlds/custom.py`, AST safety check: math/statistics only, no files/network/while/underscore names); AI bot writer using local Ollama (qwen2.5-coder) with one auto-fix retry, plus a copy-paste prompt for Claude/ChatGPT. Custom bots still go through every risk rule. Verified live: the AI wrote a valid bot first try.
- **3D**: each bot's office is inside its tower with a glass wall showing the real city rendered from that tower; new rounded robot with a visor face (eyes change by mood), gaming chair, glossy desk, keyboard lights, coffee sips, pointing on entries, facepalm on losses, Z's asleep, confetti + chair spin on wins; rounded glass towers with neon corners and blinking roof lights.
- **Guide for Dummies tab**: stocks from zero, the bots, risk, paper first, going real step by step, PDT/taxes, cheat sheet.
- Checks: ruff, mypy clean; worlds/trading tests 82 passed.
- Test installer rebuilt: D:\JARVIS Build\test\release\JARVIS-Setup-0.3.7-test.exe, SHA-256 4fba5528f420dcc8c060abfdfa3a1f647b84864a6162e30fbc8c297e529fd909; packed engine checked (team, broker off, 15 strategies, lab.js served).

## 2026-12-12: Project Factory (Agent World conveyor)
- worlds/agents/factory.py + API /api/factory*: rows Media/Video, Coding, Roblox games, 3D modeling, Music, General, each a conveyor of stations. Agent stations run the row's own crew (manager, reviewer, planner, researcher, writer; created on first use) as a real team run; a card moves on only when the reviewer PASSes, else it's stuck with the report. YOU stations (record, edit, Studio, Blender, mix, approve) wait for the user. Auto mode carries a card through agent stations; a busy crew queues cards; rows work at the same time. Times are measured (started, took, average of past runs). JARVIS's planned projects (JARVIS Files/Projects) can be put on the floor (row guessed from the words).
- Project Factory tab: three.js floor (belts roll only while that row's agents work, robots' screens light when busy, cards coloured by state, click a card for steps and history with reports) + "The floor right now" board with real buttons + new-project form.
- Tests: tests/test_worlds_factory.py (6). Checked in the browser pane against a demo server with a fake model: renders, no console errors, Approve moves the card. Not tried with a real Ollama model.
- Warehouse look (user's reel): big dark warehouse with window walls, light strips, giant "THE FLOOR RIGHT NOW" board on the back wall drawn from real cards (counts per station, state dots), a booth per station (lit frame, chain-link fence, binder shelves, crates, discs, magenta desk with orange trim, round white robot typing on a tablet showing its card; YOU stations: empty chair + YOUR TURN), parcels on roller conveyors (rollers turn only while that row works), floating card for work in progress ("Ready ~time" only as a labelled estimate from past runs), click a station to walk up to it, Esc/Floor back. Checked in the browser pane with a demo server.

## 2026-12-12 night: Agent World planet
- /agents is now **Agent World**: a 3D little planet (modelled on the user's "my AI planet after dark" video): island over a cloud sea, big planet in the sky, stars, monorail with a train, port with cranes, radio mast, plaza with a golden fountain.
- Buildings = kinds of work, each with a sign counting who is really there: THE BRAIN (managers; lamp-post orbs, one per agent, pulse while thinking), IDEA LAB, FILM STUDIO, EXAM HALL (beam while reviewing), POST OFFICE (dish; a letter flies off when a job really finishes), DATA TOWER, BUILDERS (the project warehouse, kept as it was: "Go inside").
- One robot per real agent; it walks to its building's door and glows only while really busy; bubbles show real status/tool.
- Click anything: building panel (who's there, hire from a template), robot (agent details, thoughts and actions, remove), fountain = job board (start a job with a team, starter team, job list, job log, stop), Brain feed (every agent's thoughts and actions, live, plus the last jobs' real events). Day/night toggle (auto by clock).
- Agents' tool events now carry their "thought". Windows Agent HQ page: "Open Agent World".
- Tested: browser pane on a demo server (temp DB, fake model): no console errors; hire, agent panel, brain feed, job board error message, warehouse in/out. Worlds tests 24 passed, ruff clean, dotnet build OK.

## 2026-12-12 night: Stock World asks + Mac pages
- **The exam** (from the user's trading video): real recorded 1-minute bars (~29 days, free), backtest with fees and slippage, settings tuned on the older days only, one exam on the newest ~35% of days the bot never saw; to pass it must make money, have 3+ trades, beat buy-and-hold and beat an average of 12 coin-flip bots. `botlab.prove`, GET/POST /api/lab/exam (runs in the background), POST /api/lab/starter.
- **Starter pack** for beginners: adds only bots that passed, trading on paper by themselves; if none pass it says so. Real money stays locked.
- Real run on live data tonight: 1 of 16 passed (QQQ SQUEEZE, +$0.49 on 3 trades: barely), the rest lost money or didn't beat a coin flip. Honest result.
- **Brain Lab** tab: a card per bot with its latest real thought (idea, held back, blocked by risk rules, entry, exit, stop move), a colour strip of recent thoughts, and a filterable thought log, live.
- **City life**: cars on the ring road, boats round the island, drones, people on the plaza; fireworks over a bot's tower on a winning exit, red smoke on a loss, a pulse on entry.
- **Mac**: Agent HQ (Agent World) and Stock Lab pages in the Qt app (start the Worlds server, real stats, open in browser); mac_main.py `--worlds`; "worlds" packed in jarvis-web.spec.
- Tests: exam (botlab), exam+starter endpoints (server), Qt pages; ruff and mypy clean.

## 2026-12-12: v0.3.9, the robots update
- **XTECH robot** (src/worlds/web/robot.js): the user's model (models/xtech-robot.glb, a mesh with no materials or rig) is painted in code by height and side to match their picture (white shell, black head and joints, cyan visor ring, chest light) and cut into head, arms, legs and body joints; animations idle, walk, work, think, cheer, sad and wave. Used for the Agent World agents, the stock bots at their towers and the robot at a bot's desk.
- **Stock World**: a robot per bot in front of its tower with live thought bubbles (the 5 newest are big, the rest an icon); beams are off and pulse only when a bot acts (gold signal, white entry, green win, red loss); the **Demo show** button plays pretend events, under a DEMO banner, with nothing traded or saved.
- **Agent World**: an idea globe over the fountain with real job goals and agent thoughts orbiting it; buildings get sidewalks, entrances, roof units and street props; a "How agents work" guide with hireable templates; a "Change how it works" form (PUT /api/agents/{id}; the server refuses it while the agent is busy).
- Tests: the robot files are served (with the glTF type). Version 0.3.9.
- **Rigged robot** (later the same day): the user's textured XTECH_Complete.glb rigged in Blender 5.3 by `packaging/blender/rig_xtech.py` (run in Blender's console: own scene, decimate to 48k verts, 1024 px JPEG textures, 17-bone skeleton, rigid weights per body part, 10 baked animations including Sleep) and exported to models/xtech-rigged.glb (1.8 MB); the source .blend is in D:\JARVIS Build\blender. robot.js now loads it with GLTFLoader + SkeletonUtils (vendored from three@0.170.0) and cross-fades animations.
- Stock: a desk, chair, two monitors and a bed per bot; robots sit and type, stand to cheer, sleep when the market is closed (9:30 AM to 4 PM New York, weekdays) or the bot is off. The desk view uses the same robot in the original swivel chair and a bed in the corner (the camera glides to it).
- Agent World: day/night follows Pacific time (12-hour clock on the button, manual switch lasts an hour); at night idle agents walk to their own bed and sleep. Stock times show in PT, 12-hour.
- **Bedtime** (src/worlds/web/sleep.js, shared): Automatic / my times (Pacific) / never, plus wake or bed one robot or everyone for 2 hours; saved in the browser (localStorage), visual only (bots trade by their own rules either way). Buttons: Agent World "🌙 Bedtime" + Wake up/Go to bed on each agent; Stock World "🌙 Bedtime" panel.

## 2026-12-12 (late): JARVIS V3, Phase 0 audit
- The V3 pack (3D AI headquarters, 30 roles, content factory spec, diagrams, concept image) copied to `docs/v3-pack/`.
- CI fix: ruff failed on `packaging/blender/rig_xtech.py` (long pose lines: per-file E501 ignore like theme.py/persona.py; unused loop variable removed). ruff clean.
- `JARVIS_V3_MASTER_PLAN.md`: baseline, what works, what's broken and why (beds on the plaza in city3d.js `station()`, likely lag causes, old robot in factory.js, paper bots not resumed after a restart and no market data on weekends, no JARVIS -> Worlds client, 6 of 30 role templates), contradictions C1-C9, target architecture, HQ layout, phases 1-10, Track B (the ULTRON-style assistant features), acceptance gate. Waiting for the user's OK before Phase 1.

## 2026-12-12 (night): Phase 1 branch `v3/phase-1-hq`: robot paint fixed, bot list in a side menu
- **Robot "torn black patches" fixed** (your own XTECH_Complete.glb, same model and paint). Cause: its texture gives every
  triangle its own tiny patch of the image; the old build decimated that mesh and shrank the image to 1024 px, which
  scrambled the patches into black streaks. `packaging/blender/rig_xtech.py` now joins the loose triangles, decimates,
  makes a fresh UV layout and bakes the source's colour (2048 px), glow, roughness and metalness onto it with Cycles.
  Same skeleton and 10 animations. 8,000 triangles, 3,986 vertices (was 24,000), file 1.2 MB (was 1.8 MB). Runs without
  a window: `blender -b --factory-startup -P packaging\blender\rig_xtech.py` (Store Blender: `blender-launcher.exe`).
  Checked: Blender renders of the original and the rebuild side by side, and the Stock World desk view.
  (A wrong turn on the way: for a few minutes the build used an older robot, Xtech.glb; reverted, user's model kept.)
- **Stock World bot tags moved into a side menu**: a "🤖 Bots (16) ▸" button opens a list on the left; picking a bot
  closes it and opens that bot's desk; open/closed is remembered in the browser. The 3D view is no longer covered.

## 2026-12-12 (late night): JARVIS draws cards beside his reply (Roamies' draw tool, ported to Python)
- **New `draw` tool** (`src/jarvis/visuals/`): JARVIS can show a timeline, bar chart, table, flow chart, mind map,
  line graph, list, note, quote, sources or legend card next to his answer. Ported from Roamies (AGPL-3.0, user's
  choice): `draw.py` checks and tidies the model's call (numbers sent as text, near-JSON, rows as objects, bad flow ids
  with "did you mean"), `ink.py` draws the glass cards with Pillow (4x, out at 2x, glow) in the Martian Mono font.
  Recoloured to JARVIS crimson (user: "make it crimson to lik the ui"); a price graph uses its own range, not 0.
  Offered only when the talk could use a picture (topic gate), so the small model's prompt stays short.
- **Cards on screen**: the engine sends each card as `visual.card`; Windows (`Views/CardsPopup.cs`), Mac
  (`qtapp/cardspop.py`) and the web page stack them top-right with his line under each. They fade once read, never
  while the mouse is on them; a kept card stays until its × is clicked; at most four at once.
- Tool params can now be lists/objects (`Param("array"|"object", extra=...)`).
- Licences: `THIRD_PARTY_NOTICES.md`, `LICENSES/Roamies-AGPL-3.0.txt`, the font's OFL; DECISIONS and HANDOFF say a
  shared JARVIS build must now offer its full source under the AGPL-3.0.
- Checked: 22 new tests + a Mac card-window test, Windows snapshot of the card window, web page in the browser pane
  (timed card fades, kept card stays), all 12 card kinds rendered and looked at.
- Not done yet: trying it end to end with a real Ollama model in a chat.

## 2026-12-13: the draw tool tried in real chats with the local model (qwen2.5 7B), and fixed
- **What went wrong at first**: the 7B model wrote Roamies' nested card JSON with unquoted keys
  (`text: "..."`); Ollama silently drops a tool call it can't parse, so 2 of 4 chats came back
  **completely empty**. Others were refused for lines over 60 characters, and the retries made the
  model invent facts ("Turing Test passes, Jabberwacky 1974").
- **Fixes**:
  - The draw tool now takes kind, title and plain lines (`1956 | Dartmouth workshop`,
    `Earth | 12756`, `Idea -> Research`, `Basics | syntax, loops`, markdown tables). They're turned
    into the same Roamies card and checked by the same rules.
  - Long lines are shortened at a word instead of refused, empty placeholders are dropped, and a card
    with no title takes it from the line said with it. Words broken across lines get a hyphen; mind
    map boxes widen so no word is split.
  - Chat: a reply that comes back with nothing at all is asked again once, then answered in words
    without tools, so the user never gets an empty reply.
- **Result** (4 real prompts: AI timeline, planet sizes, paper-trade flow, ways to learn Python): **4 of
  4 drawn on the first try**, 4–8 s each. Tests 514 passed, ruff and mypy (Windows and Mac) clean.
- Seen on the way, for "make JARVIS smarter": qwen2.5 7B sometimes gets facts wrong in its words
  even when the card is right (it called Venus bigger than Earth). JARVIS asks it to "think" on
  "show me"/"explain" questions, which qwen2.5 can't do; Ollama says 400 and JARVIS asks again.


## 2026-12-13: smarter JARVIS + Discord pictures (branch v3/phase-1-hq)
- Prompt fit: his instructions were ~7,900 of 8,192 tokens, so small models lost the rules. Now
  tools are listed by name only (base.py `abilities()`), and the app manual (APP_FEATURES +
  WHATS_NEW) is sent only when the message is about the app (`persona.ABOUT_APP`).
- New rules in PERSONA: answer well-known facts directly, web_search once for changing facts,
  use calculate for sums, reply in the user's language.
- Tool loop guard (chat.py): a repeated identical call isn't re-run; after 2 repeats or the last
  round, tools are off so he answers. (qwen2.5 searched AlphaGo 8 times and never answered.)
- `think` is only sent to models whose Ollama capabilities include "thinking"
  (`OllamaClient.capabilities`, `ModelRouter.can_think`): no more 400 + retry on qwen2.5.
- Discord: @mention JARVIS with a picture (or reply to one) and the vision model (gemma4)
  looks at it: `discord_bot/images.py` (max 3, 10 MB, shrunk to 1280 px, marked untrusted,
  nothing saved, no naming people from faces). `Services.describe` is the shared eyes.
- Benchmark (18 questions through his real chat, old prompt): qwen2.5:7b 16/18 (2.0 s median),
  qwen3-abliterated:8b no-think 17/18 (2.9 s), with think 16/18 (7.9 s), gemma4:e4b 6-9/18
  (prompt overflow + broken tool JSON). Rerun on the new code: scratchpad bench2.txt.
- NOT done yet: image generation, "say jarvis" without @mention on Discord, main-brain choice.

## 2026-12-13: Stock World lag + beds indoors (branch v3/phase-1-hq)
- Lag: no per-bot point/spot lights (were ~34 lights), window material MeshStandard instead of
  clearcoat Physical, pixel ratio capped at 1.25, bloom at half size. 1080p: 31 -> 55-71 FPS.
- Each tower's ground floor is now the bot's office (open glass front, neon, ceiling light); desk,
  chair and bed are inside it (station scaled .6); the tower stands on top. The street lobby and
  the two front cluster buildings are gone; City.visit looks in through the open front.
- User asked next: remodel the buildings to look less blocky / more realistic with no lag (leave
  the XTECH robot alone); warehouse XTECH robots; real working agents + research bots; JARVIS
  starts agent jobs; bots resume after restart.
- Apartments (src/worlds/web/apartment.js): each stock bot lives one floor up in its tower (lobby
  below, tower above): framed multi-pane windows, bed, nightstand, desk, couch + coffee table,
  kitchen with fridge, bookshelf, plants, lamp, rug; merged per material. makeRoamer walks the
  robot between spots: desk when its bot runs in market hours (or in a trade), bed 10 PM-6 AM PT,
  free time otherwise (couch, kitchen, window, shelf, plants). Rooms out of view / far away aren't
  drawn or animated (a lit-window block stands in). 1080p: 75-105 FPS city, 143 close up.
- Office view (click a tower): same furniture around the desk, the robot roams it, camera follows
  (bed / desk / room); monitors re-spaced in an arc and clickable (big live view + link to tab).
- Market badge: MARKET OPEN/CLOSED, hours 6:30 AM-1:00 PM PT, time until it closes/opens.
- Emojis removed from the Worlds UI (buttons, panels, thought bubbles use plain words and colour
  tags); arrows, close and tick marks kept.
- Next (user asked): redo the UI so it doesn't look AI-made; warehouse XTECH robots; real agents +
  research bots; JARVIS starts agent jobs; bots resume after restart.
- UI redo (app.css "UI v2" layer): calm trading-terminal look in both Worlds. Neutral dark
  surfaces, 1px borders, one crimson accent (primary button, active tab), green/red only for
  money, monospaced numbers, no gradients/glows/pulsing. City overlay sits on a solid toolbar
  strip; bot chips are neutral with a colour dot; Demo/Bedtime/Bots are plain buttons (only
  Start team is red); bot cards' Start buttons are neutral.
- Agent World planet restyled after the user's "my AI planet after dark" reference: gradient night
  sky with clouds, bloom, gold ribbed-dome monument with a white spire and a glowing star + halo
  (the job board; idea cards orbit the star), white bollards and a glowing trim ring, round trees,
  tiered round Brain (agent orbs float over the dome) and Exam Hall, Idea Lab hologram cloud on a
  pad, Film Studio screens. Life: cars on the ring and avenues, delivery drones, chimney smoke, the
  port crane moving a container, and a data link from each building to the monument that lights up
  and carries packets only while an agent there is really busy. 144 FPS at 1440x900.
- Every agent has its own house on Agents' Street (south avenue): name sign, porch bench, garden,
  bed, armchair, lamp. Off duty it goes home (porch, garden, armchair) or walks to the plaza; at
  bedtime it sleeps in its bed. Robots walk in and out through the door. Street beds removed.
- Agent minds (src/worlds/agents/mind.py): each agent's memory is filled from real events (jobs it
  joins, the thought with each tool step, task results, what it says and hears). Agents talk to
  each other through the local model (Ollama), in character, about their real recent work: lines
  are saved, streamed, cleaned (no emojis/name prefixes). Small talk every N minutes (setting;
  never while a job runs, never 23:00-07:00). APIs: /api/agents/{id}/mind, /api/agents/feed,
  /api/agents/chat, /api/agents/chatter, /api/agents/team. Tested live: two agents held a real
  conversation; on the planet they walk to each other and talk in speech bubbles.
- Thoughts tab in Agent World: everyone's thinking/saying/jobs, filters, one agent's mind, start a
  chat, small-talk setting. Clicking a robot shows its mind (doing, thinking, saying, memory).
- Premade team: Atlas (manager), Nova (planner), Scout (researcher), Ticker (stock researcher,
  paper only), Byte (coder), Echo (content), Ledger (numbers), Judge (reviewer).
- First-run welcome (for release): each empty World asks "premade" or "make my own" (agents and
  stock bots; premade stock bots are paper and stopped until Start). Existing setups never see it.
- JARVIS knows his agent team (src/jarvis/tools/agents.py, worlds_link.py): agent_team (who and
  what each is doing), agent_mind (doing/thinking/saying/memory from real records + a card beside
  his reply + a live preview that flies the Agent World to that robot), agent_job, agent_chat,
  agent_setup. Offered only when the talk is about the agents. Tested against a real test server.
- Agent World people redesigned (web/buddy.js): small toy-like robot-folk with a face on the curved
  visor (blink, happy, think, sad, talk, asleep), agent colour on boots/ears/band/antenna and a
  role accessory. XTECH robots now work only in the warehouse and the Stock World.
- Warehouse charging wall: a station that's working has its XTECH robot at the desk (seated,
  typing); otherwise it walks the aisles to its dock on the left wall and charges (bar fills while
  docked, drains while working). "Charging wall" button flies there. Checked live: walk + sit.
- Fixed: planet tick used `saying` before it was declared (threw every frame while bubbles showed).
- Agents' Tower replaces the street houses (web/tower.js): a lobby, then one furnished floor per
  agent (bed, desk + screen, armchair, rug, shelf, plant, lamps, accent wall and blanket in its
  colour) behind a glass front with a balcony and name plate. A glass elevator (doors open at the
  car's floor) and an open stair tower; floors 1-2 walk the stairs, the rest ride. Rooms light up
  when the owner is home, dim when it sleeps. "Look into its apartment" on each agent's panel.
  Checked live: Scout walked the lobby, rode to floor 5 and fell asleep in its bed.
- Fixed: every agent status update threw away the agent's route, so agents never reached bed.
- New monorail (web/monorail.js): box-beam guideway on T-pillars (off the avenues), four-car
  train with rounded noses, wrap-around windscreens, lit window band, stripe, doors, skirts,
  head/tail lights. The tower moved behind the loop (the old track ran through it).
- Warehouse matched to the reference video (watched all 2:44): booths stand on zones in their
  line's colour with a bright edge, floating station badges (number + real card count), grey desk
  tops with a yellow edge on coloured desks, yellow guard rails along the lines, ring light and
  camera in the Media booths, warm orange light bars hanging low over the floor, tall window walls
  that follow your clock (daylight with trees and palms 7 AM-7 PM, night city otherwise), a big
  local-time panel (working / needs you / stuck counts) and a "finished today" panel (real cards).
  135 fps. Note: lights hung low cost ~100x more; the point lights stay high.
- Version 0.3.10 (release notes in docs/release/DISCORD_ANNOUNCEMENT_v0.3.10.md).

## 2026-12-13 overnight (autonomous)
- Agents: a failed task is retried (same agent told what went wrong, then another worker) before
  it fails; jobs cut off by a restart resume once. (a188662)
- Stock research: Lab > Research tests every bot x 1/5-min bars x (as is, can short, bigger
  target) through the honest exam; Apply only takes a change that passed. Findings in
  TRADING_ANALYSIS.md: 5-min + shorting cut the team's exam loss from -$79 to -$8; 5 bots pass;
  evidence thin (7 exam days). Real bots not changed. (414cf97)
- Roamies parity: ROAMIES_FEATURE_PARITY.md. Screen pointing: JARVIS finds the control (UI
  Automation, vision fallback), rings it on the real screen via a click-through overlay in the
  Windows app, follows it, guides step by step. (5e02659, 81d036e)
- Reminders and commitments saved across restarts (repeats, snooze, missed ones ring once, list
  card on screen); scheduled agent jobs (kind=job); forget a memory (approval); skills (SKILL.md);
  focus mode; Ctrl+Alt+Space talk and Ctrl+Alt+J type box in the Windows app; Agent World shows
  retries. Full suite 549 passed (at c1d9ab4); later parts tested on their own.
- Discord name trigger (switch, off by default) and free pictures (make_image via Pollinations,
  chat card + files/Images, Discord "draw a ..."). Full suite 565 passed. Main brain left as is
  for the user to pick (see NEXT_ACTIONS.md).

## 2026-12-14: Worlds removed; next: 3D models + Anker M5 printer
- Removed src/worlds, Agent HQ and Stock Lab pages (Windows and Mac apps), agent tools, their
  tests. Robot model kept in assets/models. ChatGPT prompt for the redesign:
  docs/WORLDS_REBUILD_PROMPT.md. Full suite after removal: 437 passed + 2 fixed and rechecked.
- 3D models via Blender 5.3.1 (making/, tools/modeling.py): phone-stand test built in 4.9 s,
  watertight, preview OK. Printer: waits for the user's OK on a slicing engine + ankerctl.
- Printing: PrusaSlicer 2.9.8 portable (signature valid, Prusa Research) + ankerctl 1.0.1 (own
  venv) in D:\JARVIS Files\Tools. model_slice uses PrusaSlicer's Anker M5 profile (fixed its
  bed_shape typo "235-0"); Benchy 44m36s / 12.7 g. model_print (needs approval) sends via
  ankerctl. Not tested on the real printer: needs the user to sign in to the AnkerMake app once,
  then "connect the printer".
- Slicing now uses the user's eufyMake Studio 3D 1.5.27 engine + their own presets (printer M5 0.4 mm - Bed First, HS PLA presets; app selection is the default); PrusaSlicer is the fallback. eufyMake console leaves a finished .tmp: JARVIS renames it only when it ends with "_config = end".
- HS PLA always slices at 200 C nozzle / 65 C bed (all layers), checked in the G-code (M190 S65, M109 S200).
- Printer page (WPF): models with preview, your eufyMake presets (selection preselected), Slice, Print (confirm dialog), Connect. Companion screen on the PC only: no firmware, no changes to eufyMake files. Engine: printer.screen/connect/slice/print go through the same tools and checks as chat. 448 passed.
- PC-use loop (pc_do): look (UI Automation controls, vision on request) -> decide (main brain, one JSON step from a fixed list) -> act (click control by number with a ring first, type, keys, scroll, open/focus app) -> check, repeated. Max 25 steps, Esc/top-left corner stop, risky steps (send/delete/buy/install/sign in...) wait in Approvals, never types into password/card fields, stops when stuck. Dry run on the real screen + qwen2.5:7b with a fake mouse: read 301 controls, chose open_app Notepad. 457 passed.
- v0.3.11 built: D:\JARVIS Build\release\JARVIS-Setup-0.3.11.exe (191 MB, sha256 c63f88c6538e35e05203dcb2b85477987b0ba3b1a19cf6a95851c25cc7315f70). Full suite 459 passed. Not published.
- 2026-12-15 (after 0.3.11): speed (JARVIS unloads only his own models on close; PC helper uses the loaded brain; fast path for "open X and type Y"), Paint drawing by edge tracing, better pictures (flux, enhance), what's-new answered from the real list, voice interrupt (barge 0.45) and half-heard names, Logs page, Learn mode (timed web study, 50 MB cap), Discord speaker notes.
- Discord live panel: one embed in the call chat, edited ~1 s, colour per state, who was heard and what they said, who he talks to, people in the call, last 6 steps.
- Discord for any owner: server setup on the Discord page (tick any servers the bot was added to, roles not needed; auto setup ticks the ones you're in; invite link opens/copies for other admins), per-channel Free / When told / Never, no main chat, switches (live panel, posts, pictures, web pictures, Paint, pings, text replies). "Say X to Kaiden" = said in the call or posted in the named channel with a ping, never from the owner's account; only "DM ..." uses the PC helper. "Join <name> call" / page Join for any active call. Pictures in calls (made / web via Openverse with credit / Paint for the owner) posted in the call chat. Discord bots can't screen share (Discord limit).
- v0.3.12 built: D:\JARVIS Build\release\JARVIS-Setup-0.3.12.exe (191 MB, sha256 a5ec204b247023130c1f31b20bc31e71bc994271a12edd86aefd4a479339c97e). Full suite 484 passed. New Discord modules checked inside the engine. Not published.
- 2026-12-15: smarter slicing (7f55f89, 0f372ef): model checked before slicing (fits the M5 bed incl. 2 mm edge, else refused with how much over and whether lying down/scaling fits; eufyMake crashed on too-wide models before), supports only for real overhangs (parts resting on other parts ignored), brim only for small/narrow/tall bases, easy removal (support gaps 0.25, xy 1 mm, 2 interface layers, brim gap 0.2), eufyMake warning keys translated (stability issue, empty layer = floating part, too tall). Printer page: Supports/Brim Auto-On-Off, Slicer settings screen (~320 settings of the user's presets, 10 groups, search; values saved to JARVIS Files/Slicer/my settings.json, G-code/hosts locked). Live: pillar -> brim, ledge -> supports + brim, plate -> neither, 300 mm box refused. Agents, Bot Lab, Stock Lab on hold.
- v0.3.13 built: D:\JARVIS Build\release\JARVIS-Setup-0.3.13.exe (191 MB, sha256 16f159e9197a37bcb22de380a7f93bb87d812a577011d84191d80aad2851fc3b). Full suite 492 passed. Not published.
- 2026-12-15 (while the user printed): full 235 x 235 bed counts (brim only as wide as the room left); real measurements from the web before 3D models of real things (Pi 4 85.6 x 56.5, iPhone 15 147.6 x 71.6 x 7.8, live); from the user's real history (204/299 replies by the bad-boy qwen3-abliterated model; 12x "[Ollama is not running]"; fake "I've taken control of Paint" claims): honesty check widened, "paint it" reuses the subject, JARVIS starts installed Ollama when down (never stops it).
- v0.3.14 built: D:\JARVIS Build\release\JARVIS-Setup-0.3.14.exe (sha256 767ab861138872d9e4ca5b1233a3ba95b7b46a5f6928dcf7728d5e92bbb031e1). Full suite 497 passed. Not published.

## 2026-12-15: XPRINT plan (waiting for the user's OK)
- Inspected the existing printing code; plan in docs/xprint/PLAN.md (recommends src/xprint inside this repo, PySide6 + QML + Qt Quick 3D, reusing jarvis.making). No code yet.
- ChatGPT prompt for a full UI redesign: docs/UI_UPGRADE_PROMPT.md.
- Next: user approves the plan (and where XPRINT lives), then Phase 1 (shell + boot with real init checks).
- 2026-12-15: JARVIS prints through the signed-in eufyMake app (dry run found Print, not pressed); pictures in chat for 3D modelling (vision check on a mug photo OK); new red X icon. Installer not rebuilt yet.

## 2026-12-15: XPRINT Phase 1 (shell + boot) done
- User OK'd the plan: XPRINT lives in src/xprint (PySide6 + QML), reuses jarvis.making. Data in D:\JARVIS Files\XPRINT.
- Boot: power rail -> energy core -> beveled blade X assembles -> brand -> the 7 REAL start-up checks (data folder, SQLite DB, slicer, M5 profile + build volume, eufyMake Studio, ankerctl, printer sign-in) -> dashboard. Skip (Esc/Space/click), fast/skip/silent/reduced-motion (flags + saved settings; follows Windows' animation setting), cinematic shutdown on the power button or window close. Sounds made in code (core/sounds.py).
- The user's Xotiic3D kit (Downloads\Xotiic3D_Development_Kit.zip): its X emblem .ico/.png are XPRINT's window icon (src/xprint/assets); the logo is redrawn as beveled blades after its direction. Website/store/Supabase/payments/XSlice-name parts NOT adopted: waiting for the user.
- Dashboard shows only real check results; other pages say which phase builds them. Settings page saves boot/sound/motion.
- Run: run_xprint.bat or `.venv\Scripts\python -m xprint [--fast|--skip-boot] [--silent] [--reduced-motion]`; visual check: `python -m xprint --snapshot DIR`.
- Tests: 518 pass (19 new in tests/test_xprint.py), ruff + mypy clean. On this PC: 6 checks ok, printer "not signed in".
- Not checked live: closing the window by its X button (the shutdown frames were checked by snapshot).
- Next: Phase 2, Studio 1 (3D build plate, import STL/OBJ/3MF, transforms, undo/redo, fits-bed warnings).
- v0.3.15 built: D:\JARVIS Build\release\JARVIS-Setup-0.3.15.exe (sha256 8a244b9050299adf82f3b6d2e81c82e8631d4e06e7e9864be8c2ba02bb15ddd5), 500 tests pass (XPRINT's own tests excluded). Not published.

## 2026-12-15: XPRINT Phase 2 (Studio 1: the build plate) done
- Name stays XPRINT (user); the Xotiic3D kit is a visual reference only.
- core/meshio.py: STL (JARVIS's reader), OBJ (polygons, negative indices) and 3MF (build items, transforms, components; XML entities refused); size/triangle/NaN limits.
- core/plate.py: add (finds a free spot), move, rotate (world axes), scale per axis, mirror, duplicate, delete, arrange (rows, centred), undo/redo (100 steps; a whole drag is one step), warnings: hangs off / bigger than the bed / too tall / overlaps.
- Studio page (Qt Quick 3D): bed with 10 mm grid, build-volume box, front marker; drag a model to move it, drag empty space to orbit, right-drag to pan, wheel to zoom; inspector (position, rotate, scale, mirror, warnings); Import button, file drop, Ctrl+Z/Y, Del, Ctrl+D, R; `python -m xprint --open FILE...`.
- Checked: a scripted real mouse drag moves the model and undo restores it; snapshot shows the plate with an STL, OBJ and 3MF.
- Fixed on the way: the 3D view needs `camera: cam` set, or screen<->bed mapping returns zeros.
- Next: Phase 3, Studio 2 (print settings from the user's presets, real slicing of the plate, layer/toolpath preview, G-code export).

## 2026-12-15: the M5 is connected
- eufyMake Studio 3D doesn't write login.json, and the original ankerctl (1.0.1, unmaintained) can only read that. Now JARVIS uses the eufyMake-aware fork (Django1982/ankermake-m5-protocol v1.13.0, GPL-3.0, reviewed: reads the sign-in locally, talks only to Anker's make-app*.ankermake.com) in D:\JARVIS Files\Tools\ankerctl-eufy (own venv). The original stays as fallback.
- printer.connect() finds the eufyMake sign-in file itself (checks for the marker only) and passes it to ankerctl; nothing of it is shown or kept by JARVIS.
- Live: imported 1 printer ("printer1"); `pppp lan-search` found it online on the LAN. XPRINT's start-up check now shows it set up.
- Tests: tests/test_printer_signin.py (5).

## 2026-12-16: v0.3.16 released and installed (NEXORA inside JARVIS, web panel as one app)
- JARVIS reads NEXORA (read-only `stock_world` tool: today's bots, past days, market hours in your time, open NEXORA / All charts; it cannot trade). The Stock World page is now called NEXORA and shows past days.
- Web panel caught up: NEXORA page, What's new page with every version, and the full Discord setup (servers, where he may talk, what he may do, join any call, answer messages that say jarvis).
- How JARVIS shows up (Settings and tray): reactor hub, hologram face, just the orb, or one app with everything (the web panel). While the web panel is open, the hologram and orb hide and come back 4 s after the last page closes (engine event `web.clients`).
- Release: `D:\JARVIS Build\release\JARVIS-Setup-0.3.16.exe` (191 MB), SHA-256 0d34c2daded0f9bfade1f1e9fb0bf28d51025bb5c85f8ca7bf2ddefebbfce61c. Installed over 0.3.15 (Windows lists 0.3.16); installed-app snapshot rendered all 40 screens.
- Standalone NEXORA 1.4.1 release folder: `OneDrive\Documents\NEXORA-Releases\v1.4.1` (setup, portable zip, checksums, notes).
- Note: the earlier "--snapshot hangs" was the test command splitting a path with a space; quote the folder.
- Not pushed or published.

## 2026-12-16: your own assistant name, X quits, Ollama start-up, NEXORA 1.4.2
- The assistant's name is the user's choice: Settings → Assistant (already there) and a new "Name" step in the first setup (keep J.A.R.V.I.S., Nova, Atlas, Echo, or your own). With another name, every JARVIS / J.A.R.V.I.S. shown in the Windows app (titles, pages, tray, widgets) and the web panel uses it; program names and paths stay JARVIS. Default stays J.A.R.V.I.S. (Services/Brand.cs). Checked with a test copy named "Friday": all 40 snapshot screens.
- Closing the main window now quits JARVIS completely (engine, voice, hub, orb), so nothing runs in the background; Settings has "Keep JARVIS running in the tray" for those who want it.
- Start-up: if Ollama is installed but not running, JARVIS starts it and waits (about 4 s) before the window opens. Ollama is launched on its own (through `cmd /c start`), so closing or force-stopping JARVIS never closes Ollama.
- NEXORA 1.4.2 (installed): each symbol trades only the bots that passed the 12-15 exam on it (others: the video ORB only), and an "Are the bots worth it?" scorecard (per bot, after fees, verdict after 20 market days) on All charts.
- Tests: JARVIS 550 passed, ruff + mypy clean; NEXORA 157 run, 0 failures.

## 2026-12-16: v0.3.17 released locally and installed (name, X quits, Ollama, blue hologram, Mac parity)
- Blue hologram face is the default style for every install (it ships in jarvis/assets/avatar); the reactor hub stays a choice. A user who had turned the face off keeps the hub.
- Name choice labels ("Keep J.A.R.V.I.S. (default)") are never renamed (Windows, Mac, web).
- Mac/Linux app (qtapp): your own name everywhere (brand.py), NEXORA page, Name step in setup, How JARVIS shows up (window + dock, just the window, web panel), quit on close (option to keep in the menu bar), dock hides while the web panel is open. Checked with snapshots named "Friday".
- Release: D:\JARVIS Build\release\JARVIS-Setup-0.3.17.exe, SHA-256 4349ddc34f21d8baefd75458d51f0eff5ddbaad9cff1b8e45b73d3fe00c7e2cc. Installed over 0.3.16. 554 tests pass, ruff + mypy clean.
- Notices: docs/release/DISCORD_ANNOUNCEMENT_v0.3.17.md (3 posts) and GITHUB_RELEASE_v0.3.17.md. Public repo README updated (JARVIS-Releases); installer staged in its release-files. Not pushed or published; the Mac .dmg needs a push to main (GitHub Actions).

## 2026-12-16: webcam features (for 0.3.18; the user has no webcam yet)
- src/jarvis/camera: off by default, all local, frames never saved; only face numbers (data/camera/owner.npy). Models download once into data/camera/models and are checked by SHA-256 (MediaPipe face landmarker + gestures, OpenCV YuNet + SFace).
- Knows the owner in any outfit (SFace face numbers, learns new looks while sure; checked on photos: same face 0.88-1.00 through light/colour/hat changes, other person 0.13).
- Advanced expressions: 52 face muscle scores vs the owner's own resting face (happy, sad, angry, surprised, scared, disgusted, confused) plus tired (eyes closing share, yawns), stressed (brows down + pressed lips over a minute) and focused; a mood note goes into chat so he adapts.
- Away/back + double clap (mic, numpy): "Welcome back, boss", how long you were gone, NEXORA paper results (weekdays), what the agents did (Agent World's jobs.sqlite, read-only), what JARVIS did (audit log) and notices. Without a webcam: a double clap after 10 quiet minutes.
- Hand signs: thumbs up/down answer a single safe approval (never a risky one, never guesses between two), open palm stops him talking.
- Tools: camera_look (what's this, labels, receipt), camera_measure (coin/card/ruler scale), camera_model (for model_make), camera_status. Printer watch: warns after two failing looks 3 min apart (can't pause the printer).
- Settings > Camera on Windows, the web panel and the Mac app, with a red CAMERA ON light (and a tray notice on Windows).
- Installer ships mediapipe + cv2 (matplotlib no longer excluded: mediapipe imports it). 575 tests pass, ruff + mypy clean.
- Not tested with a real webcam (none on this PC). Next: test when the user plugs one in; release as 0.3.18.
- 2026-12-16: "what's printing?" (printer_now): reads the M5's own status messages (ankerctl mqtt monitor, read-only, up to 15 s): file, % done, time left, finish time, filament, nozzle/bed temps. Checked live on the user's real print ("lids", 2.9%, 2 h 15 min left).
- v0.3.18 built and installed: D:\JARVIS Build\release\JARVIS-Setup-0.3.18.exe (259 MB), SHA-256 946a8f2fb9a8b3b6e881475e3f8caf8fd729515449bd795ee7a98949364dbf90. Ships mediapipe + cv2. 578 tests pass; snapshot 41 screens. Notes in docs/release/*_v0.3.18.md; staged in JARVIS-Releases/release-files. Not published. Camera still untested on a real webcam.

## 2026-12-16: smarter JARVIS (0.3.19)
- From his real chat log (46 corrections found): he claimed actions he never did, ignored tool results (stocks, printer), explained too much, ended every reply with an offer, repeated himself in long chats, and in Discord said slurs / "kill yourself" lines to people when told to.
- Fixes (2390db8): live facts (stock bots, printer) looked up in code before he answers and added when he ignores them; thinks only on hard questions; answer length caps (160 spoken / 260 typed / 900 when asked to explain); filler, repeat and glitch-token sentences dropped in code; older long replies shortened in the history (12 turns); lessons: every correction is kept (asked / what he did / the fix) and the fitting ones go into the prompt (35 backfilled from old chats).
- Discord: "call Rover a clown" is said to Rover in the call; a hard floor in code (core/decency.py) stops slurs and self-harm lines in everything the bot says or posts, whatever the style.
- Voice: NEXORA no longer heard as "Nick Sora". Claps: new detector (sharp start, faded 80-120 ms later), heard at headset levels, talking ignored; double clap answers any time (20 s cooldown).
- Live check on a copy of the real data: answers in 2.6-8 s, real printer and P&L numbers. Mac CI: tests moved to Linux (GitHub had no free macOS-15 machines), Mac build on macos-latest.
