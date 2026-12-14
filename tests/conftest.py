from __future__ import annotations

import keyring
import pytest
from PySide6.QtGui import QGuiApplication
from keyring.backend import KeyringBackend
from keyring.errors import PasswordDeleteError
from sqlalchemy import text

from brainfeeder import config
from brainfeeder.db import session as db_session
from brainfeeder.db.models import Base


@pytest.fixture(scope="session", autouse=True)
def qt_app():
    """One GUI application for the whole run: icon rendering needs QGuiApplication, and Qt allows
    only one application object per process (a bare QCoreApplication would make QPixmap crash).
    Qt WebEngine (the simulation sandbox) has to be initialised before it, as in main()."""
    from brainfeeder.bridge import web_sandbox

    if QGuiApplication.instance() is None:
        web_sandbox.prepare()
    return QGuiApplication.instance() or QGuiApplication([])


class MemoryKeyring(KeyringBackend):
    priority = 1

    def __init__(self) -> None:
        super().__init__()
        self.store: dict[tuple[str, str], str] = {}

    def get_password(self, service, username):
        return self.store.get((service, username))

    def set_password(self, service, username, password):
        self.store[(service, username)] = password

    def delete_password(self, service, username):
        if (service, username) not in self.store:
            raise PasswordDeleteError(username)
        del self.store[(service, username)]


@pytest.fixture(autouse=True)
def memory_keyring():
    previous = keyring.get_keyring()
    backend = MemoryKeyring()
    keyring.set_keyring(backend)
    yield backend
    keyring.set_keyring(previous)


@pytest.fixture(autouse=True)
def tmp_data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)
    return tmp_path


@pytest.fixture(autouse=True)
def keep_db_engine():
    """A test that opens a guest database (LocalApi) switches the global engine: put it back."""
    saved = db_session.current()
    yield
    db_session.restore(saved)


@pytest.fixture(scope="session")
def _test_engine():
    url = config.test_database_url()
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    engine = db_session.init_engine(url)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"Test database unavailable: {exc}")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def db(_test_engine):
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with _test_engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    return _test_engine


@pytest.fixture(scope="session")
def live_server(_test_engine):
    """The real API server on a random port (uvicorn in a background thread, test database)."""
    import socket
    import threading
    import time

    import uvicorn

    from brainfeeder_server.app import create_app

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(run_migrations=False), host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(200):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


@pytest.fixture
def app_state(db, live_server):
    """AppBridge connected to the live server (saved user settings are not touched)."""
    from brainfeeder.api_client import ApiClient
    from brainfeeder.bridge.app_bridge import AppBridge

    state = AppBridge(ApiClient(live_server), load_saved=False)
    assert state.checkServer()
    return state


@pytest.fixture(autouse=True)
def isolated_session_settings(tmp_path, monkeypatch):
    """Tests never read or write the user's real app settings (e.g. the remembered guest mode)."""
    from PySide6.QtCore import QSettings

    from brainfeeder.bridge.auth_bridge import AuthBridge

    path = str(tmp_path / "session-settings.ini")
    monkeypatch.setattr(AuthBridge, "_settings", staticmethod(lambda: QSettings(path, QSettings.Format.IniFormat)))
