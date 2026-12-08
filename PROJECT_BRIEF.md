# JARVIS_V2.1

Type: Desktop app · Default stack: Tauri 2 + React + TypeScript (ask before changing) · Created with XVault Code Builder on 2026-12-08

## The idea
# PROJECT: J.A.R.V.I.S. — THE PERSONAL AI OPERATING SYSTEM

You are my principal software architect, senior Python engineer, AI engineer, UI/UX designer, automation engineer and research engineer.

Your mission is to build me an extremely advanced personal AI assistant inspired by the best JARVIS systems, autonomous AI agents, AI employee simulations, futuristic desktop assistants and Python automation bots.

I do NOT want a basic chatbot with a microphone.

I want a complete, modular, extensible personal AI operating system that feels like having my own digital company running on my computer.

The project should combine the best ideas from existing open-source JARVIS projects, AI agent systems, autonomous agent simulations, desktop assistants, coding agents, financial research bots and traditional Python automation.

The system's name is:

**J.A.R.V.I.S. — Just A Rather Very Intelligent System**

Give it a sophisticated personality, a recognizable identity, an amazing interface and genuine capabilities.

---

# 1. FIRST: RESEARCH EVERYTHING

Before writing code, perform extensive research.

I supplied these Instagram videos as visual and feature inspiration:

https://www.instagram.com/reel/De98zvGToP7/

https://www.instagram.com/reel/DgAp2umRYWT/

https://www.instagram.com/reel/DgrxH4oMUVU/

https://www.instagram.com/reel/DeosZ3QSd0X/

https://www.instagram.com/reel/DgXy6AstT_b/

Additional video, specifically for the Python bots:

https://www.instagram.com/reel/DeCk2UugeNF/

Investigate every link. If Instagram blocks automated access, use alternative publicly available information, indexed descriptions, creator profiles, reposts or ask me for the original video. Never invent what a video contains.

Research additional projects on:

- GitHub
- Reddit
- YouTube
- TikTok
- Instagram
- Hugging Face
- Open-source AI communities
- Python automation communities

Investigate projects including:

- Personal Jarvis
- Jarvis Desktop
- OpenClaw
- Hermes Agent
- CrewAI
- LangGraph
- Microsoft Agent Framework
- AutoGen
- CAMEL-AI
- AgentVerse
- AgentScope
- smolagents
- OpenAI Agents SDK
- Other interesting autonomous agent projects

GitHub starting points:

https://github.com/csells/awesome-jarvis

https://github.com/gauravambare/Gaurav-jarvis

https://github.com/tbckdev/PersonalJarvis

https://github.com/b1-loop/jarvis-desktop

https://github.com/crewAIInc/crewAI

https://github.com/langchain-ai/langgraph

For each interesting project:

1. Examine its README.
2. Inspect its architecture.
3. Examine relevant source code.
4. Identify its most impressive capabilities.
5. Check whether it is maintained.
6. Check dependencies and licenses.
7. Identify features worth adapting.
8. Identify limitations and potential security issues.

Do not blindly copy entire projects.

Build original integrations and use existing libraries where appropriate.

Create:

research/RESEARCH.md

research/PROJECT_COMPARISON.md

research/FEATURE_ROADMAP.md

Document the research and explain your architecture choices before major implementation.

# 2. MY COMPUTER AND EXISTING ENVIRONMENT

Design around my actual computer.

Known hardware:

- Windows 10/11 desktop.
- NVIDIA GeForce RTX 3070.
- Python 3.11 currently installed.
- Ollama installed.
- Main local model: qwen2.5:7b.
- PySide6 available for desktop UI development.
- Existing experience with Python desktop assistants.

My previous JARVIS project used:

D:\CODE\JARVIS_PRO_REAL\

It included:

- PySide6 interface.
- Ollama integration.
- Qwen2.5:7b.
- pyttsx3.
- Local memory.
- Tool loading.
- System monitoring.
- File management.
- Weather and news tools.
- Screenshot and OCR functionality.
- Application launching.
- Task management.
- Wake-word detection.

FIRST inspect the existing project if it exists.

Preserve useful functionality, working modules and existing configurations.

Do not destroy or overwrite my existing project without permission.

If starting fresh, create a clean project in a new directory.

The application should support:

- Local AI through Ollama.
- Optional cloud AI providers.
- Switching models.
- Multiple models assigned to different agents.
- Offline functionality where practical.
- GPU acceleration where supported.
- CPU fallback.

