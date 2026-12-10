# J.A.R.V.I.S. on macOS and Linux

Status (2026-12-10): **CI tests and builds pass on real Mac and Linux machines; not yet tried by a person on a Mac or Linux PC.** Every part runs and
is tested on Windows, the macOS and Linux code paths have unit tests, and the GitHub workflow
tests and builds on real Mac and Linux machines. The first workflow run is the first real check.

## What you get

The Mac and Linux version is the same JARVIS engine (brain, memory, voice, Discord bot,
approvals) with the **web command center** as its screen, not the Windows app:

- **macOS:** `JARVIS.app` in a `.dmg`. It opens in its own window (Apple's WebKit).
- **Linux:** one `JARVIS-…-x86_64.AppImage` file. It opens in your browser.
- The page only listens on `127.0.0.1` (this computer). It needs a secret key that changes
  every launch, and other websites can't talk to it.

## Making the builds (free)

1. Push the private source repo to GitHub with GitHub Desktop.
2. On github.com, open the repo, then **Actions** → **Mac and Linux builds** → **Run workflow**.
3. When it's green (about 20–30 min), open the run. Under **Artifacts** download
   `JARVIS-macOS` and `JARVIS-Linux`. Each zip holds the app and its SHA-256 checksum.

Pushing a tag like `v0.3.4` also starts it. Nothing gets published by itself.

## Install on a Mac

1. Install **Ollama** from ollama.com and pull a model, for example `ollama pull qwen3:8b`.
2. Open the `.dmg` and drag **JARVIS** onto **Applications**.
3. The first time only: **right-click JARVIS → Open → Open**. The app is signed for free
   ("ad-hoc"), not with a paid Apple developer account, so macOS asks once. On macOS 15+, if
   that doesn't show an Open button: System Settings → Privacy & Security → **Open Anyway**.
4. Allow the microphone when macOS asks (for the wake word and voice).

Data lives in `~/Library/Application Support/JARVIS`. Files and screenshots go in
`~/Documents/JARVIS Files`.

## Install on Linux

1. Install Ollama (`curl -fsSL https://ollama.com/install.sh | sh`) and pull a model.
2. `chmod +x JARVIS-*.AppImage` then run it. Older systems may need `libfuse2`.
3. For the voice: `libportaudio2`. For volume and music keys: `pactl` (PulseAudio/PipeWire) and
   `playerctl`.

Data lives in `~/.local/share/jarvis`.

## What works where

| Feature | Windows | macOS | Linux |
|---|---|---|---|
| Chat, memory, approvals, assistant, Discord page | ✔ | ✔ | ✔ |
| Voice (wake word, speech, spoken replies) | ✔ | ✔ (mic permission) | ✔ (PortAudio) |
| Discord bot incl. encrypted calls | ✔ | ✔ | ✔ |
| Open apps (fixed list per system), websites, search | ✔ | ✔ | ✔ |
| Volume, music keys | ✔ | ✔ (Music/Spotify) | ✔ (pactl, playerctl) |
| Lock, sleep, restart/shutdown (needs your OK) | ✔ | ✔ (macOS asks too) | ✔ (loginctl, systemctl) |
| Hearing PC audio (Discord calls through the PC) | ✔ | needs BlackHole* | ✔ (PulseAudio monitor) |
| Full PC control (mouse, keyboard, screen) | ✔ | ✔ (Accessibility, Screen Recording) | ✔ (X11 + xdotool) |
| Game mode (frees the GPU for games) | ✔ | ✔ | ✔ |
| In-app updates | ✔ | download the new build | download the new build |

\* macOS can't record what it plays without a loopback device such as BlackHole (free). The
Discord bot hears calls directly, so most people don't need this.

When something isn't available, JARVIS says "Not done: …" with the reason. It doesn't pretend.

## Run from source (any system)

```
python3.11 -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[web]"
python -m jarvis.web            # own window (pywebview) or the browser
python -m jarvis.web --browser  # always the browser
```
