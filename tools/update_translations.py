"""Refresh i18n/*.ts from QML sources and compile them to .qm.

Usage:  .venv\\Scripts\\python.exe tools\\update_translations.py
New strings appear in the .ts file as "unfinished"; translate them (Qt Linguist or a text editor)
and run the script again to rebuild the .qm files.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import PySide6

ROOT = Path(__file__).resolve().parents[1]
# The Qt tools inside the PySide6 package: the pyside6-* launchers in .venv\Scripts keep the
# path the venv was created at and break when the project folder is moved.
QT_TOOLS = Path(PySide6.__file__).parent
LANGS = ["ru", "uk"]


def tool(name: str) -> str:
    exe = QT_TOOLS / f"{name}.exe"
    return str(exe if exe.exists() else QT_TOOLS / name)


def main() -> None:
    qml_files = [str(p) for p in sorted((ROOT / "qml").rglob("*.qml"))]
    for lang in LANGS:
        ts = ROOT / "i18n" / f"brainfeeder_{lang}.ts"
        subprocess.run([tool("lupdate"), *qml_files, "-no-obsolete", "-ts", str(ts)], check=True)
        subprocess.run([tool("lrelease"), str(ts), "-qm", str(ts.with_suffix(".qm"))], check=True)


if __name__ == "__main__":
    main()