Do not require expensive subscriptions for basic functionality.

# 3. THE MAIN JARVIS ASSISTANT

JARVIS is the central intelligence and administrator.

He should have a consistent personality.

Personality:

- Intelligent.
- Professional.
- Confident.
- Slightly witty.
- Calm under pressure.
- Conversational.
- Proactive without being annoying.
- Capable of disagreeing with bad ideas.
- Capable of admitting mistakes.
- Never pretends to have completed something it has not done.

He should feel like a real personal assistant rather than a generic chatbot.

## Voice

Implement:

- Wake word: "Jarvis".
- Push-to-talk.
- Continuous listening mode.
- Natural speech recognition.
- Natural text-to-speech.
- Interruptible speech.
- Voice activity detection.
- Conversation mode.
- Streaming responses.
- Configurable voice.
- Adjustable speaking speed.
- Optional ElevenLabs integration.
- Local TTS fallback.

The wake word should be configurable.

JARVIS should be able to speak while performing tasks.

Example:

"Good morning. I've completed your overnight system checks. Your research agent has found three interesting projects, and your market scanner has generated two new paper-trading signals."

## Voice personality

Give him natural responses.

Examples:

"Certainly."

"On it."

"I've delegated that to the research department."

"That task is taking longer than expected. I've assigned another agent to investigate."

"Sir, I would recommend against that approach."

Avoid repeating the same robotic phrases.

# 4. THE FUTURISTIC DESKTOP INTERFACE

This is extremely important.

I want a beautiful, futuristic, professional JARVIS-style desktop experience.

Use PySide6 for the native desktop application.

Visual direction:

- Dark futuristic interface.
- Deep navy and black backgrounds.
- Electric blue accents.
- Cyan lighting.
- Subtle red warning indicators.
- Animated circular reactor/core.
- Glass-like panels.
- Smooth transitions.
- Live system visualizations.
- Beautiful charts.
- Animated status indicators.
- Custom typography.
- Professional spacing.

Do not use a basic Tkinter-looking interface.

Do not make it look like a generic admin dashboard.

Create an interface that looks like an advanced AI command center.

## Main interface

Create these sections:

1. HOME
2. JARVIS CHAT
3. AGENT HQ
4. AGENT ECONOMY
5. BOT LAB
6. STOCK LAB
7. AUTOMATIONS
8. SYSTEM MONITOR
9. FILE MANAGER
10. MEMORY
11. RESEARCH CENTER
12. TASK MANAGER
13. SETTINGS
14. ACTIVITY LOG

## Home dashboard

Display:

- JARVIS status.
- Current model.
- CPU usage.
- GPU usage.
- RAM usage.
- VRAM usage when available.
- Temperature where available.
- Active agents.
- Running bots.
- Pending tasks.
- Completed tasks.
- Agent economy balance.
- Recent activities.
- Notifications.
- Current workload.

Everything must display actual application data.

Do not use fake statistics or decorative numbers.

## Animated JARVIS core

Create a visually impressive animated central reactor.

States:

- Idle.
- Listening.
- Thinking.
- Speaking.
- Working.
- Delegating.
- Warning.
- Error.

The reactor should react to voice and system activity.

Create subtle animations, glowing rings, waveform effects and particle effects.

Make it lightweight enough to run alongside local AI inference.

# 5. THE AGENT ECONOMY — THE MOST IMPORTANT FEATURE

I want my own miniature economy of AI agents.

Not just multiple chatbots with different names.

I want an actual simulated digital workforce.

Agents should have individual identities, responsibilities, memories, performance metrics, task histories, budgets and internal credits.

Think of a miniature AI company operating inside my computer.

## Economy concept

Create an internal currency.

Call it:

J-COINS

J-COINS are simulated internal credits.

They have NO real monetary value.

They cannot be withdrawn, deposited into real bank accounts or used as cryptocurrency.

Every agent receives:

- An initial wallet.
- A daily allowance.
- A task budget.
- A performance score.
- A spending history.
- An earning history.
- A reputation score.

## How agents earn credits

Agents can earn credits for:

- Completing tasks.
- Producing useful research.
- Finding verified information.
- Fixing approved bugs.
- Completing automation jobs.
- Discovering useful tools.
- Producing successful test results.
- Helping other agents.
- Completing scheduled assignments.

## How agents spend credits

Agents can spend credits on:

