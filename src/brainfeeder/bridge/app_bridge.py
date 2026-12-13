"""Connection to the BrainFeeder API server: address, availability, public server config."""

from __future__ import annotations

import os
import threading

from PySide6.QtCore import Property, QObject, QSettings, Signal, Slot

from brainfeeder import config
from brainfeeder.api_client import DEFAULT_SERVER_URL, ApiClient, normalize_server_url
from brainfeeder.bridge import log
from brainfeeder.local_backend import Backend
from brainfeeder.services import ServiceError


class AppBridge(QObject):
    serverStatusChanged = Signal()

    _checked = Signal(bool, str, object)  # ok, error text, server config dict

    def __init__(self, api: ApiClient, load_saved: bool = True, parent=None) -> None:
        super().__init__(parent)
        self._api = api                 # the server
        self._backend = Backend(api)    # what data bridges use: server, or local DB in guest mode
        if load_saved:
            saved = QSettings(config.ORG_NAME, config.APP_NAME).value("server/url", "")
            api.base_url = os.environ.get("BRAINFEEDER_SERVER_URL") or str(saved or "") or DEFAULT_SERVER_URL
        self._ok = False
        self._checked_once = False
        self._checking = False
        self._error = ""
        self._server_config: dict = {}
        self._checked.connect(self._on_checked)

    @property
    def api(self) -> Backend:
        """Data backend for the bridges (server or, in guest mode, the local database)."""
        return self._backend

    @property
    def remote(self) -> ApiClient:
        return self._api

    def _probe(self) -> tuple[bool, str, dict]:
        try:
            health = self._api.health()
            cfg = self._api.server_config()
        except ServiceError as exc:
            return False, exc.detail or exc.code, {}
        if health.get("db") != "ok":
            return False, "server database unavailable", cfg
        return True, "", cfg

    @Slot(result=bool)
    def checkServer(self) -> bool:
        """Blocking check (used once at startup)."""
        self._apply(*self._probe())
        return self._ok

    @Slot()
    def recheck(self) -> None:
        """Non-blocking check for the "Retry" button."""
        if self._checking:
            return
        self._checking = True
        self.serverStatusChanged.emit()
        threading.Thread(target=lambda: self._checked.emit(*self._probe()), daemon=True).start()

    @Slot(bool, str, object)
    def _on_checked(self, ok: bool, error: str, cfg: object) -> None:
        self._checking = False
        self._apply(ok, error, cfg if isinstance(cfg, dict) else {})

    def _apply(self, ok: bool, error: str, cfg: dict) -> None:
        self._ok, self._error, self._server_config = ok, error, cfg or {}
        self._checked_once = True
        if not ok:
            log.warning("server %s unavailable: %s", self._api.base_url, error)
        self.serverStatusChanged.emit()

    @Slot(str)
    def setServerUrl(self, url: str) -> None:
        url = normalize_server_url(url)
        if not url:
            return
        self._api.base_url = url
        QSettings(config.ORG_NAME, config.APP_NAME).setValue("server/url", url)
        self.recheck()

    @property
    def google_client_id(self) -> str:
        return str(self._server_config.get("google_client_id") or "")

    serverOk = Property(bool, lambda self: self._ok, notify=serverStatusChanged)
    serverChecked = Property(bool, lambda self: self._checked_once, notify=serverStatusChanged)
    checking = Property(bool, lambda self: self._checking, notify=serverStatusChanged)
    serverError = Property(str, lambda self: self._error, notify=serverStatusChanged)
    serverUrl = Property(str, lambda self: self._api.base_url, notify=serverStatusChanged)
    googleAvailable = Property(bool, lambda self: bool(self.google_client_id), notify=serverStatusChanged)
