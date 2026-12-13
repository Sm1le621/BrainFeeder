"""Login / registration state for QML."""

from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal, Slot

from brainfeeder.bridge import log
from brainfeeder.services import ServiceError, auth, keystore
from brainfeeder.services.auth import UserInfo


class AuthBridge(QObject):
    userChanged = Signal()
    errorOccurred = Signal(str)  # error code

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._user: UserInfo | None = None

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