- Requesting additional compute resources.
- Requesting another agent's assistance.
- Purchasing internal task priority.
- Requesting additional research time.
- Requesting approved external API usage.
- Purchasing simulated upgrades.
- Requesting additional task capacity.

Every transaction must be recorded in an immutable-style transaction ledger.

The ledger should be append-only.

## Agent marketplace

Build a marketplace where agents can:

- Offer services.
- Request assistance.
- Bid for tasks.
- Negotiate task prices.
- Hire other agents using internal credits.
- Compete for assignments.
- Build reputation.
- Receive performance bonuses.

This should be a controlled simulation.

Agents cannot execute unlimited loops or spend unlimited credits.

JARVIS acts as the central administrator.

## Economy dashboard

Show:

- Total J-COINS.
- Individual agent wallets.
- Richest agents.
- Most productive agents.
- Most expensive agents.
- Completed contracts.
- Pending contracts.
- Recent transactions.
- Marketplace activity.
- Economy history.
- Daily earnings and expenses.

Add charts and a live transaction feed.

## Agent office / virtual world

I want a visual representation of the agents.

Create an optional animated virtual office.

Each agent should have:

- A workstation.
- A name.
- A role.
- An avatar.
- A current activity.
- An energy/workload indicator.
- A status.

Example statuses:

- Working.
- Researching.
- Coding.
- Collaborating.
- Waiting.
- Resting.
- Offline.

Agents should visibly move between conceptual work areas when their tasks change.

Do not let visual animations control actual task execution.

The real task state must come from the backend.

# 6. THE AGENT WORKFORCE

Start with these agents.

All agents must be genuinely functional.

## 1. JARVIS — Chief Executive / Orchestrator

Responsibilities:

- Understand user requests.
- Break down complex tasks.
- Assign work.
- Coordinate agents.
- Resolve disagreements.
- Review completed work.
- Monitor budgets.
- Maintain overall memory.
- Report to me.

## 2. ATLAS — Research Director

Responsibilities:

- Search the web.
- Research GitHub repositories.
- Investigate technologies.
- Compare products.
- Gather information.
- Produce reports.
- Find useful open-source projects.

## 3. NOVA — Coding Engineer

Responsibilities:

- Write Python code.
- Create projects.
- Debug errors.
- Review code.
- Run tests.
- Improve existing applications.
- Work with Git repositories.

Require approval before destructive changes.

## 4. ORACLE — Financial Research Analyst

Responsibilities:

- Research stock markets.
- Analyze company information.
- Monitor financial news.
- Identify market trends.
- Analyze historical data.
- Generate hypothetical trading strategies.
- Communicate findings to JARVIS.

This agent must not independently execute real-money trades.

## 5. SENTINEL — Security Officer

Responsibilities:

- Monitor application permissions.
- Detect suspicious processes.
- Inspect dependencies.
- Review security issues.
- Check agent tool permissions.
- Audit actions.
- Report potential vulnerabilities.

## 6. FORGE — Automation Engineer

Responsibilities:

- Create Python bots.
- Build scripts.
- Automate repetitive tasks.
- Create scheduled jobs.
- Maintain automation modules.
- Monitor bot health.

## 7. SCOUT — Intelligence Gatherer

Responsibilities:

- Monitor selected websites.
- Track updates.
- Find interesting projects.
- Monitor RSS feeds.
- Gather public information.
- Notify other agents of discoveries.

## 8. ARCHIVE — Memory Manager

Responsibilities:

- Organize long-term memory.
- Save important decisions.
- Retrieve relevant information.
- Remove duplicate information.
- Maintain project knowledge.
- Keep agent memories organized.

## 9. CRITIC — Quality Control

Responsibilities:

- Challenge weak ideas.
- Verify research.
- Review code.
- Evaluate agent results.
- Identify hallucinations.
- Test completed tasks.
- Reject incomplete work.

## 10. OVERSEER — Operations Manager

Responsibilities:

- Monitor workloads.
- Manage task queues.
- Identify idle agents.
- Manage schedules.
- Monitor resource usage.
- Report system problems.

Make it possible to create new agents through the interface.

Users should be able to define an agent's:

- Name.
- Role.
- Instructions.
- Personality.
- Model.
- Tools.
- Permissions.
- Memory.
- Budget.
- Schedule.

# 7. AGENT COMMUNICATION AND INTELLIGENCE

Agents must communicate through a structured internal messaging system.

Implement:

- Agent-to-agent messaging.
- Task delegation.
- Task acceptance.
- Task rejection.
- Progress updates.
- Result submissions.
- Review requests.
- Collaboration.
- Escalation to JARVIS.

