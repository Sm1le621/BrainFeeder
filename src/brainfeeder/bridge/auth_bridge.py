"""Login / registration state for QML."""

from __future__ import annotations

import threading

from PySide6.QtCore import Property, QObject, Signal, Slot

from brainfeeder import config
from brainfeeder.bridge import log
from brainfeeder.services import ServiceError, auth, google_oauth, keystore
from brainfeeder.services.auth import UserInfo
from brainfeeder.services.google_oauth import GoogleProfile


class AuthBridge(QObject):
    userChanged = Signal()
    errorOccurred = Signal(str)  # error code
    googleBusyChanged = Signal()

    _googleDone = Signal(object, str, str)  # GoogleProfile | None, error code, detail

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._user: UserInfo | None = None
        self._google_cancel: threading.Event | None = None
        self._google_remember = True
        self._googleDone.connect(self._on_google_done)

    @property
    def user(self) -> UserInfo | None:
        return self._user

    def _set_user(self, user: UserInfo | None) -> None:
        self._user = user
        self.userChanged.emit()

    def _remember(self, user: UserInfo, remember: bool) -> None:
        if remember:
            keystore.set_session_token(auth.create_remember_token(user.id))
        else:
            keystore.delete_session_token()

    @Slot()
    def restore(self) -> None:
        token = keystore.get_session_token()
        if not token:
            return
        try:
            user = auth.user_from_token(token)
        except Exception:  # noqa: BLE001
            log.exception("restore session failed")
            return
        if user is None:
            keystore.delete_session_token()
        else:
            self._set_user(user)

    @Slot(str, str, str, bool)
    def register(self, nickname: str, email: str, password: str, remember: bool) -> None:
        try:
            user = auth.register(nickname, email, password)
            self._remember(user, remember)
        except ServiceError as exc:
            self.errorOccurred.emit(exc.code)
            return
        except Exception:  # noqa: BLE001
            log.exception("register failed")
            self.errorOccurred.emit("db_error")
            return
        self._set_user(user)

    @Slot(str, str, bool)
    def login(self, login_name: str, password: str, remember: bool) -> None:
        try:
            user = auth.login(login_name, password)
            self._remember(user, remember)
        except ServiceError as exc:
            self.errorOccurred.emit(exc.code)
            return
        except Exception:  # noqa: BLE001
            log.exception("login failed")
            self.errorOccurred.emit("db_error")
            return
        self._set_user(user)

    # --- Google ------------------------------------------------------------------
    @Slot(bool)
    def signInWithGoogle(self, remember: bool) -> None:
        if self._google_cancel is not None:
            return
        client_id, client_secret = config.google_client()
        if not client_id or not client_secret:
            self.errorOccurred.emit("google_not_configured")
            return
        cancel = threading.Event()
        self._google_cancel = cancel
        self._google_remember = remember
        self.googleBusyChanged.emit()

        def work() -> None:
            try:
                profile = google_oauth.sign_in(client_id, client_secret, cancel)
                self._googleDone.emit(profile, "", "")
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
    def _on_google_done(self, profile: GoogleProfile | None, code: str, detail: str) -> None:
        cancelled = self._google_cancel is not None and self._google_cancel.is_set()
        self._google_cancel = None
        self.googleBusyChanged.emit()
        if profile is None:
            if code and not (cancelled and code == "google_cancelled"):
                log.warning("google sign-in error: %s %s", code, detail)
                self.errorOccurred.emit(code)
            return
        try:
            user = auth.login_google(profile)
            self._remember(user, self._google_remember)
        except ServiceError as exc:
            self.errorOccurred.emit(exc.code)
            return
        except Exception:  # noqa: BLE001
            log.exception("google login failed")
            self.errorOccurred.emit("db_error")
            return
        self._set_user(user)

    googleAvailable = Property(bool, lambda self: all(config.google_client()), constant=True)
    googleBusy = Property(bool, lambda self: self._google_cancel is not None, notify=googleBusyChanged)

    @Slot()
    def logout(self) -> None:
        token = keystore.get_session_token()
        if token:
            try:
                auth.revoke_token(token)
            except Exception:  # noqa: BLE001
                log.exception("revoke token failed")
            keystore.delete_session_token()
        self._set_user(None)

    loggedIn = Property(bool, lambda self: self._user is not None, notify=userChanged)
    userId = Property(int, lambda self: self._user.id if self._user else 0, notify=userChanged)
    nickname = Property(str, lambda self: self._user.nickname if self._user else "", notify=userChanged)
    email = Property(str, lambda self: self._user.email if self._user else "", notify=userChanged)
