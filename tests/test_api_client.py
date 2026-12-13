"""Desktop app ↔ API server: the HTTP client and session handling against the live server."""

import time

import pytest

from brainfeeder.api_client import ApiClient, normalize_server_url
from brainfeeder.bridge.app_bridge import AppBridge
from brainfeeder.bridge.auth_bridge import AuthBridge
from brainfeeder.services import ServiceError, auth, keystore


def wait(app, cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end and not cond():
        app.processEvents()
        time.sleep(0.01)
    return cond()


def test_normalize_server_url():
    assert normalize_server_url(" 192.168.1.10:8000/ ") == "http://192.168.1.10:8000"
    assert normalize_server_url("https://bf.example.com") == "https://bf.example.com"


def test_unreachable_server():
    api = ApiClient("http://127.0.0.1:9")
    with pytest.raises(ServiceError) as err:
        api.health()
    assert err.value.code == "server_unreachable"
    state = AppBridge(api, load_saved=False)
    assert not state.checkServer() and state.serverChecked and state.serverError


def test_upload_with_cyrillic_filename(app_state, tmp_path):
    api = app_state.api
    token, _ = api.register("vasya", "vasya@example.com", "password123")
    api.token = token
    f = tmp_path / "Конспект по алгебре.md"
    f.write_text("# Векторы\nТекст", encoding="utf-8")
    m = api.upload_material(f)
    assert m.filename == "Конспект по алгебре.md"
    assert "Векторы" in api.material_text(m.id)
    with pytest.raises(ServiceError) as err:
        api.get_chat(999999)
    assert err.value.code == "not_found"


def test_session_restore_and_expiry(app_state, memory_keyring, qt_app):
    auth.register("ann", "ann@example.com", "password123")
    first = AuthBridge(app_state)
    first.login("ann", "password123", True)  # remember me → token in keyring
    token = keystore.get_session_token()
    assert first.loggedIn and token

    # a new app start resumes the session from keyring
    second = AuthBridge(AppBridge(type(app_state.api)(app_state.api.base_url), load_saved=False))
    second.restore()
    assert second.loggedIn and second.nickname == "ann"

    # the token is revoked on the server (e.g. signed out elsewhere) → the next call signs us out
    auth.revoke_token(token)
    expired = []
    second.sessionExpired.connect(lambda: expired.append(True))
    with pytest.raises(ServiceError):
        second._api.list_chats()
    assert wait(qt_app, lambda: not second.loggedIn)
    assert expired and keystore.get_session_token() is None


def test_login_errors_are_reported(app_state):
    bridge = AuthBridge(app_state)
    codes = []
    bridge.errorOccurred.connect(codes.append)
    bridge.login("nobody", "password123", False)
    bridge.register("ab", "bad", "short", False)
    assert codes == ["invalid_credentials", "invalid_nickname"]
    assert not bridge.loggedIn


def test_change_server_url(app_state, live_server, qt_app, monkeypatch):
    saved = {}
    monkeypatch.setattr("brainfeeder.bridge.app_bridge.QSettings.setValue", lambda self, k, v: saved.update({k: v}))
    app_state.setServerUrl("127.0.0.1:9")
    assert wait(qt_app, lambda: not app_state.checking and not app_state.serverOk)
    assert app_state.serverUrl == "http://127.0.0.1:9" and saved["server/url"] == "http://127.0.0.1:9"
    app_state.setServerUrl(live_server)
    assert wait(qt_app, lambda: not app_state.checking and app_state.serverOk)
