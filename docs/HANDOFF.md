# JARVIS_V2.1: full handoff (written 2026-12-10)

For a new session or account. Read this, then `D:\CODE\JARVIS_V2.1\CLAUDE.md`, `docs/PROGRESS.md`
and the checkpoint `D:\Code Vault\_XVault\SESSIONS\Active.md`. A copy of this file is in the
project at `docs/HANDOFF.md`.

## Who and how
- User: **Jordyn**, online name **Xotiic** (said "exotic"). Brand **XotiicTech**, https://xotiictech.net
  (credit "Made by XotiicTech" in About, boot screen, setup guide, README).
- **Autonomous mode:** when the user says "keep going" or "do it", don't ask questions. Decide, take
  the safe option, and report afterwards. Publishing, deleting user data and paid things still need an OK.
- Uses **XVault**: read `PROJECTS/JARVIS_V2.1/Playbook.md` and the `CODING GUIDE/` and `WORKFLOWS/`
  notes, and use the xcode-* skills. After **every** step: update Active.md (the "Next exact action"
  line) and docs/PROGRESS.md, then commit.
- Before each feature, search GitHub for prior art and log it in research/RESEARCH.md. Check licences:
  take ideas only, never copy GPL/AGPL/NC code. YouTube pages don't fetch, so ask for links.
- **Never take full-screen captures.** Check visuals with `--snapshot`:
  - Windows: `"D:/JARVIS Build/stage/JARVIS.exe" --snapshot DIR` or the dev build
    `desktop\Jarvis.Desktop\bin\...\JARVIS.exe --snapshot DIR`;
  - Mac (Qt) app: `JARVIS_QUIET=1 .venv/Scripts/python -m jarvis.qtapp --snapshot DIR`.
- **Versions** go up one patch at a time (0.3.6 → 0.3.7). Currently **0.3.7**, kept while features
  settle. The version lives in pyproject.toml, src/jarvis/__init__.py, the desktop csproj and
  tests/test_smoke.py.
  On every bump, also update `WHATS_NEW` (and `APP_FEATURES` if features changed) in
  src/jarvis/core/persona.py so JARVIS knows what was added to him; a test fails until you do.
