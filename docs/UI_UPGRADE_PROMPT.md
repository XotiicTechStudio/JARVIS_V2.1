# Prompt for ChatGPT: make all of JARVIS's UI (and XPRINT's) way better

Paste everything below the line into ChatGPT. Attach screenshots made with
`JARVIS.exe --snapshot DIR` and, if it asks, the files named in "Files you can ask for".

---

You are a senior desktop UI designer and WPF + QML engineer. Redesign the whole UI of my
personal desktop assistant **JARVIS** (made by XotiicTech, xotiictech.net) and give me a design
system plus drop-in code, not just ideas. It must stop looking "AI-made" or like a generic dark
template. Think high-end sci-fi control software: calm, precise, dense with real information,
with motion that means something.

## The app today
- Windows app: **WPF / C#** in `desktop/Jarvis.Desktop` (views built mostly in C# code, not
  XAML). Pages: Home (animated reactor/face HUD), Chat, Printer + Slicer settings, System,
  Logs, Learn, Discord, Cloud, Voice, Persona, Updates, Settings, Setup guide, plus small
  windows (Orb, Ask bar, Cards popup, Live popup, Boot window, tray).
- Shared styling lives in `Controls/Th.cs` (theme), `Controls/Ui.cs` (helpers), `Controls/Hud.cs`,
  `Controls/Gauges.cs`, `Controls/Reactor.cs`, `Controls/GlowReactor.cs`, `Controls/Face.cs`.
- Mac/Linux build: **PySide6** in `src/jarvis/qtapp` that copies the Windows look
  (`theme.py`, `icons.py`).
- New companion app coming: **XPRINT — Fabrication Control System** (PySide6 + QML, Qt Quick 3D)
  for my AnkerMake M5 3D printer: boot animation, dashboard, 3D build plate slicer studio,
  model library, printer monitor, history, settings.
- The engine (Python) talks to the UI over JSON-RPC; don't change engine behaviour.

## Brand and hard rules
- Palette: crimson #A30F32, hot crimson #FF2855, deep #500D20, black #09070A, panels #171217
  and #20151B, text #F5EDF0, muted #A99AA1. You may add tints/shades of these only.
- Original visuals only: no emoji icons, no copied logos (no Marvel/Iron Man, no Xbox assets),
  no stock icon fonts I'd have to license. Icons are simple geometric SVG paths you write.
- No web page in a window, no Tkinter. Keep WPF for Windows and PySide6/QML for Qt.
- Everything must stay readable at 100%–150% Windows scaling and work with a touchscreen
  (44 px minimum hit targets).
- Respect "reduce motion": every animation needs an off switch and must never block input.
- Performance: idle CPU near zero; no per-frame layout work; animations on the GPU
  (transforms/opacity), 60 fps on a mid-range PC.
- Real data only: never design screens that show fake numbers. Empty and error states are
  first-class (e.g. "Printer not connected — sign in to eufyMake once, then Connect").

## What I want from you, in this order
1. **Critique**: from my screenshots, list the 15 biggest things that look cheap or AI-made
   (spacing, hierarchy, glow overuse, borders, font sizes, alignment, icon style, density) and
   why.
2. **Design system** as tokens: colour roles (background, surface 1/2/3, stroke, accent,
   danger, warning, success, text 1/2/3, focus ring), type scale (font family choice that ships
   with Windows or is free to bundle — say which and its licence), spacing scale (4 px grid),
   radii, elevation (how panels separate without heavy glows), motion (durations, easings, what
   animates and what never does), states (hover, pressed, focused, disabled, selected, busy).
3. **Components**: nav rail, page header, card/panel, stat tile, gauge, toggle, slider, text
   field, dropdown, primary/secondary/danger buttons, tabs, list row, table, toast, dialog
   (confirm for risky actions), progress, empty state, error state, chat bubble + tool-step row,
   command/ask bar. For each: anatomy, sizes, states, and the code.
4. **Page layouts** for every page listed above (and XPRINT's dashboard, studio, library,
   printer, history, settings): a wireframe in ASCII or a description with a grid, what is
   primary, what moves to secondary, what gets removed.
5. **Signature moments**: JARVIS boot, the Home reactor/face, XPRINT's boot (power → energy core
   → geometric X assembles → brand reveal → real init checks → dashboard) and shutdown. Describe
   timing frame by frame and give the code.
6. **Code**:
   - WPF: a `Th.cs` replacement (C# static theme with brushes, fonts, sizes) plus a
     `Styles.xaml` ResourceDictionary for the standard controls, and helper builders in C#
     matching how my views create controls in code.
   - Qt: `theme.py` replacement and a `Theme.qml` singleton + QML components with the same
     tokens, so Windows, Mac and XPRINT look like one family.
   - Show 2 full example pages converted (Home and Printer) so I can see the pattern.
7. **Migration plan**: the order to convert pages in small safe steps, each testable on its own.

Ask me for any file you need before writing code against it; don't guess at my class names.

## Files you can ask for
`desktop/Jarvis.Desktop/Controls/Th.cs`, `Ui.cs`, `Hud.cs`, `Gauges.cs`,
`Views/HomeView.xaml(.cs)`, `Views/Shell.cs`, `Views/MainWindow.xaml`, `Views/ChatView.cs`,
`Views/PrinterView.cs`, `Views/SettingsView.cs`, `src/jarvis/qtapp/theme.py`, `icons.py`,
`docs/xprint/PLAN.md`.
