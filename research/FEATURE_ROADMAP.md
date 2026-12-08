# JARVIS_V2.1: Feature roadmap (from research)

The build order is in `docs/ROADMAP.md`. This file maps the ideas found in research to the milestone where they land.

| Idea | Source | Milestone |
|---|---|---|
| 4-level tool risk policy: safe / monitor / ask / block | Personal Jarvis | M2.3 permission manager |
| Approval queue as resumable "interrupts"; JARVIS can't self-approve | LangGraph HITL, OpenClaw exec approvals | M2.3, M6 |
| Hash-chained append-only ledger | own design | M6.2 |
| Real-data-only reactor states driven by events | brief | M3.2 |
| Per-turn tool selection (send the 7B model only the tools that matter) | b1-loop/jarvis-desktop | M4.4 |
| Safe calculator (AST), app launcher without shell | old project review | M4.4 |
| FTS5 keyword search + sqlite-vec semantic search for memory | Hermes Agent, b1-loop | M4.3 |
| Barge-in: stop TTS as soon as the user speaks | b1-loop, RealtimeSTT | M5.3 |
| "hey jarvis" pretrained wake word; custom "Jarvis" model later | openWakeWord | M5.3 / after v1 |
| VAD from faster-whisper/openWakeWord (no PyTorch) | library check | M5.2 |
| Spoken confirmation before state-changing tools | b1-loop | M5 + M2.3 |
| Deterministic flows around LLM steps (research pipeline) | CrewAI Flows | M6.3 |
| Handoffs + guardrails on agent output | OpenAI Agents SDK | M6.1 |
| Leader/worker team (JARVIS leads) | AgentScope | M6 |
| Dry-run by default for bots that change files | freqtrade (dry-run), own rule | M7.3 |
| Pluggable fee and slippage models; Strategy `init/next`-style API | Lean, backtesting.py (idea only) | M8.2 |
| HTML tear sheets | quantstats | after v1 |
| Skills learned from experience, cron delivery to phone/Discord | Hermes Agent | after v1 |
| Custom-trained "Jarvis" wake word | openWakeWord Colab | after v1 |
| OCR (Tesseract vs Windows OCR), computer control | old project | after v1 |
