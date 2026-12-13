"""Build BrainFeeder.exe with PyInstaller and zip it.

Usage:  .venv\\Scripts\\python.exe tools\\build.py
Result: dist/BrainFeeder/BrainFeeder.exe and dist/BrainFeeder-<version>-win64.zip

The build contains no secrets. On the target computer the app reads its settings from
%APPDATA%\\BrainFeeder\\.env (DATABASE_URL, optional GOOGLE_CLIENT_ID/SECRET) — see .env.example.
"""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from brainfeeder.config import VERSION  # noqa: E402


def folder_size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def remove_tree(path: Path, attempts: int = 10) -> None:
    """rmtree that survives OneDrive / antivirus briefly locking freshly written files."""
    def unlock(func, target, _exc):
        os.chmod(target, stat.S_IWRITE)
        func(target)

    for attempt in range(attempts):
        if not path.exists():
            return
        try:
            shutil.rmtree(path, onexc=unlock)
            return
        except PermissionError:
            time.sleep(1 + attempt)
    raise SystemExit(f"Cannot delete {path}: close BrainFeeder.exe / pause OneDrive sync and retry.")


def main() -> None:
    dist = ROOT / "dist"
    remove_tree(dist / "BrainFeeder")
    subprocess.run(
        [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
         # intermediate files outside the project: OneDrive sync locks files in build/
         "--distpath", str(dist), "--workpath", str(Path(tempfile.gettempdir()) / "brainfeeder-build"),
         str(ROOT / "packaging" / "BrainFeeder.spec")],
        check=True,
    )
    app_dir = dist / "BrainFeeder"
    archive = shutil.make_archive(str(dist / f"BrainFeeder-{VERSION}-win64"), "zip", root_dir=dist, base_dir="BrainFeeder")
    print(f"\nBuilt {app_dir / 'BrainFeeder.exe'} ({folder_size(app_dir) / 1e6:.0f} MB)")
    print(f"Zip   {archive} ({Path(archive).stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