Use structured messages.

Every task must have:

- Unique ID.
- Assigned agent.
- Description.
- Priority.
- Deadline.
- Budget.
- Status.
- Results.
- Logs.
- Creation time.
- Completion time.

Use a real task queue and persistent database.

Agents should not all run continuously.

Use event-driven execution, controlled scheduling and worker limits.

Create a supervisor that detects:

- Stuck agents.
- Repeated failures.
- Excessive token consumption.
- Infinite loops.
- Resource exhaustion.
- Conflicting tasks.

Allow agents to work in parallel where safe.

# 8. BOT LAB — A COLLECTION OF PYTHON BOTS

This is a separate major feature.

I want a place where JARVIS and I can create, manage, launch, stop, inspect and monitor Python bots.

These bots do not all need AI.

In fact, I want a mixture of:

- Traditional Python bots.
- Rule-based bots.
- API-powered bots.
- Scheduled automation bots.
- AI-powered bots.
- Hybrid bots.

AI should only be used where it genuinely improves the task.

## Initial bot collection

### System bots

1. System Monitor Bot.
2. CPU and GPU Monitor Bot.
3. Disk Space Monitor.
4. Process Monitor.
5. Network Monitor.
6. Internet Uptime Monitor.
7. Automatic Backup Bot.
8. File Organizer Bot.
9. Duplicate File Finder.
10. Log Analyzer Bot.

### Information bots

11. News Aggregator.
12. RSS Monitoring Bot.
13. GitHub Repository Watcher.
14. Website Change Detector.
15. Price Alert Bot.
16. Weather Monitoring Bot.
17. Research Collection Bot.
18. AI Trend Monitor.
19. Software Update Monitor.
20. Search and Notification Bot.

### Productivity bots

21. Task Reminder Bot.
22. Daily Report Generator.
23. Automatic File Renamer.
24. Document Organizer.
25. Download Manager.
26. Screenshot Organizer.
27. Project Backup Bot.
28. Folder Watcher.
29. Scheduled Script Runner.
30. Automation Workflow Bot.

### Financial bots

31. Stock Market Scanner.
32. Stock Price Alert Bot.
33. Technical Indicator Bot.
34. Portfolio Simulator.
35. Paper Trading Bot.
36. Market News Analyzer.
37. Strategy Backtesting Bot.
38. Market Volatility Monitor.
39. Stock Watchlist Bot.
40. Trading Performance Reporter.

These are initial ideas, not a limit.

Build the Bot Lab so that I can add unlimited bot definitions subject to available resources.

## Bot management interface

Each bot should have:

- Name.
- Description.
- Category.
- Version.
- Status.
- Runtime.
- Last execution.
- Next execution.
- Configuration.
- Logs.
- Performance.
- Error history.
- Start button.
- Stop button.
- Restart button.
- Edit button.

Bots must run in isolated processes where appropriate.

Implement timeouts, resource limits and safe shutdown.

Never let one crashed bot crash JARVIS.

# 9. STOCK LAB — PYTHON STOCK BOTS

This is a major independent module.

I want to experiment with different stock-market bots.

Some can use AI.

Others should use traditional mathematical or technical strategies.

The bots should research, test and compare strategies.

IMPORTANT: Start with historical backtesting and simulated paper trading only.

Do not implement real-money trading or real order execution.

## Stock bots

Create the following examples:

### Momentum Bot

Identifies assets showing momentum using historical prices and configurable indicators.

### Moving Average Bot

Tests moving-average crossover strategies.

### RSI Bot

Tests relative strength index strategies.

### MACD Bot

Tests MACD signals.

### Bollinger Bot

Tests Bollinger Band strategies.

### Mean Reversion Bot

Tests whether prices return toward a historical average.

### Breakout Bot

Looks for price breakouts and configurable confirmation conditions.

### Volatility Bot

Identifies changes in market volatility.

### News Research Bot

Collects public financial news and produces research summaries.

### AI Market Analyst

Uses an LLM to summarize research and explain market conditions.

### Strategy Competition Bot

Runs multiple strategy configurations against the same historical datasets and compares results.

## Stock Lab dashboard

Show:

- Watchlists.
- Stock prices.
- Price charts.
- Historical performance.
- Strategy signals.
- Backtest results.
- Paper portfolio.
- Simulated cash.
- Simulated positions.
- Profit and loss.
- Drawdown.
- Win rate.
- Number of trades.
- Fees.
- Slippage.
- Strategy comparison.

