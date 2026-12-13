"""Generic list model of dicts exposed to QML."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import (
    Property,
    QAbstractListModel,
    QByteArray,
    QModelIndex,
    QPersistentModelIndex,
    Qt,
    Signal,
    Slot,
)

_Index = QModelIndex | QPersistentModelIndex


class DictListModel(QAbstractListModel):
    countChanged = Signal()

    def __init__(self, roles: list[str], parent=None) -> None:
        super().__init__(parent)
        self._roles = roles
        self._role_ids = {Qt.ItemDataRole.UserRole + 1 + i: r for i, r in enumerate(roles)}
        self._items: list[dict[str, Any]] = []

    # --- Qt API -----------------------------------------------------------
    def roleNames(self) -> dict[int, QByteArray]:
        return {rid: QByteArray(name.encode()) for rid, name in self._role_ids.items()}

    def rowCount(self, parent: _Index = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._items)

    def data(self, index: _Index, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or not 0 <= index.row() < len(self._items):
            return None
        name = self._role_ids.get(role)
        return self._items[index.row()].get(name) if name else None

    def _get_count(self) -> int:
        return len(self._items)

    count = Property(int, _get_count, notify=countChanged)

    @Slot(int, result="QVariantMap")
    def get(self, row: int) -> dict[str, Any]:
        return dict(self._items[row]) if 0 <= row < len(self._items) else {}

    # --- Python API ---------------------------------------------------------
    @property
    def items(self) -> list[dict[str, Any]]:
        return self._items

    def reset(self, items: list[dict[str, Any]]) -> None:
        self.beginResetModel()
        self._items = list(items)
        self.endResetModel()
        self.countChanged.emit()

    def append(self, item: dict[str, Any]) -> None:
        row = len(self._items)
        self.beginInsertRows(QModelIndex(), row, row)
        self._items.append(item)
        self.endInsertRows()
        self.countChanged.emit()

    def update_row(self, row: int, **changes: Any) -> None:
        if not 0 <= row < len(self._items):
            return
        self._items[row].update(changes)
        roles = [rid for rid, name in self._role_ids.items() if name in changes]
        idx = self.index(row, 0)
        self.dataChanged.emit(idx, idx, roles)

    def remove_row(self, row: int) -> None:
        if not 0 <= row < len(self._items):
            return
        self.beginRemoveRows(QModelIndex(), row, row)
        del self._items[row]
        self.endRemoveRows()
        self.countChanged.emit()

    def find(self, key: str, value: Any) -> int:
        for i, item in enumerate(self._items):
            if item.get(key) == value:
                return i
        return -1
