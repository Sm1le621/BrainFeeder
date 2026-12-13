# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for BrainFeeder (onedir build: dist/BrainFeeder/BrainFeeder.exe).
# Build with:  .venv\Scripts\python.exe tools\build.py
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent

datas = [
    (str(ROOT / "qml"), "qml"),            # QML UI, icons, BrainFeederStyle
    (str(ROOT / "i18n"), "i18n"),          # compiled translations (.qm)
    (str(ROOT / "migrations"), "migrations"),  # Alembic scripts, applied at startup
    (str(ROOT / ".env.example"), "."),
]

hiddenimports = (
    collect_submodules("brainfeeder")
    + collect_submodules("google.genai")
    + [
        "sqlalchemy.dialects.postgresql.psycopg",   # chosen at runtime from DATABASE_URL
        "keyring.backends.Windows",                 # Windows Credential Manager backend
        "PySide6.QtSvg",                            # icon provider
        # imported by migrations/*.py, which ship as data files and are invisible to the analysis
        "logging.config", "alembic.op", "alembic.context",
    ]
)

# Big Qt modules the app never uses (pulled in only because the full PySide6 wheel is installed)
excludes = [
    "tkinter", "pytest", "PyInstaller",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineQuick", "PySide6.QtWebEngineWidgets", "PySide6.QtWebView",
    "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.QtQuick3D", "PySide6.QtCharts", "PySide6.QtDataVisualization",
    "PySide6.QtGraphs", "PySide6.QtMultimedia", "PySide6.QtPdf", "PySide6.QtPdfQuick", "PySide6.QtLocation",
    "PySide6.QtPositioning", "PySide6.QtSensors", "PySide6.QtBluetooth", "PySide6.QtNfc", "PySide6.QtSerialPort",
    "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtTest", "PySide6.QtWidgets",
]

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

# The QML hook copies every Qt QML module; drop the heavy ones the UI doesn't import.
_UNUSED_QML = ("QtWebEngine", "QtWebView", "QtQuick3D", "Qt3D", "QtCharts", "QtDataVisualization", "QtGraphs",
               "QtMultimedia", "QtLocation", "QtPositioning", "QtSensors", "QtPdf", "QtScxml", "QtRemoteObjects",
               "QtTextToSpeech", "QtWebSockets", "QtWebChannel", "QtVirtualKeyboard", "QtQuick/Controls/Material",
               "QtQuick/Controls/Universal", "QtQuick/Controls/Imagine", "QtQuick/Controls/Fusion",
               "QtQuick/Controls/FluentWinUI3", "QtQuick/Controls/Windows")


def _keep(entry):
    path = entry[0].replace("\\", "/")
    if "Qt6WebEngine" in path or "QtWebEngineProcess" in path or "/resources/qtwebengine" in path:
        return False
    if "PySide6/qml/" in path:
        return not any(f"PySide6/qml/{name}" in path for name in _UNUSED_QML)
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
    icon=str(ROOT / "packaging" / "app.ico"),
    console=False,          # windowed app, logs go to %APPDATA%/BrainFeeder/logs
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
