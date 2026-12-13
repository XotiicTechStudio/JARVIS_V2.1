# Roamies feature parity

Reference: KenKaiii/Roamies 0.1.63 (commit 8b90a2c), cloned read-only at D:\CODE\Roamies-reference.
Licence: AGPL-3.0; JARVIS is AGPL-3.0 too (commit cf1045a), ported code is noted in
THIRD_PARTY_NOTICES.md. Statuses: NOT STARTED, IN DEVELOPMENT, IMPLEMENTED, TESTED, VERIFIED,
BLOCKED. VERIFIED = working code, wired into the app, tested, and checked visually where it shows.

| # | Roamies feature | Roamies source | JARVIS equivalent | Status | Acceptance test |
|---|---|---|---|---|---|
| 1 | Draws answer cards (timeline, bars, table, flow, mind map, graph, list, note, quote, sources) | sidecar/draw.mjs, roamies/ink.js | src/jarvis/visuals (draw tool, ink.py) | VERIFIED | tests/test_visuals.py; cards checked in Windows snapshot, web page and a real Ollama chat |
| 2 | Cards draw on live, mark by mark | roamies/ink.js, pen.js | ink.py `_Rec` strokes + livecard.js + CardsPopup.DrawLive | TESTED (web VERIFIED in browser; WPF animation compiled, not watched) | test_visuals strokes test |
| 3 | Points at the exact control on screen (ring) | sidecar/pointing.mjs (shotMap, snapRect, rematch), hands-win read_window | src/jarvis/screen (UI Automation reader, find, snap, vision fallback) + Views/ScreenMarks.cs | TESTED; drawing VERIFIED in snapshot; live on-screen run not yet watched | tests/test_pointing.py (incl. the real UI Automation reader); screen-marks snapshot |
| 4 | Mark follows the control when the window moves | pointing.mjs rematch | Pointer._follow (re-reads every 1 s, moves the same mark id) | TESTED | test_a_mark_follows_its_control_and_clears |
| 5 | Step-by-step walkthrough, waits for each click | sidecar plan_steps, marks.mjs | Pointer.guide + screen_guide tool | TESTED | test_guide_waits_for_the_click_inside_each_step |
| 6 | Click-through overlay, multi-monitor, DPI scaling | src-tauri fullscreen.rs | ScreenMarks: WS_EX_TRANSPARENT/NOACTIVATE window per mark in physical px, per-monitor DPI | IMPLEMENTED (builds; not tried on a 2nd monitor) | place a mark on each monitor at 100% and 150% |
| 7 | Clear marks / cancel | marks.mjs | screen_clear tool, screen.clear event | TESTED | test_a_mark_follows_its_control_and_clears |
| 8 | Push-to-talk voice (hold keys) | voice.rs, speech.mjs | Ctrl+Alt+Space (Services/Hotkeys.cs): talk, or stop him mid-reply; wake word still works | IMPLEMENTED (builds; press-to-talk, ends on silence, not hold-to-talk) | press the keys in any app, speak -> reply |
| 9 | Type box beside the cursor (hotkey) | roamies/ask-bar.js | Ctrl+Alt+J: Views/AskBar.cs, a type box beside the mouse, reply streams under it | IMPLEMENTED; look VERIFIED in snapshot | hotkey opens it at the mouse; Enter -> reply; Esc closes |
| 10 | Spoken replies in a chosen voice (Fish Audio / Gemini, key in keychain) | fish.mjs, gemini.mjs, secrets.mjs | Piper/OS voices (free, existing) | PARTIAL (free voices only; paid keys need the user) | - |
| 11 | Reminders to the second, repeating ("every weekday at 9", "every 2 hours"), snooze | store.mjs, snooze.mjs (snooze: reminder_snooze, TESTED) | core/when.py, core/commitments.py, tools/reminders.py (reminder_save/list/update), migration 0009 | TESTED | tests/test_reminders.py: rules, monthly 31st, restart, missed ones ring once late |
| 12 | Remembers commitments ("I'll send it Friday") and follows up | remember_commitment, list/update_commitment | kind=commitment in the same store (nudged when due, open until done) | TESTED | test_reminders_ring_once_repeat_and_survive_a_restart |
| 13 | Memory: remember / forget facts | forget_fact | recall shows #ids; forget tool (needs the user's approval + exact text) | TESTED | test_forget_needs_approval_and_the_exact_text |
| 14 | Opens apps, sites, files; clicks/types in other apps (opt-in) | act_in_app, open, window_control | open_app, open_any_app, mouse_click, type_text, focus_window (behind PC control) | IMPLEMENTED (existing) | existing tests |
| 15 | Scheduled background jobs ("every weekday at 8 sum up the news") | jobs.mjs, schedule_job | reminder_save kind=job -> agent_job at its time, repeats | TESTED | test_a_scheduled_job_starts_the_agent_team_at_its_time |
| 16 | Background agents you can message, stop, get reports from | agents.mjs, send/tell/stop_agent, agent_report | Agent World (team runs, retries, resume) | IMPLEMENTED (different shape) | tests/test_agents.py, test_agent_world.py |
| 17 | Skills: install, save "how to do this", use | skills.mjs | core/skills.py + tools/skills.py: howto_list/howto_read, skill_save, skill_forget (approval); keys blanked. Install-from-link not taken (installs from the internet) | TESTED | tests/test_skills.py |
| 18 | Connections (MCP servers, ask first) | mcp.mjs | none | NOT STARTED (needs care: installs + keys) | - |
| 19 | Focus mode (start/stop focus) | focus.mjs | core/focus.py + tools/focus.py: block 5-240 min, front window every 20 s, nudge after 2 looks, max every 3 min, spoken summary at the end | TESTED | tests/test_focus.py (incl. the real front-window reader) |
| 20 | Several AI providers / sign-ins (Claude, ChatGPT, Gemini, Grok, local) | providers.mjs, models.mjs, local.mjs | Ollama + cloud brains (existing) | PARTIAL | - |
| 21 | Panel: what it's doing, what it remembers, all settings | showcase/panel | JARVIS app pages (existing) | PARTIAL | - |
| 22 | Living desktop character | roamies/world.js, people.js, 12-sidekick.js | ui/desktop/pet.py (existing pet) | PARTIAL | - |
| 23 | Tool animations ("shows its work") | roamies/agent-tools.js | chat tool status lines | PARTIAL | - |
| 24 | Self-update, signature-checked | tauri updater | update check (existing, manual install) | PARTIAL | - |
| 25 | See a photo / file | see_photo, read_file | look_at_screen, read_file | IMPLEMENTED (existing) | - |

Not taken on purpose: Roamies' paid voices and cloud sign-ins stay optional (free options are the
default, per the user); MCP install-by-asking waits for the user's OK (it installs software).

Also done (from the user's earlier list): Discord answers when someone says 'jarvis' (switch, needs Message Content Intent in the Developer Portal); free pictures with make_image (Pollinations) in chat and on Discord. TESTED (tests/test_images.py, tests/test_discord_text.py, live picture check).
