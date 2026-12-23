# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for BrainFeeder (onedir build: dist/BrainFeeder/BrainFeeder[.exe]), Windows and Linux.
# Build with:  .venv\Scripts\python.exe tools\build.py   (Linux: .venv/bin/python tools/build.py)
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent
WINDOWS = sys.platform == "win32"

datas = [
    (str(ROOT / "qml"), "qml"),            # QML UI, icons, BrainFeederStyle
    (str(ROOT / "i18n"), "i18n"),          # compiled translations (.qm)
    (str(ROOT / "src" / "brainfeeder" / "modes"), "modes"),  # built-in agent modes (config.MODES_DIR)
    (str(ROOT / "simulations"), "simulations"),  # built-in simulations + the SDK at /_bf/ (config.SIMS_DIR)
    (str(ROOT / "render"), "render"),      # formulas and diagrams: MathJax, Mermaid (config.RENDER_DIR)
    (str(ROOT / ".env.example"), "."),
]

hiddenimports = (
    collect_submodules("brainfeeder")
    + collect_submodules("google.genai")
    # keyring picks its backend at runtime: Windows Credential Manager, or Secret Service / KWallet on Linux
    + collect_submodules("keyring.backends")
    + [
        "sqlalchemy.dialects.sqlite.pysqlite", "sqlite3",  # guest mode: local SQLite database
        "PySide6.QtSvg",                            # icon provider
        # simulation sandbox (bridge/web_sandbox.py); the WebEngine bindings also load PrintSupport,
        # which needs the QtWidgets bindings (Qt6Widgets.dll is bundled anyway)
        "PySide6.QtWebEngineCore", "PySide6.QtWebEngineQuick", "PySide6.QtWebChannel", "PySide6.QtNetwork",
        "PySide6.QtPrintSupport", "PySide6.QtWidgets",
        "PySide6.QtTextToSpeech", "PySide6.QtMultimedia",   # reading aloud and dictation (bridge/voice.py)
    ]
)

# Big Qt modules the app never uses (pulled in only because the full PySide6 wheel is installed)
excludes = [
    "tkinter", "pytest", "PyInstaller",
    "PySide6.QtWebEngineWidgets", "PySide6.QtWebView",
    "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.QtQuick3D", "PySide6.QtCharts", "PySide6.QtDataVisualization",
    "PySide6.QtGraphs", "PySide6.QtPdf", "PySide6.QtPdfQuick", "PySide6.QtLocation",
    "PySide6.QtPositioning", "PySide6.QtSensors", "PySide6.QtBluetooth", "PySide6.QtNfc", "PySide6.QtSerialPort",
    "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtTest",
]

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=excludes + ["brainfeeder_server", "fastapi", "uvicorn", "starlette"],
    noarchive=False,
)

# The QML hook copies every Qt QML module; drop the heavy ones the UI doesn't import.
_UNUSED_QML = ("QtWebView", "QtQuick3D", "Qt3D", "QtCharts", "QtDataVisualization", "QtGraphs",
               "QtMultimedia", "QtLocation", "QtPositioning", "QtSensors", "QtPdf", "QtScxml", "QtRemoteObjects",
               "QtTextToSpeech", "QtWebSockets", "QtVirtualKeyboard", "QtQuick/Controls/Material",
               "QtQuick/Controls/Universal", "QtQuick/Controls/Imagine", "QtQuick/Controls/Fusion",
               "QtQuick/Controls/FluentWinUI3", "QtQuick/Controls/Windows")


def _keep(entry):
    path = entry[0].replace("\\", "/")
    for qml_root in ("PySide6/qml/", "PySide6/Qt/qml/"):  # Windows / Linux wheel layout
        if qml_root in path:
            return not any(f"{qml_root}{name}" in path for name in _UNUSED_QML)
    return True


a.binaries = [b for b in a.binaries if _keep(b)]
a.datas = [d for d in a.datas if _keep(d)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="BrainFeeder",
    icon=str(ROOT / "packaging" / "app.ico") if WINDOWS else None,
    console=False,          # windowed app, logs go to %APPDATA%/BrainFeeder/logs (~/.local/share on Linux)
    debug=False,
    strip=False,
    upx=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="BrainFeeder",
)
