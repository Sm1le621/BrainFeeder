"""Application-level state: database availability."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from brainfeeder.db.session import check_connection


class AppBridge(QObject):
    dbStatusChanged = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._db_ok = False
        self._db_error = ""

    @Slot(result=bool)
    def checkDb(self) -> bool:
        self._db_ok, self._db_error = check_connection()
        self.dbStatusChanged.emit()
        return self._db_ok

    dbOk = Property(bool, lambda self: self._db_ok, notify=dbStatusChanged)
    dbError = Property(str, lambda self: self._db_error, notify=dbStatusChanged)
