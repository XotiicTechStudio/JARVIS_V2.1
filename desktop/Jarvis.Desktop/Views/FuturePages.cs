using System.Windows;
using System.Windows.Controls;
using Jarvis.Desktop.Controls;

namespace Jarvis.Desktop.Views;

/// <summary>
/// Pages whose features arrive in later milestones. The layout is final; the data areas show
/// honest empty states (no made-up agents, coins or trades). Buttons for missing features are
/// disabled and say when they arrive.
/// </summary>
public static class FuturePages
{
    private static Grid Page(string title, string subtitle, UIElement? right = null)
    {
        var g = new Grid();
        g.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        g.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
        g.RowDefinitions.Add(new RowDefinition());
        if (!PageGrid.Compact) g.Children.Add(Ui.Header(title, subtitle, right));
        else if (right is FrameworkElement r)
        {
            r.HorizontalAlignment = HorizontalAlignment.Right;
            r.Margin = new Thickness(0, 0, 0, 8);
            g.Children.Add(r);
        }
        return g;
    }

    private static void Put(Grid g, UIElement e, int row, int col = 0, int span = 1)
    {
        Grid.SetRow(e, row);
        Grid.SetColumn(e, col);
        Grid.SetColumnSpan(e, span);
        g.Children.Add(e);
    }

