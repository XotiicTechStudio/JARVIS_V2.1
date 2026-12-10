# JARVIS_V2.1: rules for Claude

Made with XVault Code Builder (desktop app). It is **not** starting from zero: read these first.

## Read before building
0. `docs/HANDOFF.md`: everything from earlier sessions (user, rules, what's done, TODO in order).
1. `PROJECT_BRIEF.md`: what the user asked for.
2. `docs/`: BRIEF, PLAN, ARCHITECTURE, ROADMAP, DECISIONS, PROGRESS, TEST_CHECKLIST.
3. The coding vault: `PROJECTS/JARVIS_V2.1/Playbook.md`, the matching `CODING GUIDE/` note and `WORKFLOWS/`.

## This kind of project
- Stack (chosen 2026-12-08, see docs/DECISIONS.md): Python 3.11 + PySide6 (Widgets) + QML for the
  animated HUD, SQLite, Ollama. Not the Tauri template default.
- Code lives in `src/jarvis/`, tests in `tests/`. Venv is `.venv` (created by `install.bat`).
- Test loop: `.venv\Scripts\python -m pytest`, `-m ruff check .`, `-m mypy`, then launch with `run.bat`.
  The venv `python.exe` is a launcher: the real app runs as a child process (find windows by title).
- Permissions are enforced in code (core/permissions), never in prompts. Paper trading only; J-COINS are simulated.
- Ship with `xcode-release`.

## How we work
- The xcode-new-project stages, with the user's OK at each gate. Small, tested steps.
- After every change: xcode-test-loop. Never say "works" without testing.
- Secrets only in `.env` (git-ignored) or the OS keychain. Validate every input.
- Ask before publishing, paid services, deleting files or big changes.
- **Save as you go:** after every finished step, update the checkpoint and docs/PROGRESS.md and
  commit. Usage can run out at any moment; a stop must lose at most one step.
- Keep this project backed up outside its folder (a private GitHub repo or another drive).
