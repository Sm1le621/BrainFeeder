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

    script: list = []  # per-attempt behaviour: "ok" | ("fail", code) | ("partial_fail", code)
    calls = 0

    def stream(self, system, messages, model, stop, speed="balanced"):
        FakeProvider.seen = {"system": system, "messages": messages, "model": model, "speed": speed}
        FakeProvider.calls += 1
        step = FakeProvider.script.pop(0) if FakeProvider.script else "ok"
        if isinstance(step, tuple) and step[0] == "fail":
            raise ProviderError(step[1], "simulated")
        if isinstance(step, tuple) and step[0] == "partial_fail":
            yield "Partial "
            raise ProviderError(step[1], "dropped mid-stream")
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
def bridges(app_state, qapp, monkeypatch):
    monkeypatch.setitem(providers.PROVIDERS, "fake", FakeProvider)
    FakeProvider.error = None
    FakeProvider.gate = None
    FakeProvider.script = []
    FakeProvider.calls = 0
    from brainfeeder.bridge import chat_bridge
    monkeypatch.setattr(chat_bridge, "RETRY_DELAYS", (0.01, 0.01))
    monkeypatch.setattr(chat_bridge, "RATE_LIMIT_DELAYS", (0.01, 0.01))
    user = auth.register("streamer", "s@example.com", "password123")
    a = AuthBridge(app_state)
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


def test_retries_after_connection_error(bridges, qapp):
    user, _, _, _, ch = bridges
    FakeProvider.script = [("fail", "connection")]
    errors = []
    ch.errorOccurred.connect(lambda code, detail: errors.append(code))
    ch.send("hi")
    assert wait_until(qapp, lambda: not ch.generating)
    assert errors == [] and FakeProvider.calls == 2
    assert ch.messages.items[-1]["content"] == "Hello!"
    saved = chat.get_messages(user.id, ch.currentChatId)[-1]
    assert saved.content == "Hello!" and saved.duration_ms is not None and saved.model == "fake-1"


def test_partial_output_is_discarded_before_retry(bridges, qapp):
    _, _, _, _, ch = bridges
    FakeProvider.script = [("partial_fail", "server")]
    ch.send("hi")
    assert wait_until(qapp, lambda: not ch.generating)
    assert ch.messages.items[-1]["content"] == "Hello!"  # not "Partial Hello!"


def test_gives_up_after_max_attempts(bridges, qapp):
    _, _, _, _, ch = bridges
    FakeProvider.script = [("fail", "rate_limit")] * 3
    errors = []
    ch.errorOccurred.connect(lambda code, detail: errors.append(code))
    ch.send("hi")
    assert wait_until(qapp, lambda: not ch.generating)
    assert errors == ["rate_limit"] and FakeProvider.calls == 3
    assert [m["role"] for m in ch.messages.items] == ["user"]  # empty placeholder removed


def test_non_retryable_error_is_not_retried(bridges, qapp):
    _, _, _, _, ch = bridges
    FakeProvider.script = [("fail", "auth")]
    errors = []
    ch.errorOccurred.connect(lambda code, detail: errors.append(code))
    ch.send("hi")
    assert wait_until(qapp, lambda: not ch.generating)
    assert errors == ["auth"] and FakeProvider.calls == 1


def test_retry_slot_answers_last_message(bridges, qapp):
    user, _, ag, _, ch = bridges
    FakeProvider.script = [("fail", "auth")]
    ch.send("question")
    assert wait_until(qapp, lambda: not ch.generating)
    assert ch.messages.items[-1]["role"] == "user"
    ag.setSpeed("fast")
    ch.retry()
    assert wait_until(qapp, lambda: not ch.generating)
    assert [m.role for m in chat.get_messages(user.id, ch.currentChatId)] == ["user", "assistant"]
    assert FakeProvider.seen["speed"] == "fast"


