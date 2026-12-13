"""Local SQLite database for guest mode (works without the server and without internet).

Uses the same models as the server. The schema is created with create_all; columns added to the
models later are appended automatically (SQLite ALTER TABLE ADD COLUMN), so old guest databases
keep working after updates.
"""

from __future__ import annotations

import logging
from pathlib import Path

from sqlalchemy import Engine, event, inspect, text
from sqlalchemy.schema import CreateColumn

from brainfeeder.db import session as db_session
from brainfeeder.db.models import Base

log = logging.getLogger("brainfeeder")


def _enable_foreign_keys(dbapi_conn, _record) -> None:
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")  # ON DELETE CASCADE needs this in SQLite
    cursor.close()


def _add_missing_columns(engine: Engine) -> None:
    inspector = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            existing = {c["name"] for c in inspector.get_columns(table.name)}
            for column in table.columns:
                if column.name not in existing:
                    ddl = CreateColumn(column).compile(dialect=engine.dialect)
                    conn.execute(text(f"ALTER TABLE {table.name} ADD COLUMN {ddl}"))
                    log.info("guest db: added column %s.%s", table.name, column.name)


def open_local_db(path: Path) -> Engine:
    """Make the service layer use the SQLite file at `path` (created if missing)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = db_session.init_engine(
        f"sqlite:///{path.as_posix()}",
        connect_args={"check_same_thread": False, "timeout": 15},  # chat worker threads use it too
    )
    event.listen(engine, "connect", _enable_foreign_keys)
    Base.metadata.create_all(engine)
    _add_missing_columns(engine)
    return engine
