# Autonomous tasks (overnight 2026-12-13)

Order follows the user's overnight brief. [x] done and tested, [~] in progress, [ ] queued.

- [x] Rebuild the Windows exe from the final release commit (D:\JARVIS Build\release, local only)
- [x] Agents gave up at once ("couldn't plan: role must be one of ..."): forgiving plans, 3 tries,
      one-task fallback, any team works, missing manager/reviewer borrowed. Real job now passes.
- [x] JARVIS's cards draw out live like Roamies (engine sends drawing order + empty card;
      Windows app and web screen sweep the marks on). Web checked live in the browser.
- [~] Paper-trading research: why bots lose (TRADING_ANALYSIS.md), every bot x 1/5/15-min bars
      through the honest exam (src/worlds/research.py), apply only what passes
- [ ] Supervisor: detect stalled agent runs, bounded retries, resume unfinished runs after restart
- [ ] Research as a JARVIS/Worlds job (button + scheduled), results saved, promotion only on pass
- [ ] Agent World shows real backend work live (task progress, retries) - audit for fake activity
- [ ] Full test suite, update records, commit

Not done on purpose (user's rule while away): no publishing, no public release, no source upload.
