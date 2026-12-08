# J.A.R.V.I.S. (JARVIS_V2.1): project status

Updated: 2026-12-08. Full history: `docs/PROGRESS.md`. Plan: `docs/ROADMAP.md`.

## Working and tested
| Area | What works | Tests |
|---|---|---|
| Install / run | `install.bat` (checks Python + Ollama, venv, deps, .env), `run.bat` | ran end to end |
| Settings / logging | validated `.env` settings; JSON log files with secret redaction | unit tests |
| Database | SQLite (WAL), Alembic migrations, single writer thread (no lost updates under 200 concurrent writes) | unit tests |
| Security core | user-only permission grants; SAFE/MONITOR/ASK/BLOCK risk levels; sensitive actions always need approval; JARVIS can't approve itself; hash-chained append-only audit log with tamper detection | 17 tests |
| HUD shell | navy/cyan theme, navigation for all 14 brief sections (+ Approvals), header with live core/audit status and clock; unbuilt sections say which milestone brings them and show no data | UI tests + screenshots |
| Presence | 8 states (idle, listening, thinking, speaking, working, delegating, warning, error) derived from real events only (e.g. a pending approval -> WARNING) | unit + UI tests |
| Reactor | QML arc reactor: tick ring, rotating arcs, coils, glowing core; colour/speed per state; voice waveform ring tied to the real audio level | QML load tests + screenshots |
| System metrics | live CPU, RAM, GPU load/VRAM/temperature/power (NVIDIA), drives, network, uptime, top processes; Home tiles + System Monitor page with load history; presence WARNING on real pressure; unreadable sensors (CPU temp on Windows) say "unavailable" | 9 tests + screenshots |
| Notifications | real alerts (approval needed, audit chain broken, system pressure) stored + shown in the header ALERTS popup; tray icon; Windows pop-ups for warning+ | 4 tests |
| Approvals page | requests with details and countdown; Approve/Reject act as you (agents/JARVIS cannot); decided history; nav badge | 2 tests + screenshots |
| Activity Log page | full audit trail, search + outcome filter, chain verified each time the page opens | 2 tests + screenshots |
| Models | live Ollama status in header/Home; Settings > Models: installed models, GPU memory, switch (remembered, audited), live speed test; one generation at a time | 8 tests (1 live) |
| Chat | JARVIS Chat page: conversations saved on this PC, streaming replies (~55 tok/s), stop button, JARVIS persona that admits what it can't do yet | 9 tests (1 live) |
| Holographic JARVIS | original procedural male bust of light strands (glow, flowing light, breathing, particles), same states; transformation animation reactor <-> human (spin-up, shockwave, scan-line materialise / dissolve) | geometry + transformation tests + frame captures |

## Not built yet (by milestone)
- M4.3 memory, M4.4 tool registry (incl. "switch to human form" command)
- M5 voice (wake word "hey jarvis", push-to-talk, STT, TTS, barge-in)
- M6 agents + J-COINS economy; M7 Bot Lab; M8 Stock Lab (paper only)
- After v1: marketplace, virtual office, computer control, more cloud providers

## Known limits
- CPU temperature: Windows gives no reading without admin tools, so it shows "unavailable".
- Instagram reels: only captions were readable logged-out; videos not viewed.
- Wake word ships as "hey jarvis" (pretrained); plain "Jarvis" needs a custom model later.
- No off-machine backup yet (private GitHub repo pending the user's OK).