    private static Grid Split(params double[] stars)
    {
        var g = new Grid();
        foreach (var s in stars) g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(s, GridUnitType.Star) });
        return g;
    }

    private static Button Soon(string text, string glyph, string when, bool primary = false)
    {
        var b = Ui.Button(text, glyph, primary, tip: $"Arrives in {when}");
        b.IsEnabled = false;
        return b;
    }

    private static StackPanel Buttons(params UIElement[] b)
    {
        var s = new StackPanel { Orientation = Orientation.Horizontal };
        foreach (var x in b) s.Children.Add(x);
        return s;
    }

    public static FrameworkElement Agents()
    {
        var g = Page("Agent HQ", "Your AI workforce: who is working on what.", Buttons(Soon("New agent", "", "M6", true)));
        Put(g, Ui.Columns(4,
            Ui.Stat("Agents", "1", "JARVIS", "Text", ""),
            Ui.Stat("Working now", "0", "no tasks running", "Text", ""),
            Ui.Stat("Tasks today", "0", "", "Text", ""),
            Ui.Stat("Budgets", "n/a", "J-COINS start in M6", "Muted", "")), 1);
        var body = Split(1.2, 1);
        Put(body, Ui.Section("Roster", Ui.Empty("", "JARVIS is your only agent for now",
            "Research, coding, trading and organising agents arrive with Agent HQ. Each will show its live status, current task and budget here.", "Arrives in M6"), glyph: ""), 0, 0);
        Put(body, Ui.Section("Agent messages", Ui.Empty("", "No messages yet",
            "Agents will report progress and ask for help here. Anything sensitive still comes to you as an approval.", "Arrives in M6"), glyph: ""), 0, 1);
        Put(g, body, 2);
        return g;
    }

    public static FrameworkElement Economy()
    {
        var g = Page("Economy", "J-COINS: simulated credits for your agents. Never real money.", Ui.Tag("Simulated only", "Warn"));
        Put(g, Ui.Columns(4,
            Ui.Stat("Your balance", "n/a", "wallets open in M6", "Muted", ""),
            Ui.Stat("Agent wallets", "0", "", "Text", ""),
            Ui.Stat("Transactions", "0", "", "Text", ""),
            Ui.Stat("In circulation", "n/a", "", "Muted", "")), 1);
        var body = Split(1.5, 1);
        var ledger = new DockPanel();
        var head = Ui.HeaderRow(new double[] { 120, 0, 110, 90 }, "When", "Description", "Agent", "Amount");
        DockPanel.SetDock(head, Dock.Top);
        ledger.Children.Add(head);
        ledger.Children.Add(Ui.Empty("", "The ledger is empty", "Every credit earned or spent by an agent will be recorded here, append-only, like the audit log.", "Arrives in M6"));
        Put(body, Ui.Section("Ledger", ledger, glyph: ""), 0, 0);
        Put(body, Ui.Section("Leaderboard", Ui.Empty("", "No rankings yet", "Agents will be ranked by useful work done per credit spent."), glyph: ""), 0, 1);
        Put(g, body, 2);
        return g;
    }

    public static FrameworkElement Tasks()
    {
        var g = Page("Tasks", "Every task, its status and its log.", Buttons(Soon("New task", "", "M6", true)));
        var filters = Buttons(Soon("All", "", "M6"), Soon("Running", "", "M6"), Soon("Waiting", "", "M6"), Soon("Done", "", "M6"));
        filters.Margin = new Thickness(0, 0, 0, 10);
        Put(g, filters, 1);
        var table = new DockPanel();
        var head = Ui.HeaderRow(new double[] { 0, 130, 110, 110, 100 }, "Task", "Agent", "Status", "Started", "Cost");
        DockPanel.SetDock(head, Dock.Top);
        table.Children.Add(head);
        table.Children.Add(Ui.Empty("", "No tasks yet", "When you or an agent starts work, each task appears here with its progress, log and J-COIN cost.", "Arrives in M6"));
        Put(g, Ui.Section("All tasks", table, glyph: ""), 2);
        return g;
    }

    public static FrameworkElement Research()
    {
        var g = Page("Research", "Ask a question; a research agent reads real sources and writes a report.");
        var ask = new DockPanel { Margin = new Thickness(0, 0, 10, 10) };
        var go = Soon("Start research", "", "M6", true);
        DockPanel.SetDock(go, Dock.Right);
        go.Margin = new Thickness(10, 0, 0, 0);
        ask.Children.Add(go);
        var input = Ui.Input("What should JARVIS research?");
        input.IsEnabled = false;
        ask.Children.Add(input);
        Put(g, ask, 1);
        var body = Split(1, 1.4);
        Put(body, Ui.Section("Requests", Ui.Empty("", "No research yet", "Your research requests and their progress will be listed here."), glyph: ""), 0, 0);
        Put(body, Ui.Section("Report", Ui.Empty("", "Reports appear here", "Every claim links to the page it came from. JARVIS never invents sources.", "Arrives in M6"), glyph: ""), 0, 1);
        Put(g, body, 2);
        return g;
    }

    public static FrameworkElement Bots()
    {
        var g = Page("Bot Lab", "Create, run and monitor Python bots in a sandbox.", Buttons(Soon("New bot", "", "M7", true), Soon("Import", "", "M7")));
        var body = Split(1, 1.8);
        Put(body, Ui.Section("Your bots", Ui.Empty("", "No bots yet", "Bots you create or agents build for you will be listed here with their status."), glyph: ""), 0, 0);
        Put(body, Ui.Section("Editor and output", Ui.Empty("", "Select a bot", "Edit its code, run it in the sandbox and watch its output live. Running unknown code always asks you first.", "Arrives in M7"), glyph: ""), 0, 1);
        Put(g, body, 2);
        return g;
    }

    public static FrameworkElement Stocks()
    {
        var g = Page("Stock Lab", "Backtests and paper trading.", Ui.Tag("Paper trading only: never real money", "Warn"));
        Put(g, Ui.Columns(4,
            Ui.Stat("Paper balance", "n/a", "starts in M8", "Muted", ""),
            Ui.Stat("Profit / loss", "n/a", "", "Muted", ""),
            Ui.Stat("Open positions", "0", "", "Text", ""),
            Ui.Stat("Backtests", "0", "", "Text", "")), 1);
        var body = Split(1.8, 1);
        Put(body, Ui.Section("Chart", Ui.Empty("", "No market data yet", "Price charts and backtest results appear here. Orders are simulated; JARVIS never connects to a real broker.", "Arrives in M8"), glyph: ""), 0, 0);
        Put(body, Ui.Section("Watchlist", Ui.Empty("", "Your watchlist is empty", "Add symbols to follow them."), glyph: ""), 0, 1);
        Put(g, body, 2);
        return g;
    }

    public static FrameworkElement Automations()
    {
        var g = Page("Automations", "Schedules for agents, bots and reports.", Buttons(Soon("New schedule", "", "M7", true)));
        var table = new DockPanel();
        var head = Ui.HeaderRow(new double[] { 0, 160, 160, 120 }, "Automation", "Runs", "Next run", "Status");
        DockPanel.SetDock(head, Dock.Top);
        table.Children.Add(head);
        table.Children.Add(Ui.Empty("", "Nothing scheduled", "Run a bot every morning, a research report every week, a backup every night. Each schedule shows its last result here.", "Arrives in M7"));
        Put(g, Ui.Section("Schedules", table, glyph: ""), 2);
        return g;
    }

    public static FrameworkElement Files()
    {
        var g = Page("File Manager", "Search and organise your files, with your approval for every change.");
        var ask = new DockPanel { Margin = new Thickness(0, 0, 10, 10) };
        var go = Soon("Search", "", "a later version", true);
        DockPanel.SetDock(go, Dock.Right);
        go.Margin = new Thickness(10, 0, 0, 0);
        ask.Children.Add(go);
        var input = Ui.Input("Find files…");
        input.IsEnabled = false;
        ask.Children.Add(input);
        Put(g, ask, 1);
        Put(g, Ui.Section("Results", Ui.Empty("", "File tools come after v1", "JARVIS will find, sort and tidy files. Moving or deleting anything always asks you first.", "After v1"), glyph: ""), 2);
        return g;
    }
}
