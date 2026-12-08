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
- **Next exact action:** M3.4 notifications (in-app + tray + toast), Activity Log page, Approvals page.
