"""Apply Alembic migrations at startup, so a fresh or older database is upgraded automatically.

Uses the migrations/ folder shipped with the sources or inside the PyInstaller bundle.
"""

from __future__ import annotations

import logging

from alembic import command
from alembic.config import Config

from brainfeeder import config

log = logging.getLogger("brainfeeder")


def upgrade_to_head(url: str | None = None) -> None:
    cfg = Config()
    cfg.set_main_option("script_location", str(config.MIGRATIONS_DIR))
    cfg.attributes["url"] = url or config.database_url()
    command.upgrade(cfg, "head")
    log.info("database schema is up to date")
