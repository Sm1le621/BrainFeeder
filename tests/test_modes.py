"""Built-in agent modes: files, prompt, storage (service, server, guest) and the chat bridge."""

import pytest

from brainfeeder.services import ServiceError, modes
from brainfeeder.services.prompt_builder import build_system_prompt
from test_chat_bridge import FakeProvider, bridges, qapp, wait_until  # noqa: F401  (fixtures)


def test_builtin_modes_are_complete():
    found = modes.all_modes()
    assert [m.id for m in found] == modes.ORDER
    for m in found:
        assert m.name and m.description and len(m.body) > 200
        assert not m.body.startswith("---")  # frontmatter is stripped


def test_get_mode():
    assert modes.get_mode("socratic").name == "Socrates"
    assert modes.get_mode("") is None and modes.get_mode(None) is None
    assert modes.get_mode("from-a-newer-version") is None


def test_prompt_puts_the_mode_after_rules_and_before_skills():
    system = build_system_prompt("Rules.", [("tutor", "Ask.")], [], ("Socrates", "Ask questions."))
    assert system.index("Rules.") < system.index('<mode name="Socrates">') < system.index('<skill name="tutor">')
    assert "Ask questions." in system
    assert "<mode" not in build_system_prompt("Rules.", [], [])


def test_service_stores_the_mode(db):
    from brainfeeder.services import auth, chat

    me = auth.register("mode_user", "mode@example.com", "password123")
    c = chat.create_chat(me.id)
    assert c.mode is None
    chat.set_chat_mode(me.id, c.id, "examiner")
    assert chat.get_chat(me.id, c.id).mode == "examiner"
    assert chat.list_chats(me.id)[0].mode == "examiner"
    chat.set_chat_mode(me.id, c.id, "")
    assert chat.get_chat(me.id, c.id).mode is None
    with pytest.raises(ServiceError) as err:
        chat.set_chat_mode(me.id, c.id, "../../etc")
    assert err.value.code == "bad_input"


def test_guest_stores_the_mode(tmp_path):
    from brainfeeder.local_backend import LocalApi

    api = LocalApi(tmp_path / "guest.db")
    c = api.create_chat()
    assert api.set_chat_mode(c.id, "simple").mode == "simple"
    assert api.get_chat(c.id).mode == "simple"


def test_bridge_mode_reaches_the_prompt_and_the_server(bridges, qapp):  # noqa: F811
    user, _, _, _, ch = bridges
    from brainfeeder.services import chat

    names = [m["modeId"] for m in ch.modes]
    assert names == modes.ORDER and ch.chatMode == ""
    before = ch.contextTokens

    ch.setMode("socratic")  # a new chat: remembered until the first message
    assert ch.chatMode == "socratic" and ch.contextTokens > before
    ch.send("Why is the sky blue?")
    assert wait_until(qapp, lambda: not ch.generating)
    assert '<mode name="Socrates">' in FakeProvider.seen["system"]
    chat_id = ch.currentChatId
    assert chat.get_chat(user.id, chat_id).mode == "socratic"

    ch.setMode("no-such-mode")  # ignored
    assert ch.chatMode == "socratic"
    ch.setMode("")
    assert chat.get_chat(user.id, chat_id).mode is None
    ch.send("And at sunset?")
    assert wait_until(qapp, lambda: not ch.generating)
    assert "<mode" not in FakeProvider.seen["system"]

    ch.setMode("researcher")
    ch.newChat()
    assert ch.chatMode == ""
    ch.selectChat(chat_id)
    assert ch.chatMode == "researcher"
    assert ch.modeText("researcher") == modes.get_mode("researcher").body
    assert ch.modeText("nope") == ""
