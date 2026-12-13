"""End-to-end chat flow through the Qt bridge with a fake provider (no network)."""

import threading
import time

import pytest
from PySide6.QtCore import QCoreApplication

from brainfeeder import providers
from brainfeeder.bridge.agent_bridge import AgentBridge
from brainfeeder.bridge.auth_bridge import AuthBridge
from brainfeeder.bridge.chat_bridge import ChatBridge
from brainfeeder.bridge.library_bridges import MaterialsBridge, SkillsBridge
from brainfeeder.providers.base import Provider, ProviderError
from brainfeeder.services import auth, chat, keystore, skills


class FakeProvider(Provider):
    id = "fake"
    display_name = "Fake"
    seen: dict = {}
    chunks = ["Hel", "lo", "!"]
    error: str | None = None
    gate: threading.Event | None = None

    def stream(self, system, messages, model, stop):
        FakeProvider.seen = {"system": system, "messages": messages, "model": model}
        for i, c in enumerate(self.chunks):
            if FakeProvider.gate is not None and i == 1:
                FakeProvider.gate.wait(2)  # simulate waiting for the next network chunk
            if stop.is_set():
                return
            yield c
        if FakeProvider.error:
            raise ProviderError(FakeProvider.error, "boom")

    def list_models(self):
        return ["fake-1"]


@pytest.fixture
def qapp():
    return QCoreApplication.instance() or QCoreApplication([])


@pytest.fixture
def bridges(db, qapp, monkeypatch):
    monkeypatch.setitem(providers.PROVIDERS, "fake", FakeProvider)
    FakeProvider.error = None
    FakeProvider.gate = None
    user = auth.register("streamer", "s@example.com", "password123")
    a = AuthBridge()
    ag = AgentBridge(a)
    sk = SkillsBridge(a)
    ma = MaterialsBridge(a)
    ch = ChatBridge(a, ag, sk, ma)
    a.login("streamer", "password123", False)
    ag.save("fake", "fake-1", "Be brief.")
    keystore.set_api_key(user.id, "fake", "k")
    return user, a, ag, sk, ch


def wait_until(qapp, cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        qapp.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return False


def test_send_streams_and_persists(bridges, qapp):
    user, _, _, sk, ch = bridges
    sk.create("", "", "---\nname: tutor\n---\nAsk questions.")
    ch.toggleSkill(sk.model.get(0)["skillId"])

    ch.send("What is 2+2?")
    assert ch.generating
    assert wait_until(qapp, lambda: not ch.generating)

    items = ch.messages.items
    assert [m["role"] for m in items] == ["user", "assistant"]
    assert items[1]["content"] == "Hello!" and items[1]["streaming"] is False

    saved = chat.get_messages(user.id, ch.currentChatId)
    assert [m.content for m in saved] == ["What is 2+2?", "Hello!"]
    assert chat.get_chat(user.id, ch.currentChatId).skill_ids  # pending selection persisted
    assert "Be brief." in FakeProvider.seen["system"]
    assert '<skill name="tutor">' in FakeProvider.seen["system"]
    assert FakeProvider.seen["messages"][-1] == {"role": "user", "content": "What is 2+2?"}


def test_missing_key_reports_error(bridges, qapp):
    user, _, _, _, ch = bridges
    keystore.delete_api_key(user.id, "fake")
    errors = []
    ch.errorOccurred.connect(lambda code, detail: errors.append(code))
    ch.send("hi")
    assert errors == ["no_api_key"]
    assert not ch.generating and ch.messages.count == 0


def test_provider_error_keeps_partial_text(bridges, qapp):
    _, _, _, _, ch = bridges
    FakeProvider.error = "rate_limit"
    errors = []
    ch.errorOccurred.connect(lambda code, detail: errors.append(code))
    ch.send("hi")
    assert wait_until(qapp, lambda: not ch.generating)
    assert errors == ["rate_limit"]
    assert ch.messages.items[-1]["content"] == "Hello!"


def test_stop_interrupts_generation(bridges, qapp):
    user, _, _, _, ch = bridges
    FakeProvider.gate = threading.Event()
    ch.send("long answer please")
    assert wait_until(qapp, lambda: ch.messages.count == 2 and ch.messages.items[-1]["content"] == "Hel")
    ch.stop()
    FakeProvider.gate.set()
    assert wait_until(qapp, lambda: not ch.generating)
    assert chat.get_messages(user.id, ch.currentChatId)[-1].content == "Hel"