def test_falls_back_to_lite_model_when_overloaded(bridges, qapp, monkeypatch):
    user, _, ag, _, ch = bridges
    ag._models["fake"] = ["fake-1", "fake-1-lite"]
    FakeProvider.script = [("fail", "server"), ("fail", "server")]
    ch.send("hi")
    assert wait_until(qapp, lambda: not ch.generating)
    assert FakeProvider.calls == 3 and FakeProvider.seen["model"] == "fake-1-lite"
    assert ch.messages.items[-1]["model"] == "fake-1-lite"
    assert chat.get_messages(user.id, ch.currentChatId)[-1].model == "fake-1-lite"


def test_fallback_model_helper():
    from brainfeeder.bridge.chat_bridge import fallback_model

    assert fallback_model("gemini-3.5-flash", ["gemini-3.5-flash", "gemini-3.5-flash-lite"]) == "gemini-3.5-flash-lite"
    assert fallback_model("gemini-3.5-flash-lite", ["gemini-3.5-flash-lite"]) is None
    assert fallback_model("claude-opus-5-5", ["claude-opus-5-5"]) is None


def contents(ch):
    return [m["content"] for m in ch.messages.items]


def ask(qapp, ch, text, answer):
    FakeProvider.chunks = [answer]
    ch.send(text)
    assert wait_until(qapp, lambda: not ch.generating)


def test_branches_edit_regenerate_switch(bridges, qapp, monkeypatch):
    user, _, _, _, ch = bridges
    monkeypatch.setattr(FakeProvider, "chunks", ["a1"])
    ask(qapp, ch, "q1", "a1")
    ask(qapp, ch, "q2", "a2")

    # another answer to q1: the model sees only q1; the old branch can be opened again
    FakeProvider.chunks = ["a1b"]
    ch.regenerate(1)
    assert contents(ch) == ["q1", ""] and ch.generating
    assert wait_until(qapp, lambda: not ch.generating)
    assert contents(ch) == ["q1", "a1b"]
    assert FakeProvider.seen["messages"] == [{"role": "user", "content": "q1"}]
    versions = ch.messages.items[1]["siblings"]
    assert len(versions) == 2 and versions[1] == ch.messages.items[1]["messageId"]
    rows = []
    ch.branchChanged.connect(rows.append)
    ch.selectBranch(1, versions[0])
    assert contents(ch) == ["q1", "a1", "q2", "a2"] and rows == [1]

    # an edited question gets its own answer; the first message can be edited too
    FakeProvider.chunks = ["a2b"]
    assert ch.editMessage(2, " q2 better ")
    assert wait_until(qapp, lambda: not ch.generating)
    assert contents(ch) == ["q1", "a1", "q2 better", "a2b"] and len(ch.messages.items[2]["siblings"]) == 2
    assert [m["content"] for m in FakeProvider.seen["messages"]] == ["q1", "a1", "q2 better"]
    assert not ch.editMessage(1, "not a question") and not ch.editMessage(0, "  ")
    FakeProvider.chunks = ["new"]
    assert ch.editMessage(0, "q0")
    assert wait_until(qapp, lambda: not ch.generating)
    assert contents(ch) == ["q0", "new"]
    assert [m.content for m in chat.get_messages(user.id, ch.currentChatId)] == ["q0", "new"]


def test_failed_regenerate_brings_the_old_answer_back(bridges, qapp, monkeypatch):
    _, _, _, _, ch = bridges
    monkeypatch.setattr(FakeProvider, "chunks", ["a1"])
    ask(qapp, ch, "q1", "a1")
    ask(qapp, ch, "q2", "a2")
    FakeProvider.script = [("fail", "auth")]
    ch.regenerate(1)
    assert wait_until(qapp, lambda: not ch.generating)
    assert contents(ch) == ["q1", "a1", "q2", "a2"]
    ask(qapp, ch, "q3", "a3")                      # and the chat goes on from there
    assert contents(ch) == ["q1", "a1", "q2", "a2", "q3", "a3"]
    assert len(FakeProvider.seen["messages"]) == 5
