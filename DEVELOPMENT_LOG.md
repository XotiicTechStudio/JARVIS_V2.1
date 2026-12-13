# Development log

## 2026-12-13 (overnight, autonomous)
- Exe rebuilt (local only). Agents: forgiving plans, any team works, task retries (same agent,
  then another), resume after restart. Cards draw on live.
- Trading: paper log analysed; research pipeline (src/worlds/research.py) + Lab > Research with
  Apply-only-if-passed. Findings in TRADING_ANALYSIS.md. Real bots untouched.
- Roamies parity started: checklist in ROAMIES_FEATURE_PARITY.md. Screen pointing (UI Automation +
  vision fallback, follows the control, guides step by step) with a click-through overlay in the
  Windows app.
- Scheduled agent jobs: reminder_save kind=job starts an Agent World job at its time (repeats too).
- Incident: while testing scheduled jobs, one test reached the user's running Worlds server
  (127.0.0.1:8765, using its sign-in file) and started a real job "sum up the tech news"
  (run f6f23e5077, 2026-12-13 06:13). It failed at once and changed nothing else; it is left in the
  job history (not deleted without the user's OK). Fixed: tests/conftest.py now gives every test an
  empty Worlds folder and a dead address; the rerun created no job.
