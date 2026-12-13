"""Application-level state: database availability (and schema migrations)."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from brainfeeder.bridge import log
from brainfeeder.db.migrate import upgrade_to_head
from brainfeeder.db.session import check_connection


class AppBridge(QObject):
    dbStatusChanged = Signal()

    def __init__(self, parent=None, migrate: bool = True) -> None:
        super().__init__(parent)
        self._db_ok = False
        self._db_error = ""
        self._migrate = migrate
        self._migrated = False

    @Slot(result=bool)
    def checkDb(self) -> bool:
        self._db_ok, self._db_error = check_connection()
        # Bring the schema up to date once the database is reachable (also after "Retry")
        if self._db_ok and self._migrate and not self._migrated:
            try:
                upgrade_to_head()
                self._migrated = True
            except Exception as exc:  # noqa: BLE001 - shown on the "no database" screen
                log.exception("database migration failed")
                self._db_ok, self._db_error = False, f"Migration failed: {exc}"
        self.dbStatusChanged.emit()
        return self._db_ok

    dbOk = Property(bool, lambda self: self._db_ok, notify=dbStatusChanged)
    dbError = Property(str, lambda self: self._db_error, notify=dbStatusChanged)
