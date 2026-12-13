"""Application configuration: .env values and filesystem paths."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

APP_NAME = "BrainFeeder"
ORG_NAME = "BrainFeeder"

PROJECT_ROOT = Path(__file__).resolve().parents[2]
QML_DIR = PROJECT_ROOT / "qml"
I18N_DIR = PROJECT_ROOT / "i18n"

load_dotenv(PROJECT_ROOT / ".env")


def database_url() -> str:
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("DATABASE_URL is not set. Copy .env.example to .env.")
    return url


def test_database_url() -> str | None:
    return os.environ.get("TEST_DATABASE_URL", "").strip() or None


def google_client() -> tuple[str, str]:
    """(client_id, client_secret) of the Google OAuth "Desktop app" client; empty if not set."""
    return (
        os.environ.get("GOOGLE_CLIENT_ID", "").strip(),
        os.environ.get("GOOGLE_CLIENT_SECRET", "").strip(),
    )


def data_dir() -> Path:
    """Per-user writable directory for app data (copied materials etc.)."""
    base = Path(os.environ.get("APPDATA") or Path.home() / ".local" / "share")
    path = base / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path
