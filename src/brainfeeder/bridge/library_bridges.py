"""Skills and materials bridges."""

from __future__ import annotations

import threading

from PySide6.QtCore import Property, QObject, Signal, Slot

from brainfeeder.bridge import log, url_to_path
from brainfeeder.bridge.auth_bridge import AuthBridge
from brainfeeder.bridge.listmodel import DictListModel
from brainfeeder.services import ServiceError, materials, skills


class SkillsBridge(QObject):
    errorOccurred = Signal(str, str)  # code, detail
    changed = Signal()

    def __init__(self, auth_bridge: AuthBridge, parent=None) -> None:
        super().__init__(parent)
        self._auth = auth_bridge
        self._model = DictListModel(["skillId", "name", "description", "content"], self)
        auth_bridge.userChanged.connect(self.reload)

    model = Property(QObject, lambda self: self._model, constant=True)

    def by_id(self, skill_id: int) -> dict | None:
        row = self._model.find("skillId", skill_id)
        return self._model.items[row] if row >= 0 else None

    @Slot()
    def reload(self) -> None:
        user = self._auth.user
        items = []
        if user is not None:
            try:
                items = [
                    {"skillId": s.id, "name": s.name, "description": s.description, "content": s.content}
                    for s in skills.list_skills(user.id)
                ]
            except Exception:  # noqa: BLE001
                log.exception("load skills failed")
                self.errorOccurred.emit("db_error", "")
        self._model.reset(items)
        self.changed.emit()

    def _guard(self, fn, *args) -> bool:
        user = self._auth.user
        if user is None:
            return False
        try:
            fn(user.id, *args)
        except ServiceError as exc:
            self.errorOccurred.emit(exc.code, exc.detail)
            return False
        except Exception as exc:  # noqa: BLE001
            log.exception("skills operation failed")
            self.errorOccurred.emit("unknown", str(exc))
            return False
        self.reload()
        return True

    @Slot(str, str, str, result=bool)
    def create(self, name: str, description: str, content: str) -> bool:
        return self._guard(skills.create_skill, name, description, content)

    @Slot(int, str, str, str, result=bool)
    def update(self, skill_id: int, name: str, description: str, content: str) -> bool:
        return self._guard(skills.update_skill, skill_id, name, description, content)

    @Slot("QVariantList")
    def importFiles(self, urls: list) -> None:
        for url in urls:
            self._guard(skills.import_skill_file, url_to_path(url))

    @Slot(int)
    def remove(self, skill_id: int) -> None:
        self._guard(skills.delete_skill, skill_id)

    @Slot(str, result="QVariantMap")
    def parseMarkdown(self, text: str) -> dict:
        name, description = skills.parse_skill_markdown(text, "")
        return {"name": name, "description": description}


class MaterialsBridge(QObject):
    errorOccurred = Signal(str, str)  # code, filename/detail
    busyChanged = Signal()
    changed = Signal()

    _imported = Signal(str, str, str)  # filename, error code, detail

    def __init__(self, auth_bridge: AuthBridge, parent=None) -> None:
        super().__init__(parent)
        self._auth = auth_bridge
        self._model = DictListModel(["materialId", "filename", "mime", "charCount", "preview"], self)
        self._pending = 0
        self._imported.connect(self._on_imported)
        auth_bridge.userChanged.connect(self.reload)

    model = Property(QObject, lambda self: self._model, constant=True)
    busy = Property(bool, lambda self: self._pending > 0, notify=busyChanged)

    def by_id(self, material_id: int) -> dict | None:
        row = self._model.find("materialId", material_id)
        return self._model.items[row] if row >= 0 else None

    @Slot()
    def reload(self) -> None:
        user = self._auth.user
        items = []
        if user is not None:
            try:
                items = [
                    {
                        "materialId": m.id,
                        "filename": m.filename,
                        "mime": m.mime,
                        "charCount": m.char_count,
                        "preview": m.preview,
                    }
                    for m in materials.list_materials(user.id)
                ]
            except Exception:  # noqa: BLE001
                log.exception("load materials failed")
                self.errorOccurred.emit("db_error", "")
        self._model.reset(items)
        self.changed.emit()

    @Slot("QVariantList")
    def importFiles(self, urls: list) -> None:
        user = self._auth.user
        if user is None:
            return
        paths = [url_to_path(u) for u in urls]
        self._pending += len(paths)
        self.busyChanged.emit()

        def work() -> None:
            for path in paths:
                try:
                    materials.add_material(user.id, path)
                    self._imported.emit(path.name, "", "")
                except ServiceError as exc:
                    self._imported.emit(path.name, exc.code, exc.detail)
                except Exception as exc:  # noqa: BLE001
                    log.exception("material import failed")
                    self._imported.emit(path.name, "unknown", str(exc))

        threading.Thread(target=work, daemon=True).start()

    @Slot(str, str, str)
    def _on_imported(self, filename: str, code: str, detail: str) -> None:
        self._pending = max(0, self._pending - 1)
        self.busyChanged.emit()
        if code:
            self.errorOccurred.emit(code, filename)
        self.reload()

    @Slot(int)
    def remove(self, material_id: int) -> None:
        user = self._auth.user
        if user is None:
            return
        try:
            materials.delete_material(user.id, material_id)
        except Exception as exc:  # noqa: BLE001
            log.exception("delete material failed")
            self.errorOccurred.emit("unknown", str(exc))
        self.reload()

    @Slot(int, result=str)
    def fullText(self, material_id: int) -> str:
        user = self._auth.user
        if user is None:
            return ""
        try:
            return materials.get_text(user.id, material_id)
        except Exception:  # noqa: BLE001
            return ""
