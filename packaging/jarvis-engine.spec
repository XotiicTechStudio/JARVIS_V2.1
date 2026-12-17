# PyInstaller recipe for the JARVIS engine (one folder: jarvis-engine.exe + _internal).
# Build: .venv\Scripts\python -m PyInstaller packaging\jarvis-engine.spec --noconfirm
# Nothing from data/, logs/ or .env goes in: only code and the libraries' own files.
from PyInstaller.utils.hooks import collect_all, collect_data_files

datas, binaries, hidden = [], [], []
# piper_tts is the real voice package ("piper" is only a renamed stub); its espeak-ng-data
# folder must ship, or the first spoken word kills the engine
for pkg in ("faster_whisper", "ctranslate2", "piper", "piper_tts", "openwakeword", "soundcard",
            "sounddevice", "onnxruntime", "tokenizers", "alembic", "jarvis",
            "discord", "davey", "nacl", "mediapipe", "cv2"):  # webcam: face, hands, expressions
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hidden += h
# alembic loads the migration scripts from disk, so ship them as files too
datas += collect_data_files("jarvis", include_py_files=True, subdir="db/migrations")
datas += collect_data_files("jarvis", include_py_files=True, subdir="making")  # Blender script + guide
datas += collect_data_files("jarvis", subdir="visuals/fonts")  # Martian Mono for drawn cards (OFL)
datas += collect_data_files("jarvis", subdir="assets/avatar")  # the built-in hologram face
datas = [x for x in datas if "__pycache__" not in x[0]]

a = Analysis(
    ["engine_main.py"],
    pathex=["../src"],
    datas=datas,
    binaries=binaries,
    hiddenimports=hidden + ["sqlalchemy.dialects.sqlite"],
    excludes=["PySide6", "shiboken6", "pyqtgraph", "qasync", "tkinter",
              "IPython", "pytest", "mypy", "ruff", "jarvis.ui.main_window", "jarvis.app"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="jarvis-engine", console=True,
          icon=None, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="jarvis-engine", upx=False)
