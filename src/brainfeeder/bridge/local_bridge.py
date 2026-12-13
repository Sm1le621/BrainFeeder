"""Local models (Ollama / LM Studio): status, downloaded models, download with progress, delete."""

from __future__ import annotations

import threading

from PySide6.QtCore import Property, QObject, Signal, Slot

from brainfeeder.bridge import log
from brainfeeder.bridge.agent_bridge import AgentBridge
from brainfeeder.bridge.listmodel import DictListModel
from brainfeeder.providers import ProviderError
from brainfeeder.providers import local_provider as local

PROVIDER_ID = "local"


class LocalBridge(QObject):
    statusChanged = Signal()
    pullChanged = Signal()
    errorOccurred = Signal(str, str)   # code, detail
    pulled = Signal(str)               # model name downloaded

    _refreshed = Signal(object, object)          # ollama models | None, lmstudio models | None
    _progress = Signal(str, float)               # status text, fraction (-1 = unknown)
    _pullDone = Signal(str, str, str)            # name, error code, detail

    def __init__(self, agent_bridge: AgentBridge, parent=None) -> None:
        super().__init__(parent)
        self._agent = agent_bridge
        self._models = DictListModel(["modelId", "name", "runtime", "size"], self)
        self._ollama_running = False
        self._lmstudio_running = False
        self._checked = False
        self._refreshing = False
        self._pull_cancel: threading.Event | None = None
        self._pull_name = ""
        self._pull_status = ""
        self._pull_fraction = -1.0
        self._refreshed.connect(self._on_refreshed)
        self._progress.connect(self._on_progress)
        self._pullDone.connect(self._on_pull_done)

    # --- properties -------------------------------------------------------------------------
    models = Property(QObject, lambda self: self._models, constant=True)
    ollamaRunning = Property(bool, lambda self: self._ollama_running, notify=statusChanged)
    lmstudioRunning = Property(bool, lambda self: self._lmstudio_running, notify=statusChanged)
    checked = Property(bool, lambda self: self._checked, notify=statusChanged)
    refreshing = Property(bool, lambda self: self._refreshing, notify=statusChanged)
    pulling = Property(bool, lambda self: self._pull_cancel is not None, notify=pullChanged)
    pullName = Property(str, lambda self: self._pull_name, notify=pullChanged)
    pullStatus = Property(str, lambda self: self._pull_status, notify=pullChanged)
    pullFraction = Property(float, lambda self: self._pull_fraction, notify=pullChanged)

    # --- refresh ------------------------------------------------------------------------------
    @Slot()
    def refresh(self) -> None:
        if self._refreshing:
            return
        self._refreshing = True
        self.statusChanged.emit()

        def work() -> None:
            # Both runtimes in parallel: a refused localhost connection can take ~1 s on Windows
            found: dict[str, object] = {}
            checks = [
                threading.Thread(target=lambda: found.__setitem__("ollama", local.ollama_models())),
                threading.Thread(target=lambda: found.__setitem__("lmstudio", local.lmstudio_models())),
            ]
            for t in checks:
                t.start()
            for t in checks:
                t.join()
            self._refreshed.emit(found.get("ollama"), found.get("lmstudio"))

        threading.Thread(target=work, daemon=True).start()

    @Slot(object, object)
    def _on_refreshed(self, ollama: list[dict] | None, lmstudio: list[str] | None) -> None:
        self._refreshing = False
        self._checked = True
        self._ollama_running = ollama is not None
        self._lmstudio_running = lmstudio is not None
        items = [
            {"modelId": local.OLLAMA_PREFIX + m["name"], "name": m["name"], "runtime": "Ollama", "size": m["size"]}
            for m in ollama or []
        ] + [
            {"modelId": local.LMSTUDIO_PREFIX + m, "name": m, "runtime": "LM Studio", "size": 0}
            for m in lmstudio or []
        ]
        self._models.reset(items)
        self._agent.set_models(PROVIDER_ID, [i["modelId"] for i in items])
        self.statusChanged.emit()

    # --- download (Ollama) -----------------------------------------------------------------------
    @Slot(str)
    def pull(self, text: str) -> None:
        name = local.normalize_pull_name(text)
        if not name or self._pull_cancel is not None:
            return
        cancel = threading.Event()
        self._pull_cancel = cancel
        self._pull_name, self._pull_status, self._pull_fraction = name, "", -1.0
        self.pullChanged.emit()

        def report(status: str, completed: int, total: int) -> None:
            self._progress.emit(status, completed / total if total else -1.0)

        def work() -> None:
            try:
                local.ollama_pull(name, cancel, report)
                self._pullDone.emit(name, "", "")
            except ProviderError as exc:
                self._pullDone.emit(name, exc.code, exc.detail)
            except Exception as exc:  # noqa: BLE001
                log.exception("model download failed")
                self._pullDone.emit(name, "unknown", str(exc))

        threading.Thread(target=work, daemon=True).start()

    @Slot(str, float)
    def _on_progress(self, status: str, fraction: float) -> None:
        if self._pull_cancel is None:
            return
        self._pull_status, self._pull_fraction = status, fraction
        self.pullChanged.emit()

    @Slot()
    def cancelPull(self) -> None:
        if self._pull_cancel is not None:
            self._pull_cancel.set()

    @Slot(str, str, str)
    def _on_pull_done(self, name: str, code: str, detail: str) -> None:
        cancelled = self._pull_cancel is not None and self._pull_cancel.is_set()
        self._pull_cancel = None
        self._pull_status, self._pull_fraction = "", -1.0
        self.pullChanged.emit()
        if code:
            log.warning("pull %s failed: %s %s", name, code, detail)
            self.errorOccurred.emit(code, detail)
        elif not cancelled:
            log.info("downloaded local model %s", name)
            self.pulled.emit(name)
        self.refresh()

    # --- delete (Ollama) ---------------------------------------------------------------------------
    @Slot(str)
    def remove(self, name: str) -> None:
        try:
            local.ollama_delete(name)
        except ProviderError as exc:
            self.errorOccurred.emit(exc.code, exc.detail)
        self.refresh()
