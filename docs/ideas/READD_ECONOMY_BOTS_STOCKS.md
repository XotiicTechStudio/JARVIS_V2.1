# Put Economy, Bot Lab and Stock Lab back (saved prompt)

On 2026-12-09 the user took these three pages out of the sidebar ("this is just too much").
Nothing was deleted: the page code is still in `desktop/Jarvis.Desktop/Views/FuturePages.cs`
(`FuturePages.Economy()`, `.Bots()`, `.Stocks()`), the routes are still in `Views/Shell.cs`, and
the engine's economy / paper-trading code is still there.

## Prompt to paste into Claude when you want them back

> Put the Economy, Bot Lab and Stock Lab pages back into JARVIS. Read
> docs/ideas/READD_ECONOMY_BOTS_STOCKS.md first. Add them back to `MainWindow.Sections` (after
> Agent HQ: Economy; after Research: Bot Lab, Stock Lab), the Home quick tiles ("Bot Lab / Run
> bots", "Stock Lab / Paper trading") and the widget quick actions ("Check stocks", "Run a bot").
> Keep the rules: J-COINS are simulated, trading is paper-only, no real-money or broker orders.
> Test, snapshot the window, commit.

## Where they were
- Sidebar order: Home, Chat, Approvals, Agent HQ, **Economy**, Tasks, Research, **Bot Lab**,
  **Stock Lab**, Automations, System Monitor, File Manager, Memory, Activity Log, Settings, Updates.
- Home tiles: Open Chat, Agent HQ, **Bot Lab**, **Stock Lab**, Settings.
- Widget quick actions: Full chat, **Check stocks**, **Run a bot**, Show agents, System info, Memory
  (Settings and Activity took the two free spots).
