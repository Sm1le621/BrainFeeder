"""Login / registration state for QML (accounts live on the API server)."""

from __future__ import annotations

import threading

from PySide6.QtCore import Property, QObject, QSettings, Signal, Slot

from brainfeeder.api_client import ApiClient
from brainfeeder.bridge import log
from brainfeeder import config
from brainfeeder.bridge.app_bridge import AppBridge
from brainfeeder.local_backend import LocalApi
from brainfeeder.providers import PROVIDERS
from brainfeeder.services import ServiceError, google_oauth, keystore
from brainfeeder.services.auth import UserInfo
from brainfeeder.services.google_oauth import AuthCode


class AuthBridge(QObject):
    userChanged = Signal()      # a different user signed in/out: other bridges reload
    profileChanged = Signal()   # same user, profile flags changed (e.g. Google linked)
    errorOccurred = Signal(str)  # error code
    googleBusyChanged = Signal()
    googleLinked = Signal()     # Google account attached to the current user
    googleUnlinked = Signal()
    accountDeleted = Signal()
    sessionExpired = Signal()   # the server no longer accepts our token

    _googleDone = Signal(object, str, str)  # AuthCode | None, error code, detail
    _unauthorized = Signal()

    def __init__(self, app_state: AppBridge, parent=None) -> None:
        super().__init__(parent)
        self._app = app_state
        self._api: ApiClient = app_state.remote   # accounts always live on the server
        self._backend = app_state.api             # data: server or local guest database
        self._guest = False
        self._user: UserInfo | None = None
        self._google_cancel: threading.Event | None = None
        self._google_remember = True
        self._google_mode = "login"  # "login" | "link"
        self._googleDone.connect(self._on_google_done)
        self._unauthorized.connect(self._on_unauthorized)
        # may be called from worker threads → hop to the GUI thread via a queued signal
        self._api.on_unauthorized = self._unauthorized.emit
        app_state.serverStatusChanged.connect(self.googleAvailableChanged)

    @property
    def user(self) -> UserInfo | None:
        return self._user

    def _set_user(self, user: UserInfo | None) -> None:
        self._user = user
        self.userChanged.emit()
        self.profileChanged.emit()

    def _start_session(self, token: str, user: UserInfo, remember: bool) -> None:
        if self._guest:
            self._leave_guest()
        self._api.token = token
        if remember:
            keystore.set_session_token(token)
        else:
            keystore.delete_session_token()
        self._set_user(user)

    def _fail(self, exc: Exception, what: str) -> None:
        if isinstance(exc, ServiceError):
            self.errorOccurred.emit(exc.code)
        else:
            log.exception("%s failed", what)
            self.errorOccurred.emit("unknown")

    @Slot()
    def _on_unauthorized(self) -> None:
        if self._user is None:
            return
        log.info("session rejected by the server, signing out")
        keystore.delete_session_token()
        self._api.token = None
        self._set_user(None)
        self.sessionExpired.emit()

    # --- guest mode (local, no server) ---------------------------------------------------------
    @staticmethod
    def _settings() -> QSettings:
        return QSettings(config.ORG_NAME, config.APP_NAME)

    @staticmethod
    def guest_remembered() -> bool:
        return str(AuthBridge._settings().value("session/guest", "false")).lower() == "true"

    @Slot(bool)
    def continueAsGuest(self, remember: bool) -> None:
        """Work offline with a local profile: data stays in %APPDATA%/BrainFeeder/guest.db."""
        try:
            local = LocalApi()
        except Exception:  # noqa: BLE001
            log.exception("cannot open the local guest database")
            self.errorOccurred.emit("guest_unavailable")
            return
        self._backend.use_local(local)
        self._guest = True
        self._settings().setValue("session/guest", "true" if remember else "false")
        log.info("guest mode (local database)")
        self._set_user(local.user)

    def _leave_guest(self) -> None:
        self._backend.use_remote()
        self._guest = False
        self._settings().setValue("session/guest", "false")

    @Slot()
    def restore(self) -> None:
        """Resume the remembered session: guest mode, or a server token from keyring."""
        if self._user is not None:
            return
        if self.guest_remembered():
            self.continueAsGuest(True)
            return
        token = keystore.get_session_token()
        if not token:
            return
        self._api.token = token
        try:
            user = self._api.me()
        except ServiceError as exc:
            if exc.code == "unauthorized":
                keystore.delete_session_token()
            self._api.token = None
            return
        self._set_user(user)

    @Slot(str, str, str, bool)
    def register(self, nickname: str, email: str, password: str, remember: bool) -> None:
        try:
            token, user = self._api.register(nickname, email, password)
        except Exception as exc:  # noqa: BLE001
            self._fail(exc, "register")
            return
        self._start_session(token, user, remember)

    @Slot(str, str, bool)
    def login(self, login_name: str, password: str, remember: bool) -> None:
        try:
            token, user = self._api.login(login_name, password)
        except Exception as exc:  # noqa: BLE001
            self._fail(exc, "login")
            return
        self._start_session(token, user, remember)

    # --- Google ------------------------------------------------------------------------------
    googleAvailableChanged = Signal()

    @Slot(bool)
    def signInWithGoogle(self, remember: bool) -> None:
        self._start_google("login", remember)

    @Slot()
    def linkGoogle(self) -> None:
        if self._user is not None:
            self._start_google("link", True)

    @Slot()
    def unlinkGoogle(self) -> None:
        if self._user is None:
            return
        try:
            self._user = self._api.unlink_google()
        except Exception as exc:  # noqa: BLE001
            self._fail(exc, "unlink google")
            return
        self.profileChanged.emit()
        self.googleUnlinked.emit()

    def _start_google(self, mode: str, remember: bool) -> None:
        if self._google_cancel is not None:
            return
        client_id = self._app.google_client_id
        if not client_id:
            self.errorOccurred.emit("google_not_configured")
            return
        cancel = threading.Event()
        self._google_cancel = cancel
        self._google_remember = remember
        self._google_mode = mode
        self.googleBusyChanged.emit()

        def work() -> None:
            try:
                self._googleDone.emit(google_oauth.authorize(client_id, cancel), "", "")
            except ServiceError as exc:
                self._googleDone.emit(None, exc.code, exc.detail)
            except Exception as exc:  # noqa: BLE001
                log.exception("google sign-in failed")
                self._googleDone.emit(None, "google_failed", str(exc))

        threading.Thread(target=work, daemon=True).start()

    @Slot()
    def cancelGoogle(self) -> None:
        if self._google_cancel is not None:
            self._google_cancel.set()

    @Slot(object, str, str)
    def _on_google_done(self, code: AuthCode | None, error: str, detail: str) -> None:
        cancelled = self._google_cancel is not None and self._google_cancel.is_set()
        self._google_cancel = None
        self.googleBusyChanged.emit()
        if code is None:
            if error and not (cancelled and error == "google_cancelled"):
                log.warning("google sign-in error: %s %s", error, detail)
                self.errorOccurred.emit(error)
            return
        try:
            if self._google_mode == "link":
                if self._user is None:
                    return
                self._user = self._api.link_google(code)
                self.profileChanged.emit()
                self.googleLinked.emit()
            else:
                token, user = self._api.login_google(code)
                self._start_session(token, user, self._google_remember)
        except Exception as exc:  # noqa: BLE001
            self._fail(exc, "google sign-in")

    googleAvailable = Property(bool, lambda self: self._app.googleAvailable, notify=googleAvailableChanged)
    googleBusy = Property(bool, lambda self: self._google_cancel is not None, notify=googleBusyChanged)

    # --- account ------------------------------------------------------------------------------
    @Slot(str, result=bool)
    def deleteAccount(self, confirm_nickname: str) -> bool:
        """Delete the account on the server, then forget this device's keys for it."""
        user = self._user
        if user is None or confirm_nickname.strip() != user.nickname:
            return False
        try:
            self._api.delete_account(confirm_nickname.strip())
        except Exception as exc:  # noqa: BLE001
            self._fail(exc, "delete account")
            return False
        for provider in PROVIDERS:
            keystore.delete_api_key(user.id, provider)
        keystore.delete_session_token()
        self._api.token = None
        log.info("account %s deleted", user.id)
        self._set_user(None)
        self.accountDeleted.emit()
        return True

    @Slot()
    def logout(self) -> None:
        if self._guest:
            self._leave_guest()
            self._set_user(None)
            return
        if self._api.token:
            try:
                self._api.logout()
            except ServiceError:
                pass  # offline: the token is forgotten locally anyway
        keystore.delete_session_token()
        self._api.token = None
        self._set_user(None)

    loggedIn = Property(bool, lambda self: self._user is not None, notify=userChanged)
    isGuest = Property(bool, lambda self: self._guest, notify=userChanged)
    userId = Property(int, lambda self: self._user.id if self._user else 0, notify=userChanged)
    nickname = Property(str, lambda self: self._user.nickname if self._user else "", notify=userChanged)
    email = Property(str, lambda self: self._user.email if self._user else "", notify=userChanged)
    googleLinkedState = Property(bool, lambda self: bool(self._user and self._user.google_linked), notify=profileChanged)
    hasPassword = Property(bool, lambda self: bool(self._user and self._user.has_password), notify=profileChanged)
