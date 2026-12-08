# JARVIS_V2.1: Progress

- 2026-12-08: project created with XVault Code Builder.
- 2026-12-08: Stage 1 Understand done; BRIEF filled; PLAN, ARCHITECTURE, ROADMAP, DECISIONS drafted.
- 2026-12-08: Plan **approved**. **M0 focused research done**: `research/RESEARCH.md`, `PROJECT_COMPARISON.md`, `FEATURE_ROADMAP.md`. PLAN updated with verified picks.
- 2026-12-08: **M1 scaffold done and tested.** User installed Python 3.11.9 + Ollama 0.40.21 (winget); qwen2.5:7b pulled (4.7 GB). Added pyproject (PySide6 6.12.1, qasync 0.28, pyqtgraph 0.14; dev: pytest, pytest-qt, ruff, mypy), `src/jarvis/app.py` (qasync loop) + `ui/main_window.py`, smoke tests, install.bat/run.bat, README, .gitignore/.gitattributes/.env.example; CLAUDE.md switched to the Python stack; git init + first commit.
  - Tests: install.bat ran end to end (venv, deps, .env, import check); pytest 4/4 (window shows, pyqtgraph on PySide6, qasync loop); ruff clean; mypy clean; real launch: window "J.A.R.V.I.S." 1440×900 visible, closes with exit 0, no stray processes.
- **Open:** private GitHub backup repo (needs the user's OK + GitHub Desktop, since `gh` is not installed).
- **Next exact action:** M2.1, config (pydantic-settings from .env), logging (rotating JSON files) and the async event bus, with tests.
