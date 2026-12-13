"""Application entry point."""

from __future__ import annotations

import logging
import sys

import shiboken6
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QIcon, QWindow
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from brainfeeder import config
from brainfeeder.bridge.agent_bridge import AgentBridge
from brainfeeder.bridge.app_bridge import AppBridge
from brainfeeder.bridge.auth_bridge import AuthBridge
from brainfeeder.bridge.chat_bridge import ChatBridge
from brainfeeder.bridge.library_bridges import MaterialsBridge, SkillsBridge
from brainfeeder.bridge.settings_bridge import SettingsBridge


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = QGuiApplication(sys.argv)
    app.setOrganizationName(config.ORG_NAME)
    app.setApplicationName(config.APP_NAME)
    app.setWindowIcon(QIcon(str(config.QML_DIR / "icons" / "app.svg")))

    engine = QQmlApplicationEngine()
    # Own light style (qml/BrainFeederStyle) on top of Basic: themed tooltips and menus
    # regardless of the Windows dark/light mode.
    engine.addImportPath(str(config.QML_DIR))
    QQuickStyle.setStyle("BrainFeederStyle")
    settings = SettingsBridge(app, engine)
    app_state = AppBridge()
    auth = AuthBridge()
    agent = AgentBridge(auth)
    skills = SkillsBridge(auth)
    materials = MaterialsBridge(auth)
    chat = ChatBridge(auth, agent, skills, materials)

    ctx = engine.rootContext()
    for name, obj in {
        "appState": app_state,
        "settings": settings,
        "auth": auth,
        "agent": agent,
        "skills": skills,
        "materials": materials,
        "chat": chat,
    }.items():
        ctx.setContextProperty(name, obj)

    if app_state.checkDb():
        auth.restore()

    engine.load(str(config.QML_DIR / "Main.qml"))
    roots = engine.rootObjects()
    if not roots:
        return 1
    window = roots[0]
    if isinstance(window, QWindow):
        settings.attach_window(window)

    code = app.exec()
    shiboken6.delete(engine)  # QML must go before the bridges it references
    return code


if __name__ == "__main__":
    sys.exit(main())
