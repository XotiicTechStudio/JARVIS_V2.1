# PyInstaller recipe for JARVIS on macOS and Linux.
# macOS: the native app (jarvis.qtapp: Qt window with the Windows look, hologram dock) + engine.
# Linux: the engine + the web command center (for now).
# Build (on the Mac or Linux machine itself):
#   python -m PyInstaller packaging/jarvis-web.spec --noconfirm
# macOS gives dist/JARVIS.app; Linux gives dist/jarvis/ (made into an AppImage by the workflow).
# Nothing from data/, logs/ or .env goes in: only code and the libraries' own files.
import sys

from PyInstaller.utils.hooks import collect_all, collect_data_files

MAC = sys.platform == "darwin"
datas, binaries, hidden = [], [], []
pkgs = ["faster_whisper", "ctranslate2", "piper", "piper_tts", "openwakeword", "soundcard",
        "sounddevice", "onnxruntime", "tokenizers", "alembic", "jarvis", "discord", "davey",
        "nacl", "aiohttp", "mediapipe", "cv2"]  # webcam: face, hands, expressions
for pkg in pkgs:
    try:
        d, b, h = collect_all(pkg)
    except Exception as exc:  # a voice package without wheels for this system: skip it
        print(f"skipping {pkg}: {exc}")
        continue
    datas += d
    binaries += b
    hidden += h
datas += collect_data_files("jarvis", include_py_files=True, subdir="db/migrations")
datas += collect_data_files("jarvis", include_py_files=True, subdir="making")  # Blender script + guide
datas += collect_data_files("jarvis", subdir="visuals/fonts")  # Martian Mono for drawn cards (OFL)
datas += collect_data_files("jarvis", subdir="assets/avatar")  # the built-in hologram face
datas += collect_data_files("jarvis", subdir="web/static")
datas = [x for x in datas if "__pycache__" not in x[0]]

a = Analysis(
    ["mac_main.py" if MAC else "web_main.py"],
    pathex=["../src"],
    datas=datas,
    binaries=binaries,
    hiddenimports=hidden + ["sqlalchemy.dialects.sqlite"],
    # the Mac app is Qt (only the Widgets parts it uses); Linux has no Qt at all
    excludes=(["PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
               "PySide6.QtMultimedia", "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtPdf",
               "PySide6.QtCharts", "PySide6.QtDataVisualization", "webview"] if MAC
              else ["PySide6", "shiboken6"])
    + ["pyqtgraph", "qasync", "tkinter", "IPython", "pytest", "mypy", "ruff",
       "jarvis.ui.main_window", "jarvis.app"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="jarvis",
          console=not MAC, upx=False, icon="jarvis.icns" if MAC else None)
coll = COLLECT(exe, a.binaries, a.datas, name="jarvis", upx=False)
if MAC:
    app = BUNDLE(
        coll,
        name="JARVIS.app",
        icon="jarvis.icns",
        bundle_identifier="net.xotiictech.jarvis",
        info_plist={
            "CFBundleName": "J.A.R.V.I.S.",
            "CFBundleDisplayName": "J.A.R.V.I.S.",
            "NSHighResolutionCapable": True,
            "NSMicrophoneUsageDescription":
                "JARVIS listens for his name and your voice. Audio stays on this Mac.",
            "LSMinimumSystemVersion": "12.0",
        },
    )
