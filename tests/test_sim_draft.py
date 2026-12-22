"""The simulation builder in the app (guest mode, real sandboxed pages): an answer becomes a checked
draft in the panel, its errors go back to the agent, and it is saved to "My simulations"."""

import json

import pytest

from brainfeeder import providers
from brainfeeder.bridge.sim_host import SimHost
from brainfeeder.bridge.web_sandbox import WebSandbox
from brainfeeder.local_backend import GUEST_USER_ID
from brainfeeder.providers.base import Provider
from brainfeeder.services import keystore, simulations, user_sims
from test_guest import guest_env, make_bridges, wait  # noqa: F401  (fixture)
from test_sim_builder import edit_block, file_block
from test_user_sims import package

PAGE = """<!DOCTYPE html><html><head><script src="/_bf/bf-sim.js"></script></head><body><script>
BF.ready(() => BF.loop(() => {}, () => BF.state({y: BF.param("x") * BF.param("x")})));
</script></body></html>"""


def answer(page=PAGE, **manifest) -> str:
    files = {**package(**manifest), "index.html": page}
    return "Done.\n" + "\n".join(file_block(p, t) for p, t in files.items())


class Scripted(Provider):
    id = "scripted"
    display_name = "Scripted"
    answers: list[str] = []
    seen: list[tuple[str, list]] = []

    def stream(self, system, messages, model, stop, speed="balanced"):
        Scripted.seen.append((system, messages))
        yield Scripted.answers.pop(0) if Scripted.answers else "ok"

    def list_models(self):
        return ["s-1"]


@pytest.fixture
def app(guest_env, qt_app, monkeypatch):  # noqa: F811
    monkeypatch.setitem(providers.PROVIDERS, "scripted", Scripted)
    Scripted.answers, Scripted.seen = [], []
    host = SimHost(WebSandbox())
    _, auth, agent, _, _, chat = make_bridges(host)
    auth.continueAsGuest(False)
    agent.save("scripted", "s-1", "")
    keystore.set_api_key(GUEST_USER_ID, "scripted", "k")
    chat.setMode("builder")

    def say(*answers):
        Scripted.answers = list(answers)
        chat.send("Build it")
        assert wait(qt_app, lambda: not chat.generating)
        assert wait(qt_app, lambda: not chat.sim_draft.checking, timeout=20)

    yield chat, host, say
    chat.sim_draft.clear()
    host.close()


def test_build_check_edit_save(app, qt_app):
    chat, host, say = app
    draft, library = chat.sim_draft, chat.sim_library
    say(answer())
    assert draft.active and draft.valid and draft.problems == []
    assert (draft.checksPassed, draft.checksTotal) == (1, 1)
    assert host.simId == "draft" == chat.chatSimulation and draft.shown
    assert "## Example: earth-moon" in Scripted.seen[0][0] and "<draft>\n<file" not in Scripted.seen[0][0]

    # an edit: the model gets the current files once, in the system prompt; the user's value survives
    host.setParam("x", 3)
    say(edit_block("index.html", ('BF.ready(() => BF.loop(() => {}, () => BF.state({y: BF.param("x") * BF.param("x")})));',
                                  'BF.ready(() => BF.loop(() => {}, () => BF.state({y: BF.param("x") ** 2})));')))
    system, history = Scripted.seen[1]
    assert "BF.param(\"x\") * BF.param(\"x\")" in system
    assert "BF.param" not in history[1]["content"] and "[file index.html" in history[1]["content"]
    assert "** 2" in draft.files["index.html"] and host.params["x"] == 3 and draft.problems == []

    assert chat.saveDraft()
    assert host.simId == chat.chatSimulation == "my-1" and host.params["x"] == 3 and not draft.active
    assert library.model.items[0]["checksPassed"] == 1

    # the saved one is changed in the same chat: version 2 of the same simulation
    say(edit_block("manifest.json", ('"name": "Test"', '"name": "Better"')))
    assert draft.problems == [] and chat.chatSimulation == "draft-1"
    assert draft.isUpdate and chat.saveDraft()
    assert [(v["number"], v["current"]) for v in library.versions("my-1")] == [(2, True), (1, False)]
    assert host.manifest["name"] == "Better"
    assert library.restore("my-1", 1) and host.manifest["name"] == "Test"

    # a different simulation in the same chat does not overwrite it
    say(answer(id="other-sim"))
    assert chat.chatSimulation == "draft" and not draft.isUpdate and chat.saveDraft()
    assert [i["simId"] for i in library.model.items] == ["my-2", "my-1"]

    assert library.remove("my-2") and chat.chatSimulation == "" and not host.active


