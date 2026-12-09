# Morning report: Mac + Linux support (overnight 2026-12-09 → 10)

Short version: JARVIS now has a **web command center** that works (I tested it on your PC), an
**engine that can run on macOS and Linux**, and a **free GitHub workflow** that builds the Mac
`.dmg` and the Linux AppImage. **I haven't run it on a real Mac or Linux machine yet.** That
happens on GitHub's machines once you push and press Run workflow. Nothing was published or
pushed, and nothing in your installed JARVIS or your data was touched.

## What was done and tested

### 1. Web command center (`python -m jarvis.web`)
The screen for Mac and Linux. It also runs on Windows.
- Pages:
  - **Home:** the arc reactor drawn live and pulsing with his real voice, with the thinking sweep, wake shockwave and sparks. Also live CPU/RAM/GPU/VRAM, the start-up log and quick ask.
  - **Chat:** streams the answer.
  - **Approvals:** Approve or Deny.
  - **Memory:** search, add, delete.
  - **Discord:** stats and live feed.
  - **Assistant:** name, personality, voice.
  - **System:** AI brain, voice, activity log.
  - **Talk** and **Mute** buttons.
- Security:
  - It only listens on 127.0.0.1.
  - It needs a new secret key every launch (HttpOnly, SameSite=Strict cookie).
  - Other websites are refused: Origin check, Host check (against DNS rebinding) and CSP with `frame-ancestors 'none'`.
  - Engine text is always shown as text, never as HTML.
  - Messages are limited to 64 KB.
- **Tested:** in the browser on a *copy* of your data (no Discord token, quiet start-up):
  - all 7 pages showed real data;
  - I asked "what is 2+2?" and he answered "Four." through Ollama.
- Automated tests (`tests/test_web.py`): no key → 403, wrong key → 403, evil origin → 403, wrong host → 403, a message round trip, start-up replay for late pages.

### 2. Engine on macOS and Linux
- New `src/jarvis/system/desktop.py`, the one place that touches the OS:
  - open, lock, sleep, restart/shutdown, volume and music keys for each system;
  - always fixed argument lists, never a shell;
  - a missing tool gives "Not done: …", never a guess.
- Per-system **allow-lists** of apps. JARVIS still can't start anything that isn't on the list.
- Power actions still need **your** approval. JARVIS can't approve himself, and that test still passes.
- Full PC control (mouse/keyboard/screen) and the setup.exe updater stay **Windows-only**. On Mac/Linux they're switched off with a reason, not faked.
- Data folders:
  - macOS `~/Library/Application Support/JARVIS`;
  - Linux `~/.local/share/jarvis`;
  - Windows is unchanged (D:).
- Ollama is found in its usual Mac and Linux locations. On a Mac, its own app is started.
- **Tested:** `tests/test_desktop.py` runs the exact Mac and Linux commands with a fake runner, plus the "tool missing" and "bad action" cases.

### 3. Packaging (free)
- `packaging/jarvis-web.spec` → `JARVIS.app` (with the microphone permission text) or a Linux folder. Plus a `.icns` icon.
- `.github/workflows/build-mac-linux.yml`, run by hand or on a `v*` tag:
  - tests on macOS 14 and Ubuntu 22.04;
  - builds an ad-hoc signed `.dmg` and an AppImage;
  - **smoke-tests** that each app starts and serves its page;
  - writes SHA-256 files.
  - It uses no secrets and publishes nothing.
- **Tested:** I built the same recipe on Windows and ran the packed app:
  - it started and served the page;
  - its engine answered hello, metrics, models and voice status over the WebSocket.

## Test results
- `pytest`: **259 passed** (Windows, whole suite, about 5 min). Plus the newer desktop/tool tests (13 passed) after the last edits.
- `ruff check .`: clean. `mypy`: no issues in 116 files.

## Bugs fixed on the way
- **Important, found while checking the commits:** `.gitignore` had `models/` (meant for
  downloaded AI models), and it also matched **`src/jarvis/models/`**. The whole AI-brain
  package (Ollama client, model router, advisor, launcher, catalog) had **never been in git**,
  so your GitHub backup was missing it and a fresh copy couldn't run. The runtime folders are
  now matched only at the project root (`/data/`, `/logs/`, `/reports/`, `/models/`, still
  ignored), and the 7 files are committed. Nothing secret is in them.
- The web page sent the wrong field for deleting a memory (`memory_id` → `id`). Fixed before testing.
- The web page expected an object from `chat.new`, but it returns the number. Fixed.
- The launch link was stuck in Python's output buffer when written to a file. Now flushed.
- The Mute button didn't show the saved mute state on page load. `voice.status` now includes `muted`.
- A packed Mac/Linux app would have tried to save data in `/`, which isn't writable. Now it uses the per-user folders.

## Files
- **New:**
  - `src/jarvis/web/__init__.py`, `server.py`, `__main__.py`
  - `static/index.html`, `static/style.css`, `static/app.js`
  - `src/jarvis/system/desktop.py`
  - `tests/test_web.py`, `tests/test_desktop.py`
  - `packaging/jarvis-web.spec`, `packaging/web_main.py`, `packaging/jarvis.icns`
  - `.github/workflows/build-mac-linux.yml`
  - `docs/MAC_LINUX.md`, this report
- **Changed:**
  - `src/jarvis/engine.py` (`start_engine`/`stop_engine`; the updater refuses on Mac/Linux)
  - `src/jarvis/tools/pc.py` (uses the OS layer)
  - `src/jarvis/services.py` (desktop control on Windows only)
  - `src/jarvis/config/settings.py` (Mac/Linux folders)
  - `src/jarvis/voice/listener.py`, `src/jarvis/voice/service.py`
  - `src/jarvis/models/launcher.py`, `src/jarvis/models/advisor.py`
  - `tests/test_tools.py`, `pyproject.toml` (aiohttp, `web` extra with pywebview)
  - `docs/PROGRESS.md`, `.gitignore` (root-only runtime folders)
  - **Now in git for the first time:** `src/jarvis/models/` (7 files)
- **Commits:**
  - `aee82d0` web command center;
  - `38c84d9` cross-platform engine;
  - `284b92c` packaging;
  - plus the docs commit.

## Not done yet / blockers (honest)
1. **I haven't run it on a real Mac or Linux PC.** The first workflow run will show what breaks. The most likely spot is a voice library without a Mac or Linux build.
2. **Needs you:** push the private repo in GitHub Desktop, then Actions → *Mac and Linux builds* → **Run workflow**. I can't push (no GitHub login here).
3. **macOS warning on first open:** free signing means right-click → Open once. Removing that needs a paid Apple developer account. I didn't sign up for anything.
4. **Not on Mac/Linux yet:** full PC control, game mode and in-app updates. Hearing PC audio on a Mac needs BlackHole.
5. **pywebview** (the Mac app window) is only installed by the Mac build, not in your Windows venv, so on Windows the command center opens in your browser.
6. The other overnight list items weren't started: music studio, talking avatar, cross-device sharing. Mac/Linux was the job, and I'd rather ship it tested than start five things half-done.
7. Next release would be **v0.3.4**. Version numbers weren't changed, and nothing was published.

## How to launch
- **Windows app, as before:** `run.bat`, or the installed JARVIS.
- **The new command center on Windows** (from `D:\CODE\JARVIS_V2.1`):
  `.venv\Scripts\python -m jarvis.web --browser`
  It uses this folder's dev data (which has your Discord token in its `.env`), not the installed
  JARVIS's data. Close any other JARVIS first so the Discord bot doesn't log in twice.
- **Mac/Linux:** see `docs/MAC_LINUX.md`.
