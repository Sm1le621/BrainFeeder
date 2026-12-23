"""Application configuration: .env values and filesystem paths.

Works both from source (python -m brainfeeder) and from the PyInstaller build (BrainFeeder.exe):
- resources (qml/, i18n/, migrations/) live next to the sources, or inside the bundle when frozen;
- settings come from %APPDATA%/BrainFeeder/.env, and in development also from the project's .env.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

APP_NAME = "BrainFeeder"
ORG_NAME = "BrainFeeder"
VERSION = "0.2.0"

FROZEN = bool(getattr(sys, "frozen", False))
PROJECT_ROOT = Path(__file__).resolve().parents[2]
# PyInstaller unpacks data files into sys._MEIPASS (the _internal folder of the onedir build)
RESOURCE_ROOT = Path(getattr(sys, "_MEIPASS", PROJECT_ROOT)) if FROZEN else PROJECT_ROOT
QML_DIR = RESOURCE_ROOT / "qml"
I18N_DIR = RESOURCE_ROOT / "i18n"
MIGRATIONS_DIR = RESOURCE_ROOT / "migrations"
# Built-in agent modes (*.md): inside the package in development, a data folder in the exe
MODES_DIR = RESOURCE_ROOT / "modes" if FROZEN else Path(__file__).resolve().parent / "modes"
# Built-in simulations (<id>/manifest.json + index.html) and the files served to them at /_bf/
SIMS_DIR = RESOURCE_ROOT / "simulations"
SIM_LIB_DIR = SIMS_DIR / "_bf"
# The hidden page that draws formulas and diagrams (MathJax, Mermaid)
RENDER_DIR = RESOURCE_ROOT / "render"


def data_dir() -> Path:
    """Per-user writable directory for app data (.env, logs, copied materials).

    BRAINFEEDER_DATA_DIR overrides it (the API server keeps uploads on a Docker volume).
    """
    override = os.environ.get("BRAINFEEDER_DATA_DIR", "").strip()
    if override:
        path = Path(override)
        path.mkdir(parents=True, exist_ok=True)
        return path
    base = Path(os.environ.get("APPDATA") or Path.home() / ".local" / "share")
    path = base / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def user_env_file() -> Path:
    return data_dir() / ".env"


# Development: the project's .env wins; the per-user file fills in anything missing.
# Build: only the per-user file exists, so the .exe itself carries no secrets.
if not FROZEN:
    load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(user_env_file())


def database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError(f"DATABASE_URL is not set. Put it into {user_env_file()} (see .env.example).")
    return url


def test_database_url() -> str | None:
    return os.environ.get("TEST_DATABASE_URL", "").strip() or None


def google_client() -> tuple[str, str]:
    """(client_id, client_secret) of the Google OAuth "Desktop app" client; empty if not set."""
    return (
        os.environ.get("GOOGLE_CLIENT_ID", "").strip(),
        os.environ.get("GOOGLE_CLIENT_SECRET", "").strip(),
    )
