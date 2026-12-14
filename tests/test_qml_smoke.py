"""The whole QML interface loads and renders a chat without QML warnings (guest mode, no server)."""

import shiboken6
from PySide6.QtCore import QtMsgType, qInstallMessageHandler
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from brainfeeder import config
from brainfeeder.bridge.icon_provider import IconProvider
from brainfeeder.bridge.local_bridge import LocalBridge
from brainfeeder.bridge.settings_bridge import SettingsBridge
from brainfeeder.bridge.web_sandbox import WebSandbox
from brainfeeder.local_backend import GUEST_USER_ID
from brainfeeder.services import keystore
from test_guest import guest_env, make_bridges, wait  # noqa: F401  (fixture)


def test_main_window_loads_without_qml_warnings(guest_env, qt_app):  # noqa: F811
    state, auth, agent, skills, materials, chat = make_bridges()
    auth.continueAsGuest(False)
    agent.save("echo", "echo-1", "")
    keystore.set_api_key(GUEST_USER_ID, "echo", "k")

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
        settings = SettingsBridge(qt_app, engine)
        ctx = engine.rootContext()
        for name, obj in {
            "webSandbox": WebSandbox(), "appState": state, "settings": settings, "auth": auth,
            "agent": agent, "skills": skills, "materials": materials, "chat": chat,
            "localModels": LocalBridge(agent),
        }.items():
            ctx.setContextProperty(name, obj)

        engine.load(str(config.QML_DIR / "Main.qml"))
        assert engine.rootObjects()
        chat.setMode("socratic")
        chat.send("Hello")
        assert wait(qt_app, lambda: not chat.generating)
        # an answer with `bf:` blocks: while streaming (pending block), then finished (block + invalid)
        row = chat.messages.count - 1
        chat.messages.update_row(row, streaming=True, content='Quiz:\n```bf:quiz\n{"title": "N')
        wait(qt_app, lambda: False, timeout=0.3)
        chat.messages.update_row(row, streaming=False, content=(
            'Quiz:\n```bf:quiz\n{"title": "Newton"}\n```\n```bf:quiz\nnot json\n```\n```bf:teleport\n{}\n```'
        ))
        # Menu items (the mode picker too) are created with the menu, so their bindings run here
        wait(qt_app, lambda: False, timeout=0.5)  # let the delegates render
        assert problems == []
    finally:
        qInstallMessageHandler(previous)
        shiboken6.delete(engine)
