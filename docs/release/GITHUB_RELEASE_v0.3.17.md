Title: JARVIS 0.3.17: your own name, NEXORA trading, 3D printing and a lighter JARVIS
Tag: v0.3.17

Everything since 0.3.10 in one release. Free, runs locally on your PC, by XotiicTech.

## New in 0.3.17
- **Your own assistant name.** Keep J.A.R.V.I.S. (the default) or pick Nova, Atlas, Echo or a name of your own, in the first setup's new **Name** step or in Settings → Assistant. The name shows everywhere in the Windows app, the Mac app and the web panel.
- **Closing the window quits JARVIS completely** (engine, voice, hub and orb), so nothing runs in the background. To keep it in the tray, turn on *Keep JARVIS running in the tray* in Settings.
- **Ollama at start-up.** If Ollama is installed but not running, JARVIS starts it and waits for it before the window opens. Ollama runs on its own, so closing JARVIS never closes it.
- **The blue hologram face is the default** for every install (it ships inside the app). The reactor hub, just the orb, or the web panel are still choices.
- **Mac:** the Mac app gets all of it: your own name, a NEXORA page (read-only), the Name step in setup, how JARVIS shows up (window and hologram dock, just the window, or one app with everything), quit on close, and the dock hiding while the web panel is open.

## 0.3.16: NEXORA
- The Stock World is back as **NEXORA**, its own trading app. JARVIS can start it with **paper money**, and it paper trades by itself at the market open.
- NEXORA page: market open and close in your own time zone with a countdown, the live watchlist (stocks and crypto), past days and **All charts**.
- New read-only `stock_world` tool: ask *"how did the bots do today?"* or ask about past days. JARVIS reads the results and **cannot trade**.
- **How JARVIS shows up:** the reactor hub, the hologram face, just the floating orb, or one app with everything (the web panel). While the web panel is open, the hologram and orb hide, and they come back when you close it.
- The web panel caught up: a NEXORA page, a What's new page with every version, and the full Discord setup (servers, where he may talk, what he may do, joining any call).

## 0.3.11 – 0.3.15: making, printing and using the PC
- **3D models in Blender**, with previews. Real things use real measurements looked up on the web first, and he can model from a picture you show him in chat.
- **Slicing** with your own eufyMake (AnkerMake) presets. He checks that every model fits the M5, and adds supports and a brim only when they're needed. Printer page with a Slicer settings screen.
- **Printing** through your own signed-in eufyMake app, only after you confirm.
- **Using the PC step by step** ("open notepad and type hello"). Esc stops him, and risky steps need your approval.
- Drawing in Paint, free pictures, focus mode, reminders, skills, and pointing at things on screen.
- **Learn** page (he studies on the web, with a 50 MB cap and notes you can read and delete) and a **Logs** page.
- **Discord:** he knows who is talking in calls, shows a live panel in the call chat, joins any active call, posts pictures, and there's a server setup for where he may talk.

## Safety
- Paper trading only. Real-money trading is locked, and JARVIS has no way to trade.
- Permissions are enforced in code. Risky actions wait for your approval, and every action goes in a tamper-checked audit log.

## Install
- **Windows 10/11:** download `JARVIS-Setup-0.3.17.exe` below and run it. Updating keeps your settings, chats and memory.
- **Mac (Apple Silicon, M1 or newer):** download `JARVIS-0.3.17-macOS-arm64.dmg`, open it and drag JARVIS to Applications. The first time, right-click JARVIS → Open → Open (the app isn't signed by Apple).
- NEXORA, the paper-trading app, runs on Windows. On a Mac the NEXORA page shows results only if NEXORA is running on that Mac.
- The Windows installer isn't code-signed, so Windows SmartScreen may warn you: click **More info → Run anyway**.
- Needs [Ollama](https://ollama.com) for the AI brain. The first setup helps you pick a model your PC can run.

**SHA-256**
- `JARVIS-Setup-0.3.17.exe`: `SHA256_WINDOWS`
- `JARVIS-0.3.17-macOS-arm64.dmg`: `SHA256_MAC` (from the Mac build)

By XotiicTech · https://xotiictech.net
