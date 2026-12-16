# XPRINT — Fabrication Control System (plan, waiting for the user's OK)

A XotiicTech product (xotiictech.net). A desktop app for the user's AnkerMake M5 that works
**with** JARVIS: JARVIS stays the only assistant; XPRINT is the printing workshop he can drive.

## 1. What already exists (inspected 2026-12-15, reuse, don't rewrite)

| Piece | Where | State |
|---|---|---|
| Slicing with the user's eufyMake Studio 3D console + their own presets | `src/jarvis/making/slicer.py` | works, found on this PC; PrusaSlicer fallback in `D:\JARVIS Files\Tools` |
| HS PLA rule 200 °C / 65 °C bed | slicer.py | works |
| Fits-the-bed check (235 x 235 x 250), auto supports/brim, eufyMake warnings in plain words | `printcheck.py` (numpy STL reader/writer) | works |
| Printer link: ankerctl 1.0.1 in its own venv (`config import/show`, `pppp print-file`) | `printer.py` | installed; **no printer set up yet** (user hasn't signed in to eufyMake/imported) |
| Real measurements from the web | `references.py` | works |
| Tools `model_make`, `model_slice`, `model_print`, `model_printer` | `src/jarvis/tools/modeling.py` | work |
| Engine methods `printer.screen/connect/slice/print/settings` | `src/jarvis/engine.py` ~2303 | work |
| WPF Printer page + Slicer settings screen | `desktop/Jarvis.Desktop/Views/PrinterView.cs`, `SlicerSettingsPanel.cs` | work |
| PySide6 6.12.1 with Qt Quick 3D + Qt Multimedia | `.venv` | available (no new install needed for the 3D plate) |

## 2. Where XPRINT lives (the one decision to make first)

**Recommended: its own app inside the JARVIS repo**, the way Worlds used to be:
- `src/xprint/` = Python package, **PySide6 + QML** (Qt Quick 3D for the build plate), its own
  window, its own `XPRINT.exe` entry in the installer, its own start-menu shortcut.
- It **imports `jarvis.making`** for slicing/checks/printer, so nothing is duplicated.
- Data in `D:\JARVIS Files\XPRINT\` (library, thumbnails, history SQLite, settings).
- JARVIS's tools call the same core (`xprint.core`) directly, so "JARVIS, print the Pi case"
  and the XPRINT window share one queue, one history, one printer link.
- JARVIS's WPF Printer page gets an "Open XPRINT" button; it stays as the quick view.

Why not the others:
- *Grow inside the WPF app*: WPF has no good 3D-plate/toolpath toolkit we already ship, and
  the spec asks for a distinct product with its own boot.
- *Separate repo in D:\CODE\XPRINT*: would copy or vendor `jarvis.making` (duplication) and need
  a second venv/installer.

## 3. What is and isn't possible on the M5 (stock firmware, touchscreen untouched)

| Feature | Possible? | How / limit |
|---|---|---|
| Upload G-code and start | Yes | ankerctl PPPP over LAN (already used). Printer keeps **one** uploaded file. |
| Live status: nozzle/bed temps, progress, layer, time left, state | Yes, once signed in | ankerctl MQTT (Anker cloud broker) `mqtt monitor` messages. Shown only when real; otherwise "no data". |
| Pause / resume / stop | Probably | MQTT `ZZ_MQTT_CMD_PRINT_CONTROL` (0x03f0). Reverse-engineered: marked **experimental**, always confirm, verify by the next status message. |
| Set temps / fan / speed | Possible, experimental | MQTT 0x03eb/0x03ec/0x03ed/0x03ee. Phase 5, confirm each. |
| Raw G-code commands | Possible (0x0413) | **Off** by default; only a small allow-list (e.g. M105, G28 with confirm). Never unverified G-code. |
| Camera | Maybe | `pppp capture-video` gives raw H.264 over LAN. Needs a decoder (PyAV, a download → ask first). Shown "where supported". |
| Printer's own file list | Possible | MQTT 0x03f1. Read-only. |
| Firmware change, rooting, custom touchscreen | **No** | Out of scope by rule. Touchscreen report = what XPRINT shows on it (file name, preview) and what it can't change. |
| Works offline | Partly | Slicing, library, plate, history: yes. Status/control needs Anker's cloud MQTT; upload needs LAN. |

eufyMake Studio integration: detect install + version, launch it, "open this model in eufyMake"
(passes the file path on the command line). Never edits its files or profiles (only reads presets).

## 4. Architecture

```
src/xprint/
  core/        library.py (SQLite: models, tags, favourites, thumbnails)
               plate.py (objects + transforms, undo/redo stack, arrange, bake to STLs)
               meshio.py (STL/OBJ/3MF read+write, numpy; no new dependency)
               slicejob.py (wraps jarvis.making.slicer, --dont-arrange with baked positions)
               gcode.py (parse G-code into layers/toolpaths for the preview, summary)
               printerlink.py (wraps jarvis.making.printer + MQTT monitor, real data only)
               history.py (SQLite print history), notify.py, settings.py
  app/         main.py, bridge objects (QObject) for QML, snapshot mode (--snapshot DIR)
  qml/         Boot.qml, Shutdown.qml, Shell.qml, pages/*.qml, plate/Plate3D.qml,
               theme/Theme.qml (crimson/black palette), components/*
  assets/      original X logo (SVG drawn in code), original sounds (synthesised, no samples)
src/jarvis/tools/xprint.py   JARVIS tools: xprint_library, xprint_plate, xprint_slice,
                             xprint_status, xprint_print (confirm), xprint_control (confirm),
                             xprint_open — permissions via core/permissions
```
Palette: #A30F32 crimson, #FF2855 hot, #500D20 deep, #09070A black, #171217 / #20151B panels,
#F5EDF0 text, #A99AA1 muted. Icons are drawn SVG/QML shapes, no emoji, no Xbox assets.

## 5. Phases (each ends tested + committed; gate = user tries it)

1. **Shell + boot**: `src/xprint` app opens with the original boot (power → energy core → X
   assembles → brand reveal → real init checks: slicer found, ankerctl installed, printer set up,
   library DB, disk on D:) → dashboard with those real results. Skip / silent / fast /
   reduced-motion, cinematic shutdown. `--snapshot`. Tests for init checks.
2. **Studio 1**: 3D build plate 235 x 235 x 250, import STL/OBJ/3MF, move/rotate/scale/mirror/
   duplicate/arrange, undo/redo, fits-bed warnings (printcheck).
3. **Studio 2**: print settings the engine really supports (from the user's presets), material
   profiles, real slice, layer/toolpath preview, G-code export.
4. **Library + history**: thumbnails, search, categories, favourites; SQLite print history.
5. **Printer**: connect help (user signs in once), live monitor from MQTT, send with confirm,
   pause/resume/stop (experimental, confirmed), notifications.
6. **JARVIS tools** for all of the above, with real results; JARVIS Printer page links to XPRINT.
7. **eufyMake page, camera (if the decoder is OK'd), settings, updater, touchscreen report**,
   installer entry, release (one patch step).

## 6. Risks
- Printer not signed in yet → phases 1–4 don't need it; phase 5 waits for the user.
- MQTT control is reverse-engineered → experimental label, confirm, verify, no fabricated data.
- Toolpath preview of big G-code files → parse once, cache per layer, draw lines in Qt Quick 3D
  with a line-count budget.
- Camera needs a decoder download → ask before installing.