Never display simulated performance as actual returns.

## Research and backtesting tools

Investigate and select suitable libraries, including:

- yfinance for experimental historical market data.
- pandas.
- NumPy.
- vectorbt.
- backtesting.py.
- QuantStats.
- scikit-learn where useful.
- Other suitable tools discovered during research.

Potential reference repositories:

https://github.com/kernc/backtesting.py

https://github.com/ranaroussi/yfinance

https://github.com/polakowo/vectorbt

https://github.com/freqtrade/freqtrade

https://github.com/QuantConnect/Lean

Do not install everything automatically.

Choose tools based on their actual suitability, maintenance and licensing.

## Trading safety

Mandatory safeguards:

- Paper trading only.
- No real-money execution.
- No broker order placement.
- No withdrawal functionality.
- No real-money agent wallets.
- Never request real broker trading credentials.
- Simulate transaction fees.
- Simulate slippage.
- Prevent look-ahead bias.
- Separate training and testing data.
- Include out-of-sample validation.
- Report maximum drawdown.
- Detect overfitting.
- Clearly identify missing or delayed market data.

An attractive backtest is not proof that a strategy works.

# 10. JARVIS COMPUTER CONTROL

JARVIS should be able to interact with my Windows PC.

Implement permission-controlled tools for:

- Launching applications.
- Closing applications.
- Reading system information.
- Searching files.
- Creating folders.
- Organizing files.
- Reading supported documents.
- Taking screenshots.
- OCR.
- Clipboard operations.
- Keyboard input.
- Mouse input.
- Browser automation.
- Window management.
- Running Python scripts.
- Executing approved commands.
- Monitoring processes.

Use suitable libraries such as:

- psutil.
- pyautogui.
- pywinauto.
- mss.
- Pillow.
- OpenCV.
- pyperclip.
- Playwright.

Do not give every agent unrestricted access to the entire computer.

Create a central permission manager.

Require my confirmation for:

- Deleting files.
- Installing software.
- Changing system settings.
- Running unknown scripts.
- Sending messages.
- Uploading private files.
- Financially sensitive actions.
- Any destructive or irreversible operation.

Provide a visible approval queue.

# 11. MEMORY SYSTEM

Build a persistent memory system.

JARVIS should remember:

- Important conversations.
- Projects.
- User preferences.
- Completed tasks.
- Agent decisions.
- System configurations.
- Important discoveries.
- Previous errors.
- Ongoing work.

Implement:

- Short-term memory.
- Long-term memory.
- Agent-specific memory.
- Shared knowledge.
- Project memory.
- Searchable conversation history.
- Memory summaries.
- Duplicate detection.
- Memory cleanup.
- Memory export and import.

Use SQLite for structured application data.

Investigate a suitable local vector database for semantic retrieval.

Do not store passwords, API keys or private secrets in ordinary memory.

Every agent should have its own memory namespace and only access shared memories when permitted.

# 12. MODEL MANAGEMENT

Create a model management page.

Support Ollama first.

My default model:

qwen2.5:7b

Allow:

- Listing installed models.
- Pulling models with approval.
- Switching models.
- Testing models.
- Assigning models to agents.
- Configuring temperatures.
- Configuring context lengths.
- Monitoring inference performance.
- Checking GPU usage.

Support optional providers through modular adapters.

Potential providers:

- Ollama.
- Anthropic.
- OpenAI.
- Google Gemini.
- OpenRouter.
- Compatible local OpenAI API servers.

Do not hardcode API keys.

Use environment variables and secure credential storage.

A lightweight local model should handle simple tasks.

More capable models can be assigned to difficult research, coding and planning tasks.

# 13. RESEARCH CENTER

Create a central research workspace.

JARVIS should be able to request research from ATLAS.

Example:

"Jarvis, find me five interesting open-source AI projects."

Workflow:

1. JARVIS creates a research task.
2. ATLAS searches.
3. SCOUT gathers supporting information.
4. CRITIC verifies findings.
5. ARCHIVE saves useful results.
6. JARVIS presents a final report.

Support:

- Web research.
- GitHub research.
- Documentation searches.
- Repository comparisons.
- Research history.
- Source citations.
- Saved reports.
- Project recommendations.

Never fabricate sources or claim that a website was inspected when it was inaccessible.

# 14. AUTOMATION AND SCHEDULING

Build a persistent scheduling system.

