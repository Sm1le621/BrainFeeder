"""Guest mode: works with no server at all, data in a local SQLite file."""

import time

import pytest
from PySide6.QtCore import QSettings
from sqlalchemy import inspect, text

from brainfeeder import providers
from brainfeeder.api_client import ApiClient
from brainfeeder.bridge.agent_bridge import AgentBridge
from brainfeeder.bridge.app_bridge import AppBridge
from brainfeeder.bridge.auth_bridge import AuthBridge
from brainfeeder.bridge.chat_bridge import ChatBridge
from brainfeeder.bridge.library_bridges import MaterialsBridge, SkillsBridge
from brainfeeder.db import session as db_session
from brainfeeder.db.local import open_local_db
from brainfeeder.local_backend import GUEST_USER_ID, LocalApi, guest_db_path
from brainfeeder.providers.base import Provider
from brainfeeder.services import keystore

OFFLINE = "http://127.0.0.1:9"  # nothing listens there


class EchoProvider(Provider):
    id = "echo"
    display_name = "Echo"

    def stream(self, system, messages, model, stop, speed="balanced"):
        yield "echo: " + messages[-1]["content"]

    def list_models(self):
        return ["echo-1"]


@pytest.fixture
def guest_env(tmp_path, monkeypatch):
    saved_engine = db_session.current()
    settings_file = str(tmp_path / "settings.ini")
    monkeypatch.setattr(AuthBridge, "_settings", staticmethod(lambda: QSettings(settings_file, QSettings.Format.IniFormat)))
    monkeypatch.setitem(providers.PROVIDERS, "echo", EchoProvider)
    yield tmp_path
    db_session.restore(saved_engine)


def wait(app, cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end and not cond():
        app.processEvents()
        time.sleep(0.01)
    return cond()


def make_bridges(sim_host=None):
    state = AppBridge(ApiClient(OFFLINE), load_saved=False)
    assert not state.checkServer()  # the server is down
    auth = AuthBridge(state)
    agent = AgentBridge(auth)
    skills, materials = SkillsBridge(auth), MaterialsBridge(auth)
    chat = ChatBridge(auth, agent, skills, materials, sim_host)
    return state, auth, agent, skills, materials, chat


def test_guest_works_offline_end_to_end(guest_env, qt_app):
    state, auth, agent, skills, materials, chat = make_bridges()
    auth.continueAsGuest(True)
    assert auth.loggedIn and auth.isGuest and auth.userId == GUEST_USER_ID
    assert guest_db_path().exists()

    agent.save("echo", "echo-1", "Be brief")
    keystore.set_api_key(GUEST_USER_ID, "echo", "k")
    assert skills.create("tutor", "", "Ask questions")
    note = guest_env / "notes.md"
    note.write_text("# Тема\nЛокальный конспект", encoding="utf-8")
    materials.importFiles([note.as_uri()])
    assert wait(qt_app, lambda: materials.model.count == 1)

    chat.send("Привет")
    assert wait(qt_app, lambda: not chat.generating)
    assert [m["content"] for m in chat.messages.items] == ["Привет", "echo: Привет"]
    assert chat.chats.count == 1

    # next app start: guest mode is remembered and the local data is still there
    state2, auth2, agent2, skills2, materials2, chat2 = make_bridges()
    auth2.restore()
    assert auth2.isGuest
    assert agent2.model == "echo-1" and skills2.model.count == 1 and chat2.chats.count == 1

    # leaving guest mode switches data calls back to the server
    auth2.logout()
    assert not auth2.loggedIn and not auth2.isGuest
    assert not state2.api.is_local
    assert not AuthBridge.guest_remembered()


def test_not_remembered_guest(guest_env):
    _, auth, *_ = make_bridges()
    auth.continueAsGuest(False)
    assert auth.isGuest and not AuthBridge.guest_remembered()


def test_old_guest_database_gets_new_columns(guest_env):
    path = guest_env / "old.db"
    engine = open_local_db(path)
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE messages DROP COLUMN duration_ms"))
    assert "duration_ms" not in {c["name"] for c in inspect(engine).get_columns("messages")}
    engine = open_local_db(path)  # app update: the column is added back
    assert "duration_ms" in {c["name"] for c in inspect(engine).get_columns("messages")}
    api = LocalApi(path)
    c = api.create_chat()
    api.add_message(c.id, "assistant", "hi", "echo", "echo-1", 1500)
    assert api.get_messages(c.id)[0].duration_ms == 1500


def test_local_api_cascade_delete(guest_env):
    api = LocalApi(guest_env / "g.db")
    s = api.create_skill("s", "", "x")
    c = api.create_chat()
    api.set_chat_skills(c.id, [s.id])
    api.add_message(c.id, "user", "hello")
    api.delete_chat(c.id)
    assert api.list_chats() == [] and [x.name for x in api.list_skills()] == ["s"]
