"""Application entry point."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
import sys

import shiboken6
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QIcon, QWindow
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from brainfeeder import config
from brainfeeder.api_client import ApiClient
from brainfeeder.bridge.agent_bridge import AgentBridge
from brainfeeder.bridge.app_bridge import AppBridge
from brainfeeder.bridge.auth_bridge import AuthBridge
from brainfeeder.bridge.chat_bridge import ChatBridge
from brainfeeder.bridge.icon_provider import IconProvider
from brainfeeder.bridge.library_bridges import MaterialsBridge, SkillsBridge
from brainfeeder.bridge.local_bridge import LocalBridge
from brainfeeder.bridge.rich_renderer import RichImageProvider, RichRenderer
from brainfeeder.bridge.settings_bridge import SettingsBridge
from brainfeeder.bridge.voice import VoiceBridge
from brainfeeder.bridge import web_sandbox
from brainfeeder.bridge.web_sandbox import WebSandbox
from brainfeeder.bridge.sim_host import SimHost
from brainfeeder.bridge.sim_library import SimLibrary


def setup_logging() -> None:
    """Console + rotating file log in %APPDATA%/BrainFeeder/logs (never contains API keys)."""
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if sys.stderr is not None:  # the windowed .exe has no console
        console = logging.StreamHandler()
        console.setFormatter(fmt)
        root.addHandler(console)
    log_dir = config.data_dir() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(log_dir / "brainfeeder.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    file_handler.setFormatter(fmt)
    root.addHandler(file_handler)
    # third-party HTTP libraries are too chatty at INFO
    for noisy in ("httpx", "httpx2", "httpcore", "httpcore2", "google_genai", "anthropic", "openai"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def selftest_web() -> int:
    """`BrainFeeder --selftest-web`: check that Qt WebEngine works, the sandbox holds, the
    built-in simulations are bundled and compute what their manifests expect, formulas are drawn,
    and the speech and microphone modules are there."""
    from brainfeeder.bridge import web_selftest
    from brainfeeder.bridge import rich_renderer
    from brainfeeder.bridge.recorder import Recorder
    from brainfeeder.bridge.sim_checks import run_checks
    from brainfeeder.bridge.voice import Speaker
    from brainfeeder.services import simulations

    results = web_selftest.run()
    problems = web_selftest.failures(results)
    sims = simulations.builtin()
    if not sims:
        problems.append(f"no built-in simulations in {config.SIMS_DIR}")
    for pkg in sims:
        try:
            problems += [f"{pkg.id}: {r}" for r in run_checks(pkg.id) if not r.ok]
        except RuntimeError as exc:
            problems.append(f"{pkg.id}: {exc}")
    problems += [f"formulas and diagrams: {p}" for p in rich_renderer.selftest()]
    if not Recorder.available():
        problems.append("voice: Qt Multimedia can't be loaded")
    if not Speaker.names():
        problems.append("voice: no Qt TextToSpeech engine")
    log = logging.getLogger("brainfeeder")
    for line in problems:
        log.error("web selftest: %s", line)
    log.info("web selftest %s (%d sandbox checks, %d simulations)", "FAILED" if problems else "passed",
             len(web_selftest.EXPECTED), len(sims))
    return 1 if problems else 0


def main() -> int:
    setup_logging()
    import keyring

    logging.getLogger("brainfeeder").info(
        "BrainFeeder %s starting (frozen=%s, keyring=%s)",
        config.VERSION, config.FROZEN, type(keyring.get_keyring()).__name__,
    )
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    web_sandbox.prepare()  # WebEngine must be initialised before the application object

    app = QGuiApplication(sys.argv)
    if "--selftest-web" in sys.argv[1:]:
        return selftest_web()
    app.setOrganizationName(config.ORG_NAME)
    app.setApplicationName(config.APP_NAME)
    app.setWindowIcon(QIcon(str(config.QML_DIR / "icons" / "app.svg")))

    engine = QQmlApplicationEngine()
    # Own light style (qml/BrainFeederStyle) on top of Basic: themed tooltips and menus
    # regardless of the Windows dark/light mode.
    engine.addImportPath(str(config.QML_DIR))
    QQuickStyle.setStyle("BrainFeederStyle")
    icon_provider = IconProvider()  # keep a reference: the engine does not own Python providers
    engine.addImageProvider("icon", icon_provider)
    settings = SettingsBridge(app, engine)
    api = ApiClient()  # address from settings / BRAINFEEDER_SERVER_URL (AppBridge)
    app_state = AppBridge(api)
    auth = AuthBridge(app_state)
    agent = AgentBridge(auth)
    skills = SkillsBridge(auth)
    materials = MaterialsBridge(auth)
    sandbox = WebSandbox()
    rich = RichRenderer(sandbox)
    rich_images = RichImageProvider(rich)
    engine.addImageProvider("rich", rich_images)
    sim_host = SimHost(sandbox)
    sim_library = SimLibrary(auth)
    chat = ChatBridge(auth, agent, skills, materials, sim_host, sim_library)
    local_models = LocalBridge(agent)
    voice = VoiceBridge(agent, chat)

    ctx = engine.rootContext()
    for name, obj in {
        "webSandbox": sandbox,
        "rich": rich,
        "simHost": sim_host,
        "simLibrary": sim_library,
        "simDraft": chat.sim_draft,
        "appState": app_state,
        "settings": settings,
        "auth": auth,
        "agent": agent,
        "skills": skills,
        "materials": materials,
        "chat": chat,
        "localModels": local_models,
        "voice": voice,
    }.items():
        ctx.setContextProperty(name, obj)

    if AuthBridge.guest_remembered():
        auth.restore()          # guest mode: local database, no server needed
        app_state.recheck()     # check the server in the background
    elif app_state.checkServer():
        auth.restore()

    engine.load(str(config.QML_DIR / "Main.qml"))
    roots = engine.rootObjects()
    if not roots:
        return 1
    window = roots[0]
    if isinstance(window, QWindow):
        settings.attach_window(window)

    code = app.exec()
    voice.close()
    rich.close()
    shiboken6.delete(engine)  # QML must go before the bridges it references
    return code


if __name__ == "__main__":
    sys.exit(main())