@pytest.mark.parametrize("page, manifest, expected", [
    (PAGE.replace('BF.param("x") * BF.param("x")', "5"), {}, "check 1 of 1 failed: y = 5, expected 4"),
    (PAGE.replace("BF.ready(", "BF.redy("), {}, "BF.redy is not a function"),
    (PAGE.replace("BF.ready(", "BF.ready(("), {}, "SyntaxError"),
    (PAGE, {"checks": []}, "no checks"),
    (PAGE, {"format": 7}, "format: 1 expected"),
])
def test_problems_are_found(app, page, manifest, expected):
    chat, host, say = app
    say(answer(page, **manifest))
    assert any(expected in p for p in chat.sim_draft.problems), chat.sim_draft.problems


def test_fix_request_and_automatic_fixes(app, qt_app):
    chat, host, say = app
    draft = chat.sim_draft
    broken = answer(PAGE.replace('BF.param("x") * BF.param("x")', "5"))
    say(broken)
    Scripted.answers = [answer()]
    chat.fixDraft("Fix this:", False)
    assert wait(qt_app, lambda: not chat.generating)
    assert Scripted.seen[-1][1][-1]["content"].startswith("Fix this:\n- check 1 of 1 failed: y = 5")
    assert wait(qt_app, lambda: not draft.checking, timeout=20) and draft.problems == []

    draft.autoFixRequested.connect(lambda: chat.fixDraft("Fix:", True))
    draft.autoFix = True
    calls = len(Scripted.seen)
    say(broken, broken, broken, broken, broken)
    assert wait(qt_app, lambda: draft.auto_fixes == 2 and not chat.generating and not draft.checking, timeout=30)
    wait(qt_app, lambda: False, timeout=0.5)
    assert len(Scripted.seen) - calls == 3 and draft.problems      # the question and two attempts, no more


def test_invalid_draft_stays_and_can_be_repaired(app):
    chat, host, say = app
    say(answer(format=7))
    assert not chat.sim_draft.valid and not host.active and chat.chatSimulation == "draft"
    assert not chat.saveDraft()
    say(answer())
    assert chat.sim_draft.valid and host.simId == "draft"


def test_drafts_belong_to_chats(app, qt_app):
    chat, host, say = app
    say(answer(name="First"))
    first = chat.currentChatId
    chat.newChat()
    assert not chat.sim_draft.active and not host.active
    chat.setMode("builder")
    say(answer(name="Second"))
    second = chat.currentChatId
    assert host.manifest["name"] == "Second"
    chat.selectChat(first)
    assert host.manifest["name"] == "First" and chat.sim_draft.active
    # not on this device: rebuilt from the answers
    chat.selectChat(second)
    chat.sim_draft.forget(GUEST_USER_ID, first)
    chat.selectChat(first)
    assert host.manifest["name"] == "First" and chat.sim_draft.valid
    assert wait(qt_app, lambda: not chat.sim_draft.checking, timeout=20) and chat.sim_draft.checksPassed == 1
    # closing the panel keeps the draft
    chat.setSimulation("")
    assert chat.sim_draft.active and not chat.sim_draft.shown
    chat.selectChat(second)
    chat.selectChat(first)
    assert chat.sim_draft.active and not host.active
    chat.deleteChat(first)
    assert not chat.sim_draft.active and not list((chat.sim_draft._root()).glob(f"*-{first}*"))


def test_own_version_of_a_builtin(app):
    chat, host, say = app
    my = chat.sim_library.fork("pendulum")
    assert my == "my-1"
    chat.setSimulation(my)
    assert host.active and host.manifest["based_on"] == "pendulum" and len(host.manifest_obj.checks) == 3
    say("What shall we change?")
    assert "<draft>\n<file path=\"manifest.json\">" in Scripted.seen[-1][0] and "(my version)" in Scripted.seen[-1][0]
    assert chat.builderCostUsd == -1     # the price of the fake model is unknown


def test_damaged_cache_is_downloaded_again(app):
    chat, host, say = app
    chat.sim_library.fork("pendulum")
    pkg = chat.sim_library.package("my-1")
    (pkg.folder / "index.html").write_text("tampered", encoding="utf-8")
    assert "tampered" not in chat.sim_library.files("my-1")["index.html"]
    assert user_sims.read_package(simulations.get_builtin("pendulum").folder)["index.html"].replace("\r\n", "\n") == \
        chat.sim_library.files("my-1")["index.html"]
    assert json.loads(chat.sim_library.files("my-1")["manifest.json"])["id"] == "pendulum"
