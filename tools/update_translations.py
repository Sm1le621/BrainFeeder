"""Refresh i18n/*.ts from QML sources and compile them to .qm.

Usage:  .venv\\Scripts\\python.exe tools\\update_translations.py
New strings appear in the .ts file as "unfinished"; translate them (Qt Linguist or a text editor)
and run the script again to rebuild the .qm files.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(sys.executable).parent
LANGS = ["ru", "uk"]


def main() -> None:
    qml_files = [str(p) for p in sorted((ROOT / "qml").rglob("*.qml"))]
    for lang in LANGS:
        ts = ROOT / "i18n" / f"brainfeeder_{lang}.ts"
        subprocess.run([str(SCRIPTS / "pyside6-lupdate"), *qml_files, "-no-obsolete", "-ts", str(ts)], check=True)
        subprocess.run([str(SCRIPTS / "pyside6-lrelease"), str(ts), "-qm", str(ts.with_suffix(".qm"))], check=True)


if __name__ == "__main__":
    main()
