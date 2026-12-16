# Autonomous tasks (overnight 2026-12-13)

Order follows the user's overnight brief. [x] done and tested, [~] in progress, [ ] queued.

- [x] Rebuild the Windows exe from the final release commit (D:\JARVIS Build\release, local only)
- [x] Agents gave up at once ("couldn't plan: role must be one of ..."): forgiving plans, 3 tries,
      one-task fallback, any team works, missing manager/reviewer borrowed. Real job now passes.
- [x] JARVIS's cards draw out live like Roamies (engine sends drawing order + empty card;
      Windows app and web screen sweep the marks on). Web checked live in the browser.
- [x] Paper-trading research: TRADING_ANALYSIS.md, src/worlds/research.py, Lab > Research + Apply
- [x] Agent task retries (same agent, then another) and resume after restart
- [x] Research as a Lab button; apply only what passed
- [ ] Agent World shows real backend work live (task progress, retries) - audit for fake activity
- [ ] Full test suite, update records, commit

Not done on purpose (user's rule while away): no publishing, no public release, no source upload.
- [x] Roamies parity checklist (ROAMIES_FEATURE_PARITY.md)
- [x] Screen pointing + guide + Windows overlay
- [x] Persistent reminders and commitments
- [x] forget (approval), scheduled agent jobs