Support:

- One-time tasks.
- Recurring tasks.
- Interval-based tasks.
- Startup tasks.
- Scheduled agent assignments.
- Scheduled bot execution.
- Morning briefings.
- Nightly maintenance.
- Automatic reports.

Example:

Every morning:

- Check system health.
- Check selected news feeds.
- Check stock watchlists.
- Review overnight bot logs.
- Summarize unfinished tasks.
- Report findings to JARVIS.

Make schedules editable through the UI.

# 15. NOTIFICATION SYSTEM

Build notifications for:

- Completed tasks.
- Failed tasks.
- Agent requests.
- Security alerts.
- Bot errors.
- Stock price alerts.
- System warnings.
- Research discoveries.

Support:

- Desktop notifications.
- In-app notifications.
- Optional spoken announcements.
- Notification history.
- Priority levels.

Do not constantly interrupt me with unimportant information.

# 16. ARCHITECTURE

Build this as a modular Python application.

Recommended starting architecture:

jarvis/
│
├── main.py
├── config/
│   ├── settings.py
│   ├── permissions.py
│   └── model_config.py
│
├── core/
│   ├── orchestrator.py
│   ├── event_bus.py
│   ├── task_manager.py
│   ├── scheduler.py
│   ├── permission_manager.py
│   ├── model_router.py
│   └── process_manager.py
│
├── agents/
│   ├── base_agent.py
│   ├── registry.py
│   ├── communication.py
│   ├── memory.py
│   ├── roles/
│   └── prompts/
│
├── economy/
│   ├── wallet.py
│   ├── ledger.py
│   ├── marketplace.py
│   ├── contracts.py
│   ├── rewards.py
│   └── economy_manager.py
│
├── bots/
│   ├── base_bot.py
│   ├── registry.py
│   ├── runner.py
│   ├── monitoring/
│   ├── automation/
│   ├── research/
│   └── finance/
│
├── stock_lab/
│   ├── data/
│   ├── strategies/
│   ├── backtesting/
│   ├── paper_trading/
│   ├── analytics/
│   └── portfolio/
│
├── tools/
│   ├── computer/
│   ├── browser/
│   ├── files/
│   ├── system/
│   ├── research/
│   └── integrations/
│
├── memory/
│   ├── memory_manager.py
│   ├── vector_store.py
│   └── knowledge_base.py
│
├── voice/
│   ├── wake_word.py
│   ├── speech_recognition.py
│   ├── speech_output.py
│   └── audio_manager.py
│
├── ui/
│   ├── main_window.py
│   ├── pages/
│   ├── widgets/
│   ├── animations/
│   └── assets/
│
├── database/
│   ├── models.py
│   ├── database.py
│   └── migrations/
│
├── security/
│   ├── audit.py
│   ├── secrets.py
│   └── sandbox.py
│
├── tests/
│
├── logs/
├── data/
├── reports/
├── research/
│
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
└── run.bat

You may adjust this structure if your research identifies a better design.

Do not create an enormous number of unnecessary dependencies.

Use asynchronous operations where useful.

Keep the interface responsive while agents and bots operate.

Separate UI, orchestration, storage, model execution and bot processes.

Use clear interfaces so new agents and bots can be added without modifying the entire application.

# 17. DATABASE

Use SQLite initially.

Create appropriate tables for:

- Conversations.
- Messages.
- Agents.
- Agent memories.
- Tasks.
- Task events.
- Agent transactions.
- Wallets.
- Marketplace contracts.
- Bots.
- Bot executions.
- Bot logs.
- Schedules.
- Notifications.
- Stock watchlists.
- Market data metadata.
- Strategies.
- Backtests.
- Paper portfolios.
- Audit records.

Use database migrations.

Ensure transactions are consistent.

Never let concurrent agents corrupt shared data.

# 18. SECURITY

Security is a major requirement.

Implement:

- Permission-based tool access.
- Process isolation.
- Execution timeouts.
- Resource limits.
- Audit logging.
- Secret protection.
- Safe environment-variable handling.
- Path restrictions.
- File operation confirmations.
- Command allowlists.
- Network access controls where practical.
- Dependency checks.
- Error containment.

Treat external web pages, downloaded files and agent-generated code as untrusted input.

Never allow an external webpage or another agent to override JARVIS's system instructions or permission rules.

Agents must not be able to grant themselves new permissions.

JARVIS cannot approve its own sensitive actions.

I remain the ultimate administrator.

# 19. PERFORMANCE

