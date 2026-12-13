# Master implementation prompt for Claude Code
You are the lead architect, AI engineer, 3D developer, UI designer and QA engineer. Upgrade JARVIS_V2.1 into a persistent interactive 3D AI company where every robot represents actual work. No fake functionality, activity, progress, analytics or dead buttons. Preserve working systems.

## Phase 0 — Audit
Inspect README.md, CLAUDE.md, PROJECT_AUDIT.md, PROJECT_STATUS.md, PROJECT_BRIEF.md, NEXT_STEPS.md, docs/, src/jarvis/, src/worlds/, desktop/, tests/ where present. Inspect implementations, run baseline tests, record commit and create JARVIS_V3_MASTER_PLAN.md with architecture, missing/broken features, contradictions, migration and acceptance tests. Do not overwrite existing rules without reconciling them.

## Phase 1 — Genuine 3D headquarters
Build Three.js world first with explicitly labeled demo data. Preserve Python backend. Create executive command center, software development, media factory, research, cybersecurity, paper trading, automation, agent lab, charging area, server room, meeting rooms, storage and delivery. Dark metallic industrial architecture, glass walls, professional lighting, detailed workstations and animated screens. Avoid generic cube/low-poly tycoon appearance. First/third-person, free/orbit camera, click focus, teleportation, doors, minimap, fullscreen, graphics settings, object/agent selection, smooth transitions and world persistence. Demonstrate a usable world before integrating more services.

## Phase 2 — Robots
Use rigged white/black XTech humanoid GLB with glossy visor, articulated limbs, shared animation mixer, smooth blends and obstacle-aware navigation. Idle, walk, run, sit, type, think, inspect, communicate, charge, warn, wait, complete, offline. Every robot maps to a persistent agent. No random activity presented as real work. Idle at charger; assigned walks to bench; coding types; research uses terminal; communication meets another agent; approval waves; rendering operates machine; error warns; complete delivers artifact; offline powers down. Clicking opens real agent details: name, role, model, assignment, verified progress, runtime, files, test results, logs and controls. Show unknown values as unknown.

## Phase 3 — Persistent agents
Unique ID, name, role, department, model, personality, instructions, memory, private workspace, permissions, versioned skills, task/performance history, token/cost budgets, assignment, supervisor, runtime state, logs and artifacts. Survive restart. Agent Studio supports create/edit/pause/restart/duplicate/archive. Use 30 role templates (see roster), not 30 simultaneous model processes.

## Phase 4 — Multi-agent execution
Extend existing runtime: planning, dependency graphs, delegation, messaging, shared project and private agent memory, priorities, resource-aware parallelism, retries, timeouts, cancellation, checkpoints, approvals and independent verification. Persistent recoverable queue. Completion requires actual artifacts/tests, not model claims. Use task leases and idempotent actions to prevent duplicate execution.

## Phase 5 — JARVIS executive manager
Understand request, choose departments, create project, break into tasks, assign agents, monitor, request approvals, verify, deliver artifacts, save history. Voice/text to JARVIS or individual agent. Explain what every agent is doing and why.

## Phase 6 — Department workflows
Development: repository inspection, coding, debugging, testing, review, documentation, packaging; isolated workspaces and Git branches. Content: implement the supplied original nine-station factory specification, two belts, 14 sample videos, review room, watcher, scripts, B-roll, recording, transcription, editing, approvals, scheduling, publishing and results; adapt Node services to existing architecture only after documenting interface compatibility. Test publishing only until explicit authorization. Security: authorized code auditing, dependencies, local monitoring and scoped sandbox labs. Trading: reuse paper broker, risk manager and backtester; paper only; distinguish replay/delayed/live data. Research: sources, fact checks, cited reports. Automation: schedules, local file processing and approved integrations.

## Phase 7 — Live synchronization
Authoritative backend events: agent created/state changed/offline; task assigned/started/progress/completed/failed; tool started/completed; artifact created; message sent; approval requested. WebSocket or existing SSE. Reconnect with snapshot and event sequence; no invented percentages or success. World reflects actual state.

## Phase 8 — Improvement
Reviewed versioned skill library, proposals for new skills/workflows/config, tests and rollback. No self-granted permissions or security changes. Measure real outcomes, execution time, resources and verification.

## Phase 9 — Local first
Service can continue after UI closes if running. Windows startup only with permission. Configurable storage, Windows Credential Manager or approved secure store, localhost default. Never expose credentials in code, Git, logs or screenshots. Reconcile original factory Unix permissions with Windows ACLs. No unauthorized publishing, spending, messaging, destructive actions or unrestricted shell access. Require scoped approval and enforce it in backend tools, not just prompts.

## Phase 10 — Performance
Target 60 FPS where hardware permits; measure rather than promise. Instancing, shared materials, atlases, LOD, frustum culling, optimized GLB, limited shadows, adjustable resolution, suspend hidden rendering. Monitor RAM/VRAM and limit heavy models/renders.

## Acceptance gate after EVERY phase
Start app, run relevant tests, demonstrate feature, capture screenshot/command output, list changed files and remaining issues, update plan, wait for user approval. No claiming completion without proof. No unrelated rewrites. Start with audit, then 3D world. Final product should feel like a real technology company managed by JARVIS.

## Proposed roster (30 roles)
Executive: CEO, manager, supervisor, project planner.
Development: Python developer, web developer, Roblox developer, debugger, QA tester.
Content: researcher, scriptwriter, video editor, thumbnail designer, publisher.
Security: security analyst, code auditor, system monitor.
Research: web researcher, fact checker, data analyst.
Trading: market analyst, strategy developer, risk manager, paper trading bot.
Operations: file manager, scheduler, automation engineer.
Agent Lab: agent creator, skills trainer, performance evaluator.

## Visual guidance
See visuals/HQ_concept.png and diagrams. The original factory specification defines exact station names, colors, interactions, API contracts and acceptance tests. Preserve those requirements unless an explicit migration decision is approved. Concept images are inspiration only, not production assets or proof of implementation.
