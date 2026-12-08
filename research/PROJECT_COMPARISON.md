# JARVIS_V2.1: Project comparison

GitHub API data as of 2026-12-08 (stars rounded). "Borrow" means an idea or pattern only. No code is copied.

## JARVIS-style assistants
| Project | Licence | Stars | Last push | Stack | Worth borrowing | Limits |
|---|---|---|---|---|---|---|
| csells/awesome-jarvis | CC0 | 13 | 2026-11 | link list | Checklist by layer: wake word, VAD, STT, TTS, agents, mission control | Not an app. Its scorecards are unverified |
| Dodaios "Personal Jarvis" (forks: gauravambare/Gaurav-jarvis, tbckdev/PersonalJarvis) | Apache-2 | 487 (parent) | 2026-12 | Desktop app; UI toolkit not named in the README | safe/monitor/ask/block tool-risk policy, coding-agent panes, routines, memory wiki | Large multi-platform app |
| b1-loop/jarvis-desktop | MIT | 0 | 2026-10 | C++20 audio/overlay + Python 3.12 agent; Ollama qwen2.5:7b | Native barge-in, per-turn tool selection for small models, spoken confirmations, SQLite FTS5 + Chroma memory | Heavy native build (MSVC, CMake, pybind11) |
| openclaw/openclaw | MIT | ~396k | 2026-12 | TypeScript gateway + apps | Gateway as control plane, exec approvals, sender pairing | Node monorepo. Tools run on the host unless sandboxed |
| NousResearch/hermes-agent | MIT per README (API: Other) | ~269k | 2026-12 | Python CLI/TUI + gateway | Skills from experience, FTS5 search, cron, subagents, approvals | Py 3.14 + Node. Huge repo |

## Agent frameworks
| Framework | Licence | Stars | Status | Good at | Why not as our core |
|---|---|---|---|---|---|
| CrewAI | MIT | ~62k | active | Role crews + Flows | Telemetry on by default, heavy deps |
| LangGraph | MIT | ~46k | active | Durable graphs, checkpoints, HITL interrupts | Low-level. LangChain ecosystem weight |
| MS Agent Framework | MIT | 234 | active | Workflow patterns, checkpointing, OTel | Azure-first quickstart, young |
| AutoGen | MIT code | ~62k | **archived** | — | Unmaintained |
| CAMEL | Apache-2 | ~18k | active | Workforce, role-play | Research-oriented, large install |
| AgentVerse | Apache-2 | ~5k | **stale** (2024-09) | Simulations | Stale |
| AgentScope | Apache-2 | ~37k | active | Leader/worker, HITL, voice agent | Wide surface, DashScope-centred examples |
| smolagents | Apache-2 | ~31k | active | Code-as-action | Local executor is not a sandbox |
| OpenAI Agents SDK | MIT | ~31k | active | Handoffs, guardrails, tracing, voice | OpenAI-centred. Sandbox client not on Windows |

## Finance tools
| Tool | Licence | Use |
|---|---|---|
| yfinance | Apache-2 | ✅ data source (unofficial; cache it) |
| quantstats | Apache-2 | optional tear sheets later |
| backtesting.py | **AGPL-3** | API idea only |
| vectorbt | Apache-2 + **Commons Clause** | not used |
| freqtrade | GPL-3 | dry-run-by-default idea (crypto-focused) |
| QuantConnect Lean | Apache-2 | pluggable fee/slippage/portfolio models idea (.NET, heavy) |

## Result
No single project fits: local Windows + Python + PySide6 + a credit economy + strict approvals. We build our own small core and borrow the patterns listed in `RESEARCH.md` §4.