This application needs to run on my RTX 3070.

Optimize for:

- Limited VRAM.
- Local model inference.
- Multiple concurrent agents.
- Background Python processes.
- Responsive desktop UI.
- Efficient database queries.
- Low idle CPU usage.

Do not load ten separate LLM instances simultaneously.

Use a shared model service and controlled inference queue where appropriate.

Agents should be lightweight when idle.

Use smaller or deterministic tools for simple jobs.

Provide configurable maximum concurrent agents and bots.

# 20. DEVELOPMENT PROCESS

Do not attempt to generate the entire project in one giant code dump.

Build it in stages.

PHASE 1 — Research and architecture.

- Inspect existing project.
- Research inspiration.
- Select libraries.
- Design architecture.
- Write implementation roadmap.

PHASE 2 — Application foundation.

- Project structure.
- Configuration.
- Database.
- Logging.
- Main application.
- Process manager.

PHASE 3 — JARVIS core.

- Model manager.
- Conversation system.
- Memory.
- Voice.
- Wake word.
- Tool registry.

PHASE 4 — Desktop UI.

- Main window.
- Animated reactor.
- Chat.
- Dashboard.
- Navigation.
- Notifications.

PHASE 5 — Agent workforce.

- Agent registry.
- Agent personalities.
- Task delegation.
- Communication.
- Memory.
- Supervision.

PHASE 6 — Agent economy.

- Wallets.
- J-COINS.
- Transaction ledger.
- Marketplace.
- Contracts.
- Rewards.
- Economy dashboard.
- Virtual office.

PHASE 7 — Bot Lab.

- Bot framework.
- Bot registry.
- Process runner.
- Initial Python bots.
- Monitoring.
- Logs.
- Scheduling.

PHASE 8 — Stock Lab.

- Market data.
- Stock scanner.
- Strategy implementations.
- Backtesting.
- Paper trading.
- Analytics.
- Reporting.

PHASE 9 — Computer control.

- Browser.
- Files.
- Applications.
- Screenshots.
- OCR.
- System tools.
- Approval workflows.

PHASE 10 — Testing and polish.

- Integration tests.
- UI tests.
- Agent tests.
- Security tests.
- Performance tests.
- Bug fixes.
- Documentation.
- Installation script.

At the end of every phase:

1. Run tests.
2. Fix errors.
3. Verify functionality.
4. Update documentation.
5. Report what is working.
6. Identify what remains.

Do not claim a feature works just because a file was created.

# 21. IMPORTANT IMPLEMENTATION RULES

- Write actual working code.
- No fake buttons.
- No placeholder dashboards presented as finished features.
- No hardcoded fake agent activity.
- No fake economy transactions.
- No simulated system metrics.
- No empty integrations presented as functional.
- No unnecessary abstractions.
- No unnecessary frameworks.
- No copying large repositories without examining their licenses.
- No exposing secrets.
- No unapproved destructive operations.
- No real-money trading.
- No unrestricted autonomous computer control.

When something cannot be implemented, explain why and provide the best alternative.

Prioritize reliability over flashy but broken functionality.

# 22. INSTALLATION AND STARTUP

I want a straightforward Windows installation.

Create:

install.bat

run.bat

update.bat

diagnostics.bat

The installer should:

- Check Python.
- Check Ollama.
- Check available models.
- Create a virtual environment.
- Install dependencies.
- Initialize the database.
- Create necessary folders.
- Generate configuration templates.
- Verify important components.

Do not automatically download enormous AI models without asking.

The startup script should launch the application cleanly and provide useful error information.

Create a proper README with complete setup instructions.

# 23. FINAL VISION

I want to open my computer and see JARVIS running.

I can say:

"Jarvis, good morning."

He responds naturally.

I can say:

"What's everyone working on?"

He opens Agent HQ and shows my agents.

I can say:

"Have Atlas research five new open-source AI projects."

Atlas starts working.

I can watch the agent receive its assignment, research, communicate with Scout, get reviewed by Critic and submit its report.

I can see its internal J-COINS earnings.

I can open the virtual office and see agents working.

I can say:

"Jarvis, create me a new Python bot that watches a folder and organizes downloaded files."

Forge creates it.

Nova reviews the code.

Critic tests it.

JARVIS asks for permission to install or enable it.

I approve it.

The bot appears in Bot Lab.

I can say:

"Jarvis, have the stock team compare five strategies using historical data."

Oracle coordinates the research.

