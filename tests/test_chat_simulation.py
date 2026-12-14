"""A simulation next to a chat: storage (service, server, guest), the prompt and the tutor's blocks."""

import pytest

from brainfeeder.bridge.chat_bridge import ChatBridge
from brainfeeder.bridge.library_bridges import MaterialsBridge
from brainfeeder.bridge.sim_host import SimHost
from brainfeeder.bridge.web_sandbox import WebSandbox
from brainfeeder.services import ServiceError
from brainfeeder.services.prompt_builder import build_system_prompt
from test_chat_bridge import FakeProvider, bridges, qapp, wait_until  # noqa: F401  (fixtures)


def test_service_stores_the_simulation(db):
    from brainfeeder.services import auth, chat

    me = auth.register("sim_user", "sim@example.com", "password123")
    c = chat.create_chat(me.id)
    assert c.simulation is None
    chat.set_chat_simulation(me.id, c.id, "pendulum")
    assert chat.get_chat(me.id, c.id).simulation == "pendulum"
    assert chat.list_chats(me.id)[0].simulation == "pendulum"
    chat.set_chat_simulation(me.id, c.id, None)
    assert chat.get_chat(me.id, c.id).simulation is None
    with pytest.raises(ServiceError) as err:
        chat.set_chat_simulation(me.id, c.id, "../x")
    assert err.value.code == "bad_input"


def test_guest_stores_the_simulation(tmp_path):
    from brainfeeder.local_backend import LocalApi

    api = LocalApi(tmp_path / "guest.db")
    c = api.create_chat()
    assert api.set_chat_simulation(c.id, "pendulum").simulation == "pendulum"
    assert api.get_chat(c.id).simulation == "pendulum"
    assert api.set_chat_simulation(c.id, "").simulation is None


def test_prompt_puts_the_simulation_last():
    system = build_system_prompt("Rules.", [("tutor", "Ask.")], [], None, "<simulation>now</simulation>")
    assert system.index('<skill name="tutor">') < system.index("<simulation>now</simulation>")
    assert "simulation is open" not in build_system_prompt("Rules.", [], [])


@pytest.fixture
def sim_chat(bridges, qapp):  # noqa: F811
    user, a, ag, sk, _ = bridges
    host = SimHost(WebSandbox())
    ch = ChatBridge(a, ag, sk, MaterialsBridge(a), host)
    yield user, ch, host
    host.close()


def test_bridge_keeps_the_simulation_per_chat(sim_chat, qapp, monkeypatch):  # noqa: F811
    from brainfeeder.services import chat

    user, ch, host = sim_chat
    assert ch.chatSimulation == "" and not host.active
    ch.setSimulation("no-such-sim")  # ignored
    assert ch.chatSimulation == "" and not host.active

    ch.setSimulation("pendulum")  # a new chat: remembered until the first message
    assert ch.chatSimulation == "pendulum" and host.active and host.simId == "pendulum"
    ch.send("What is the period?")
    assert wait_until(qapp, lambda: not ch.generating)
    chat_id = ch.currentChatId
    assert chat.get_chat(user.id, chat_id).simulation == "pendulum"
    system = FakeProvider.seen["system"]
    assert '<simulation id="pendulum"' in system and "length_m" in system and "bf:sim-task" in system

    ch.newChat()  # another chat has no simulation
    assert ch.chatSimulation == "" and not host.active
    ch.selectChat(chat_id)
    assert ch.chatSimulation == "pendulum" and host.active

    ch.setSimulation("")
    assert chat.get_chat(user.id, chat_id).simulation is None and not host.active
    ch.send("Thanks")
    assert wait_until(qapp, lambda: not ch.generating)
    assert "<simulation" not in FakeProvider.seen["system"]


def test_bridge_applies_the_tutors_blocks(sim_chat, qapp, monkeypatch):  # noqa: F811
    _, ch, host = sim_chat
    answer = ('Let us make it longer.\n```bf:sim\n{"set": {"length_m": 2.02, "nope": 1}, "action": "reset", '
              '"note": "watch the period"}\n```\nNow you:\n```bf:sim-task\n{"goal": "Period over 3 s", '
              '"check": {"output": "period_small_s", "op": ">", "value": 3}}\n```\n'
              '```bf:quiz\n{"title": "later"}\n```')
    monkeypatch.setattr(FakeProvider, "chunks", [answer])
    ch.setSimulation("pendulum")
    ch.send("Show me")
    assert wait_until(qapp, lambda: not ch.generating)

    change, task, other = ch.messages.items[-1]["blockRefs"]
    assert other == -1
    assert host.params["length_m"] == 2.0  # snapped to the 0.05 step; the unknown parameter is ignored
    info = host.changeInfo(change)
    assert info["values"] == [{"id": "length_m", "old": 1, "new": 2.0}] and info["action"] == "reset"
    assert host.taskStatus(task) == "active"
    host.pageMessage('BF:{"t": "state", "v": {"period_small_s": 3.2}}')
    assert host.taskStatus(task) == "done"

    assert host.undo(change) and host.params["length_m"] == 1
    assert host.changeInfo(change)["undone"]
    again = host.applyBlock({"set": {"length_m": 3}})
    assert again > change and host.params["length_m"] == 3

    # the next prompt tells the tutor what happened
    monkeypatch.setattr(FakeProvider, "chunks", ["ok"])
    ch.send("Done?")
    assert wait_until(qapp, lambda: not ch.generating)
    system = FakeProvider.seen["system"]
    assert "DONE by the user" in system and "undid the tutor's change" in system
