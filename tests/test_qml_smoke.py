"""The whole QML interface loads and renders a chat (with a simulation next to it) without QML warnings
(guest mode, no server)."""

import shiboken6
from PySide6.QtCore import Q_ARG, QMetaObject, QSettings, QtMsgType, qInstallMessageHandler
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickItem
from PySide6.QtQuickControls2 import QQuickStyle

from brainfeeder import config
from brainfeeder.bridge import settings_bridge
from brainfeeder.bridge.icon_provider import IconProvider
from brainfeeder.bridge.local_bridge import LocalBridge
from brainfeeder.bridge.rich_renderer import RichImageProvider, RichRenderer
from brainfeeder.bridge.settings_bridge import SettingsBridge
from brainfeeder.bridge.sim_host import SimHost
from brainfeeder.bridge.voice import VoiceBridge
from brainfeeder.bridge.web_sandbox import WebSandbox
from brainfeeder.local_backend import GUEST_USER_ID
from brainfeeder.services import keystore
from test_sim_builder import edit_block
from test_guest import guest_env, make_bridges, wait  # noqa: F401  (fixture)
from test_voice import FakeRecorder, FakeSpeaker


def items(item):
    """Every visual item under `item` (delegates of views and loaders included). Walk only plain
    QML subtrees: walking into a WebEngine view crashes on Linux."""
    for child in item.childItems():
        yield child
        yield from items(child)


