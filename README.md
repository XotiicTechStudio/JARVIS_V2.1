# J.A.R.V.I.S. (JARVIS_V2.1)

A local-first personal AI command center for Windows: voice and chat assistant, an agent team with a simulated J-COINS economy, a Bot Lab and a paper-only Stock Lab, in an animated HUD.

**Status:** M1 scaffold. The window opens; features arrive milestone by milestone (see `docs/ROADMAP.md`).

## Requirements
- Windows 10/11, 64-bit
- Python **3.11** (https://www.python.org/downloads/, tick "Add python.exe to PATH")
- Ollama (https://ollama.com/download) with the model: `ollama pull qwen2.5:7b` (~4.7 GB)
- NVIDIA GPU recommended (built for an RTX 3070, 8 GB)

## Install and run
```
install.bat   # checks Python and Ollama, creates .venv, installs dependencies, creates .env
run.bat       # starts JARVIS
```

## Develop
```
.venv\Scripts\python -m pytest          # tests
.venv\Scripts\python -m ruff check .    # lint
.venv\Scripts\python -m mypy            # type check
```

## Safety
- Secrets never go in code, `.env` or memory: API keys live in Windows Credential Manager.
- Stock Lab is **paper trading only**. J-COINS are simulated and have no real value.
- Risky actions (deleting files, installing software, sending messages…) wait in an approval queue for you.

## Docs
`docs/` holds the brief, plan, architecture, roadmap, decisions and progress. `research/` holds the M0 research.

## Licence and source

JARVIS is free software under the **GNU Affero General Public License v3.0** (`LICENSE`).
You may use it, change it for yourself and share it, as long as anything you share keeps the
same licence and comes with its source. It is AGPL because JARVIS includes code ported from
Roamies (AGPL-3.0); see `THIRD_PARTY_NOTICES.md` for that and the other projects it uses.

The complete source of each release is attached to that release as
`JARVIS-<version>-source.zip`. Made by XotiicTech, https://xotiictech.net.