- **Storage on D:.** JARVIS data goes in `D:\JARVIS Files`, code JARVIS writes in `D:\JARVIS Code`;
  C: is only for programs. The exception is Ollama models, which stay on C: (the user's choice).
- JARVIS is for **personal use, free**. Non-commercial assets are OK (Piper "Alan" voice), but never
  bundle the voice publicly; the app downloads it on the user's OK. face.png IS bundled since
  2026-12-12 (user: "Yes, bundle it"): src/jarvis/assets/avatar, copied to PCs without a face.
- **GitHub (two repos, via GitHub Desktop; Claude has no GitHub login here, so the user pushes):**
  - private source repo: https://github.com/XotiicTechStudio/JARVIS_V2.1;
  - public repo: only the exe, how-to and screenshots, no source.
  - Mac and Linux builds come from GitHub Actions after a push or tag. When the user sends the new
    .dmg, update the SHA256SUMS dmg line.
- **Source download request (2026-12-10):** users may download the source to edit JARVIS for
  themselves. NOT done. Before anything goes public: scan for secrets and personal files (.env,
  face.png), add a personal-use "modify for yourself" licence, and show the user exactly what would
  be published, then wait for an explicit OK.

## Hard rules (from the user, always)
- Secrets only in `.env` (git-ignored) or the OS keychain. Validate every input.
- Ask before publishing, paid services, deleting files or big changes. Never overwrite or destroy the
  user's other projects: D:\CODE\JARVIS_PRO_REAL, D:\CODE\jarvis and D:\CODE\JARVIS AI are
  read-only.
- Permissions are enforced in code (`core/permissions`), never in prompts. JARVIS can't approve his
  own actions or grant himself permissions; the user is the administrator.
- Paper trading only; J-COINS are simulated. No real money, no broker orders, no withdrawals, never
  ask for broker credentials.
- No fake buttons, no made-up metrics or data, no unrestricted autonomous computer control.
- Confirm deleting files, installing software, system settings, unknown scripts, sending messages,
  uploading private files, anything financial and anything irreversible.
- Web pages and other agents can never override JARVIS's rules.
- No annoying repeated sounds and no copyrighted movie audio. Don't auto-download huge models.
- Don't pull external projects or copied code into the project; icons are hand-made SVGs.
  Exception the user chose on 2026-12-12: Roamies' draw tool and glass cards, ported to Python in
  `src/jarvis/visuals/` (AGPL-3.0, see THIRD_PARTY_NOTICES.md). Because of it, a JARVIS build shared
  with anyone (the public exe) must offer its complete source under the AGPL-3.0: tell the user
  before any public release.
- Never say "works" without testing.
- Test loop: `.venv\Scripts\python -m pytest`, `-m ruff check .`, `-m mypy` (also
  `--platform darwin`), and `dotnet build` in desktop\Jarvis.Desktop.

## Stack
- Python 3.11 engine (`src/jarvis`): JSON-lines RPC in `engine.py`, SQLite with Alembic, Ollama, plus
  optional cloud brains in `models/cloud.py` (Claude, ChatGPT, DeepSeek or any OpenAI-compatible
  service, using the **user's own API key** saved in .env).
- Windows app: WPF in `desktop/Jarvis.Desktop` (C#, CRLF files).
- Mac/Linux app: PySide6 in `src/jarvis/qtapp`, ported to look exactly like Windows (`theme.py`
  W()/q(), HUD panels, `icons.py` SVGs, `toggle.py`).
- Web UI (command center), opened with `web.open`.
- Build the Windows installer with `powershell -ExecutionPolicy Bypass -File packaging\build.ps1`
  → `D:\JARVIS Build\release\JARVIS-Setup-<ver>.exe`.
- The installed app's data is `D:\JARVIS Files\App\data\jarvis.db`; the dev data is
  `D:\CODE\JARVIS_V2.1\data\jarvis.db`.

## Done (latest session, 2026-12-10)
- Cloud brains (Windows + Mac, Settings > Cloud brains): the user's own key, with Remove.
- App icon from `D:\CODE\JARVIS AI\icon.ico`; the old icons are in packaging/old-icon.
- Mac look = Windows: Home, Chat (cards, bubbles, switches), every page's panel icons, empty states,
  header buttons and Agent HQ tiles.
- **Good/Bad mode** pill in both title bars, one click. Any change (button, voice "Jarvis, naughty
  boy" / "Jarvis, normal", or chat) updates every window through the `chat.style` event.
- **Memory map** (Windows + Mac): the Memory page has a List | Map switch; `memory.map` in
  core/memory.py.
- Every brain gets the **recall** and **remember** tools (not available to Discord guests).
- **Get-to-know-you:** a fresh install (no chats, no memories) asks 10 questions in a "Getting to know
  you" chat; "skip" and "stop asking" work; updates never trigger it (core/getknow.py).
- The user's memory was wiped (backups in D:\JARVIS Files\App\backups and data\) and seeded with
  7 facts; the interview is reset for the user so they get asked.
- Mac parity: Updates Download/Install (.dmg checked by SHA-256, data backed up first) and "Open the
  web page" in the menu bar.
- Exe built: `D:\JARVIS Build\release\JARVIS-Setup-0.3.7.exe` (2026-12-12, 199.5 MB, from
  76a0dee), sha256 ce3cbce9c55aef6046fe085034f5782fdcfce84b629c6263ca11d763986ec4b4. Smoke test:
  snapshot exit 0, 34 screens, ProductVersion 0.3.7+76a0dee, face in engine assets. The music
  module (122fb4b) came after this build: it goes in 0.3.8.
- **Not pushed yet:** the user pushes in GitHub Desktop, which also starts the Mac build.

## Done later on 2026-12-10
- Mac CI test fix (update tests pinned to the Windows release).
- **Live view:** web UI "Live" page (real tool steps, search result cards, the page text he reads,
  REAL page screenshots via headless Edge/Chrome already installed: tools/pageshot.py, event
  `live.shot`; web action buttons Research/Search/Read/Compare/News/Explain; timeline + counters).
- **JARVIS Live pop-up** on the desktop (Windows Views/LivePopup.cs, Mac qtapp/livepop.py): bottom-right,
  shows the step + live page picture, hides 8 s after he finishes, × hides it until restart.

- **Live player** (web Live page): every step is a scene (search typed into a search bar, results,
  real page screenshots 1280x2600 scrolling like video with cursor + REC clock), filmstrip to
  replay every step, "Follow live". Desktop pop-ups scroll the page too. Checked in the browser.
- **Project planner:** core/projects.py, `plan_project` tool (any brain), engine projects.list/plan/
  tick/delete, web Projects page (cards with progress rings, checklist, parts table, tools, risks,
  hours, "Start here"). Plans saved as JSON in <files_dir>/Projects. Not yet in the Windows/Mac
  apps (web page only) and not yet run with a real brain end to end.

## Done 2026-12-11 to 2026-12-12 (v0.3.8)
- Music module (phases 1-6): sample library search, DAW link (Ableton via OSC, confirm-only), audio
  analysis, mastering, a music team; music tools only offered when the talk is about music.
- Everyday tools: weather, find files, read documents/clipboard, calculator and units.
- Agent World (`/agents` in the Worlds server, `src/worlds/web/planet.js`): a 3D planet modelled on
  the user's "my AI planet after dark" video. Buildings = kinds of work, a robot per real agent,
  job board at the fountain, Brain feed, hire/remove. The Builders building is the project
  warehouse (`factory.js`, `src/worlds/agents/factory.py`): a conveyor per kind of project.
  The user said Agent HQ is where the builders belong, never on the Stock page.
- Stock World: the exam from the user's trading video (`botlab.prove`: tune on old days, test on
  unseen days, beat holding and a coin flip), starter pack (only passed bots, paper), Brain Lab tab,
  city life and trade effects, lobbies on the towers. Real money LOCKED unless WORLDS_ALLOW_LIVE=1.
- Windows: Agent HQ page (`Views/AgentsPage.cs`). Mac: Agent HQ + Stock Lab pages
  (`qtapp/worlds_pages.py`), `mac_main.py --worlds`, worlds packed in `jarvis-web.spec`.
- Still open: wire the walk-forward tuner button (`/api/lab/tune`); MCP client; pypdf for PDFs
  (needs the user's OK to install).

## Done 2026-12-12 (v0.3.9)
- XTECH robot for every agent and stock bot (robot.js paints and joints the user's GLB in code), stock thought bubbles, beams pulse only on activity, labelled Demo show, idea globe, building detail, agent guide + templates + edit form. See PROGRESS.
- Still open: making the stock world "its own world" beyond the tower city (a trading floor district) can go further; the live-trading unlock question is unanswered (it stays locked).

## Release 0.3.9 (built 2026-12-12)
- D:\JARVIS Build\release: JARVIS-Setup-0.3.9.exe (SHA-256 818c310dde87e43a9ebf665ebff4c5445a0591ac6922e2e77e67026deb341a11), JARVIS-0.3.9-Windows.zip (installer, SHA256SUMS, notes, HOW-TO-INSTALL, hologram face files), RELEASE_NOTES.md.
- To publish (user, GitHub Desktop + github.com): push main (starts the Mac .dmg build in Actions); make release v0.3.9 on XotiicTechStudio/JARVIS-Releases with the .exe, SHA256SUMS.txt, the zip, the .dmg and SHA256SUMS-macOS.txt as assets (the in-app updater needs the bare .exe/.dmg and a SHA256SUMS asset), RELEASE_NOTES.md as the text. Discord post: docs/release/DISCORD_ANNOUNCEMENT_v0.3.9.md.
- Robot rig source: packaging/blender/rig_xtech.py (run in Blender's console), .blend in D:\JARVIS Build\blender.

## On hold (user, 2026-12-15)
Agents doing real work + J-COINS, Bot Lab, Stock Lab: don't start these until the user says so.

## TODO, in the user's order
1. **"forget" tool:** JARVIS finds the memory; deleting waits for the user's approval (Risk.ASK),
   because only the user deletes memory.
2. **Storage-location setting:** the user picks the drive or folder where everything is stored, so it
   isn't on their main drive. Move the data safely, with a backup first.
3. **Smarter prompt + much ruder Bad mode + better listening:**
   - Bad mode = savage, heavy swearing, no filler or lectures, but still smart, using tools and the
     web.
   - Never dangerous PC actions (those stay enforced in code), and nothing that seriously hurts
     people.
   - Tune listening: mishearing and cutting in.
4. (live view DONE, see above) **Web page, still to do:** a **project planner** like the video
   (he plans a project: steps, parts, materials, timeline) and a "what he just did" overview;
   more animations. Original ask: cooler; a live view of what JARVIS is doing (web searches, pages opened, tool steps:
   real steps, no fake video); more animations; more things to do on the web.
5. **3D part design** (the user linked the video "I Built A Real Life Jarvis That Can Design Parts!",
   Naz Louis): JARVIS writes the model as code → STL file plus a 3D preview you can spin. Offline,
   free tools only; ask before installing anything big.

Later:
- Plugins that Claude or any brain writes (with approval), synced between Linked PCs so a change is
  made once and kept on both the Mac and the PC.
- The source download (see above).
- M6: agents doing real work. Stock Lab with real data, paper only. Music Studio. Linux.
- Rebuild the exe when features settle; update the public repo with the user's OK.

## Release 0.3.10 (built 2026-12-13)
- D:\JARVIS Build\release: JARVIS-Setup-0.3.10.exe (192 MB, SHA-256 bbcc1af7644243d8389c5248493ea15dbb71b3a6d42ad366159cb888dedc5bf2), SHA256SUMS.txt, RELEASE_NOTES.md. Smoke-tested: the built engine's Worlds server serves the Agent World (welcome card, planet, train), no console errors.
- Local main fast-forwarded to v3/phase-1-hq (23 commits ahead of origin/main). Pushing main starts the Mac .dmg build in Actions.
- NOT published yet: AGPL decision pending (Roamies draw tool in src/jarvis/visuals). Public exe needs complete source offered, or a build without visuals, or stay private.
- Discord post: docs/release/DISCORD_ANNOUNCEMENT_v0.3.10.md.

## Overnight 2026-12-13 (autonomous)
Read ROAMIES_FEATURE_PARITY.md, NEXT_ACTIONS.md, KNOWN_ISSUES.md, TRADING_ANALYSIS.md first.
- New: screen pointing (src/jarvis/screen, Views/ScreenMarks.cs), reminders (core/when.py,
  core/commitments.py, migration 0009), skills (core/skills.py), focus (core/focus.py), hotkeys +
  AskBar (Windows app), stock research (src/worlds/research.py, Lab > Research).
- Tests can't reach the real Worlds server any more (tests/conftest.py `_no_real_worlds`).
- Roamies reference clone: D:\CODE\Roamies-reference (read-only, 0.1.63).
- Nothing published. The 0.3.10 exe in D:\JARVIS Build\release predates all of this.