def test_main_window_loads_without_qml_warnings(guest_env, qt_app, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(settings_bridge, "QSettings",       # not the user's real theme and language
                        lambda *_: QSettings(str(tmp_path / "ui.ini"), QSettings.Format.IniFormat))
    sandbox = WebSandbox()
    rich = RichRenderer(sandbox)
    rich_images = RichImageProvider(rich)
    sim_host = SimHost(sandbox)
    state, auth, agent, skills, materials, chat = make_bridges(sim_host)
    auth.continueAsGuest(False)
    agent.save("echo", "echo-1", "")
    keystore.set_api_key(GUEST_USER_ID, "echo", "k")

    monkeypatch.setattr(VoiceBridge, "_settings", staticmethod(settings_bridge.QSettings))
    voice = VoiceBridge(agent, chat, speaker=FakeSpeaker(), recorder=FakeRecorder())

    local_models = LocalBridge(agent)          # keep a reference: QML does not own it
    problems: list[str] = []
    # Qt 6.9+ notes that creating QQuickWebEngineProfile directly (web_sandbox) will be deprecated
    # in favour of WebEngineProfilePrototype; it still works and keeps the profile off the record.
    known = ("Please use WebEngineProfilePrototype",)

    def handler(kind, _ctx, message):
        if any(k in message for k in known):
            return
        if kind != QtMsgType.QtDebugMsg and ("qml" in message.lower() or "file:" in message):
            problems.append(message)

    previous = qInstallMessageHandler(handler)
    engine = QQmlApplicationEngine()
    try:
        engine.warnings.connect(lambda ws: problems.extend(w.toString() for w in ws))
        engine.addImportPath(str(config.QML_DIR))
        QQuickStyle.setStyle("BrainFeederStyle")
        icons = IconProvider()
        engine.addImageProvider("icon", icons)
        engine.addImageProvider("rich", rich_images)
        settings = SettingsBridge(qt_app, engine)
        ctx = engine.rootContext()
        for name, obj in {
            "webSandbox": sandbox, "rich": rich, "simHost": sim_host, "simLibrary": chat.sim_library, "simDraft": chat.sim_draft, "appState": state, "settings": settings, "auth": auth,
            "agent": agent, "skills": skills, "materials": materials, "chat": chat,
            "localModels": local_models, "voice": voice,
        }.items():
            ctx.setContextProperty(name, obj)

        engine.load(str(config.QML_DIR / "Main.qml"))
        assert engine.rootObjects()
        chat.setMode("socratic")
        chat.send("Hello")
        assert wait(qt_app, lambda: not chat.generating)
        # edit the question and answer it again: both messages get a version switch
        root = engine.rootObjects()[0]
        view = root.findChild(QQuickItem, "messagesView")
        QMetaObject.invokeMethod(view, "startEdit", Q_ARG("QVariant", 0), Q_ARG("QVariant", "Hello"))
        wait(qt_app, lambda: False, timeout=0.3)
        parts = {o.objectName(): o for o in items(view)}
        parts["editArea"].setProperty("text", "Hello again")
        parts["saveEdit"].click()
        assert wait(qt_app, lambda: not chat.generating and view.property("editRow") == -1)
        chat.regenerate(1)
        assert wait(qt_app, lambda: not chat.generating)
        assert [len(m["siblings"]) for m in chat.messages.items] == [2, 2]
        wait(qt_app, lambda: False, timeout=0.3)
        assert sum(o.objectName() == "versions" and o.isVisible() for o in items(view)) == 2
        # reading aloud, and dictation into the middle of the typed text
        answer = next(o for o in view.property("contentItem").childItems() if o.property("index") == 1)
        speak = next(o for o in items(answer) if o.objectName() == "speak")
        speak.clicked.emit()
        assert voice.speakingId == chat.messages.items[1]["messageId"] and speak.property("speaking")
        speak.clicked.emit()
        assert voice.speakingId == 0
        keystore.set_api_key(GUEST_USER_ID, "openai", "k")
        composer = root.findChild(QQuickItem, "composerInput")
        composer.setProperty("text", "Why the Moon?")
        composer.setProperty("cursorPosition", 3)
        voice.startRecording()
        assert voice.state == "recording" and root.findChild(QQuickItem, "dictation").isVisible()
        voice.cancelRecording()
        voice.recognized.emit("does")
        assert composer.property("text") == "Why does the Moon?"
        composer.setProperty("text", "")
        # an answer with `bf:` blocks: while streaming (pending block), then finished (block + invalid)
        row = chat.messages.count - 1
        chat.messages.update_row(row, streaming=True, content='Quiz:\n```bf:quiz\n{"title": "N')
        wait(qt_app, lambda: False, timeout=0.3)
        chat.messages.update_row(row, streaming=False, content=(
            'Quiz:\n```bf:quiz\n{"title": "Newton"}\n```\n```bf:quiz\nnot json\n```\n```bf:teleport\n{}\n```'
        ))
        # formulas and a diagram; only the parts that changed are built again while an answer is streamed
        chat.messages.update_row(row, content="Energy $E = mc^2$:\n\n$$\\frac{a}{b}$$\n\n```mermaid\ngraph TD\n A-->B\n```\n\n$$\\frac{$$")
        wait(qt_app, lambda: False, timeout=0.3)
        assert wait(qt_app, lambda: not rich._jobs, timeout=30)
        wait(qt_app, lambda: False, timeout=0.3)
        pictures = [o for o in items(view) if o.objectName() == "richPicture"]
        assert [o.property("ready") for o in pictures] == [True, True, False]
        assert any("image://rich/" in o.property("text") for o in items(view) if o.objectName() == "answerText")
        light = rich._style["text"]
        settings.setTheme("light" if light.lower() == "#ececf1" else "dark")   # new pictures in the new colours
        wait(qt_app, lambda: False, timeout=0.3)
        assert rich._style["text"] != light and wait(qt_app, lambda: not rich._jobs, timeout=30)
        # a simulation next to the chat, and an answer that changes it and gives a task (Echo repeats it)
        root.setProperty("currentPage", 5)  # the Simulations page
        wait(qt_app, lambda: False, timeout=0.3)
        root.setProperty("currentPage", 0)
        chat.setSimulation("pendulum")
        assert sim_host.active and chat.chatSimulation == "pendulum"
        assert wait(qt_app, lambda: sim_host.status == "ready", timeout=20)
        chat.send('Look:\n```bf:sim\n{"set": {"length_m": 2}, "note": "slower"}\n```\n'
                  '```bf:sim-task\n{"goal": "Make the period longer than 3 s", '
                  '"check": {"output": "period_small_s", "op": ">", "value": 3}, "hint": "L"}\n```')
        assert wait(qt_app, lambda: not chat.generating)
        refs = chat.messages.items[-1]["blockRefs"]
        assert len(refs) == 2 and all(r > 0 for r in refs) and sim_host.params["length_m"] == 2
        assert sim_host.undo(refs[0]) and sim_host.params["length_m"] == 1
        wait(qt_app, lambda: False, timeout=0.3)
        # the answer's widgets are bound to what happened: the change (now undone) and the running task
        widgets = {o.objectName(): o for o in items(view) if o.objectName() in ("simChange", "simTask")}
        assert widgets["simChange"].property("undone") is True
        assert widgets["simTask"].property("status") == "active"
        # the builder: an own copy, then an answer with an edit that breaks its check (Echo repeats it)
        own = chat.sim_library.fork("pendulum")
        root.setProperty("currentPage", 5)
        wait(qt_app, lambda: False, timeout=0.3)
        root.setProperty("currentPage", 0)
        chat.setSimulation(own)
        chat.setMode("builder")
        chat.send("Change it\n" + edit_block("index.html", ("period_small_s: 2 * Math.PI", "period_small_s: 3 * Math.PI")))
        assert wait(qt_app, lambda: not chat.generating)
        draft = chat.sim_draft
        assert draft.active and draft.checking and draft.isUpdate
        wait(qt_app, lambda: False, timeout=0.3)
        assert wait(qt_app, lambda: not draft.checking, timeout=30)
        assert draft.checksPassed == 1 and len(draft.problems) == 2
        wait(qt_app, lambda: False, timeout=0.3)
        bar = root.findChild(QQuickItem, "builderBar")
        assert bar.property("visible") and bar.property("problemCount") == 2 and bar.property("height") > 60
        assert root.findChild(QQuickItem, "builderSave").property("enabled")
        assert chat.saveDraft() and not draft.active
        # Menu items (the mode picker too) are created with the menu, so their bindings run here
        wait(qt_app, lambda: False, timeout=0.5)  # let the delegates render
        assert problems == []
    finally:
        qInstallMessageHandler(previous)
        rich.close()
        shiboken6.delete(engine)
