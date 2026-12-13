"""Login / registration state for QML."""

from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot

from brainfeeder import config
from brainfeeder.bridge import log
from brainfeeder.providers import PROVIDERS
from brainfeeder.services import ServiceError, auth, google_oauth, keystore
from brainfeeder.services.auth import UserInfo
from brainfeeder.services.google_oauth import GoogleProfile


class AuthBridge(QObject):
    userChanged = Signal()      # a different user signed in/out: other bridges reload
    profileChanged = Signal()   # same user, profile flags changed (e.g. Google linked)
    errorOccurred = Signal(str)  # error code
    googleBusyChanged = Signal()
    googleLinked = Signal()    # Google account attached to the current user
    googleUnlinked = Signal()
    accountDeleted = Signal()

    _googleDone = Signal(object, str, str)  # GoogleProfile | None, error code, detail

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._user: UserInfo | None = None
        self._google_cancel: threading.Event | None = None
        self._google_remember = True
        self._google_mode = "login"  # "login" | "link"
        self._googleDone.connect(self._on_google_done)

    @property
    def user(self) -> UserInfo | None:
        return self._user

    def _set_user(self, user: UserInfo | None) -> None:
        self._user = user
        self.userChanged.emit()
        self.profileChanged.emit()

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
            self._user = auth.unlink_google(self._user.id)
        except ServiceError as exc:
            self.errorOccurred.emit(exc.code)
            return
        except Exception:  # noqa: BLE001
            log.exception("unlink google failed")
            self.errorOccurred.emit("db_error")
            return
        self.profileChanged.emit()
        self.googleUnlinked.emit()

    def _start_google(self, mode: str, remember: bool) -> None:
        if self._google_cancel is not None:
            return
        client_id, client_secret = config.google_client()
        if not client_id or not client_secret:
            self.errorOccurred.emit("google_not_configured")
            return
        cancel = threading.Event()
        self._google_cancel = cancel
        self._google_remember = remember
        self._google_mode = mode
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
            if self._google_mode == "link":
                if self._user is None:
                    return
                user = auth.link_google(self._user.id, profile)
            else:
                user = auth.login_google(profile)
                self._remember(user, self._google_remember)
        except ServiceError as exc:
            self.errorOccurred.emit(exc.code)
            return
        except Exception:  # noqa: BLE001
            log.exception("google login failed")
            self.errorOccurred.emit("db_error")
            return
        if self._google_mode == "link":
            self._user = user  # same user, refreshed flags; don't reload the whole app
            self.profileChanged.emit()
            self.googleLinked.emit()
        else:
            self._set_user(user)

    googleAvailable = Property(bool, lambda self: all(config.google_client()), constant=True)
    googleBusy = Property(bool, lambda self: self._google_cancel is not None, notify=googleBusyChanged)

    @Slot(str, result=bool)
    def deleteAccount(self, confirm_nickname: str) -> bool:
        """Delete the signed-in account with all chats, skills, materials and API keys."""
        user = self._user
        if user is None or confirm_nickname.strip() != user.nickname:
            return False
        try:
            files = auth.delete_account(user.id)
        except ServiceError as exc:
            self.errorOccurred.emit(exc.code)
            return False
        except Exception:  # noqa: BLE001
            log.exception("delete account failed")
            self.errorOccurred.emit("db_error")
            return False
        for path in files:
            try:
                Path(path).unlink(missing_ok=True)
            except OSError:
                log.warning("could not delete material file %s", path)
        for provider in PROVIDERS:
            keystore.delete_api_key(user.id, provider)
        keystore.delete_session_token()
        log.info("account %s deleted", user.id)
        self._set_user(None)
        self.accountDeleted.emit()
        return True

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
    googleLinkedState = Property(bool, lambda self: bool(self._user and self._user.google_linked), notify=profileChanged)
    hasPassword = Property(bool, lambda self: bool(self._user and self._user.has_password), notify=profileChanged)