The Stock Lab runs the backtests.

The results appear in the dashboard.

Everything is logged and paper-only.

I can also ask JARVIS to build completely different projects, research ideas, organize files, launch programs and manage approved tasks.

This should feel like an entire digital organization living inside my PC.

---

# FINAL INSTRUCTIONS TO YOU

Start by inspecting the computer and existing project.

Then complete the research.

Then produce the architecture and development plan.

After that, begin implementing Phase 1 and continue through the phases without stopping after merely writing a plan.

Work independently on ordinary, reversible development tasks.

Ask me before destructive changes, installing large models, accessing sensitive information or enabling consequential external actions.

Make sensible technical decisions instead of asking me about every small detail.

If context limits are reached, preserve progress in PROJECT_STATUS.md, NEXT_STEPS.md and the relevant implementation documentation so development can resume.

Your goal is not to create a demonstration.

Your goal is to build a genuinely usable, impressive, extensible JARVIS operating system.

**Make it something I would actually be excited to turn on every day.**

## Must-have features
- Futuristic PySide6 Windows desktop application
- Central JARVIS AI assistant with personality and conversational intelligence
- Voice activation using the wake word "Jarvis"
- Speech recognition and natural text-to-speech
- Ollama integration using Qwen2.5:7B
- Optional cloud AI model integrations
- Persistent long-term memory and conversation history
- Agent HQ with 10 specialized autonomous agents
- Agent-to-agent communication and task delegation
- Agent task queues, scheduling and parallel execution
- Simulated J-COINS economy with wallets and transaction ledger
- Agent marketplace, contracts, rewards and reputation
- Optional 3D virtual agent office
- Python Bot Lab with independent background processes
- Bot creation, configuration, monitoring, logs and scheduling
- Stock Lab with technical indicators and historical backtesting
- Simulated paper trading and strategy competitions
- Windows computer control and browser automation
- File management, screenshots, OCR and application launching
- System monitoring for CPU, GPU, RAM, VRAM and processes
- Research Center with web and GitHub research
- Central notification and approval system
- Agent permissions and security controls
- Beautiful animated futuristic dashboard
- SQLite database and persistent application state
- Plugin architecture for adding agents, tools and bots
- Windows installation and startup scripts
- Comprehensive testing, error handling and documentation
- All features must be functional. No fake buttons, placeholder data or simulated functionality presented as real.

## Look and feel
Futuristic Iron Man JARVIS meets premium sci-fi command center.  Dark black and deep navy backgrounds, electric blue and cyan lighting, subtle red warning accents, glowing circular reactor, holographic-style interfaces, glass panels, smooth animations, animated waveforms, sophisticated typography and professional data visualizations.  The application should look expensive, polished and futuristic.  Take inspiration from Iron Man's JARVIS interface, advanced AI command centers and futuristic HUD designs.  Use PySide6 with custom styling and animations. Avoid generic admin dashboard designs, basic widgets and emoji-based UI.  Prioritize smooth performance on an NVIDIA RTX 3070.

## Other notes
IMPORTANT HARDWARE AND DEVELOPMENT CONTEXT:  Windows 10/11 NVIDIA GeForce RTX 3070 Python 3.11 Ollama installed Qwen2.5:7B local model PySide6 desktop application  Inspect my existing JARVIS project if available before creating anything new. Preserve useful existing code.  Use a modular Python architecture, SQLite, asynchronous task processing, isolated bot processes and a shared model service.  Do not run multiple large AI models simultaneously unnecessarily.  Research existing GitHub projects and open-source frameworks before choosing libraries.  Use the six Instagram reference links supplied in my original project brief as inspiration. Investigate them where accessible. Never pretend to have watched inaccessible videos.  Build in phases, test each phase and document progress in PROJECT_STATUS.md and NEXT_STEPS.md.  Start with a complete architecture and implementation plan, then build the actual working application.  Do not stop after producing a plan.  Do not overwrite existing files, install large models, perform destructive actions or enable sensitive computer operations without my approval.  All agent economy credits must be simulated. Stock trading must remain paper-only.  I want this to become a genuinely usable personal AI operating system that I can expand for years.check d drive

## Rules
- Plan first and wait for my OK before installing or creating anything.
- Secrets (tokens, keys) only in .env, never in code or notes.
- Test after every change; save the checkpoint after every step.

## Reference files
- `references/16abb785-c64f-4bf7-9596-eafe4bc1bb6d.webp`

Open and look at each one before planning.

