"""Run a simulation's manifest `checks` in a hidden sandboxed page: is the physics right?

Each check sets its parameters (others at their defaults), resets the model, waits `after_s`
seconds and compares the outputs with the expected values. CheckRunner works in the background
(the simulation builder); run_checks() waits for it (tests, the build's selftest).
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QTimer, QUrl, Signal
from PySide6.QtQml import QQmlComponent, QQmlEngine

from brainfeeder import config
from brainfeeder.bridge.sim_host import SimHost
from brainfeeder.bridge.web_sandbox import WebSandbox
from brainfeeder.services import simulations
from brainfeeder.services.simulations import Package

LOAD_TIMEOUT_S = 20.0

_QML = b"""
import QtQuick
import QtQuick.Window
import "components"

Window {
    width: 480
    height: 360
    visible: false
    SandboxedWebView {
        id: view
        anchors.fill: parent
        page: simHost.url
        onConsoleMessage: (level, message, line, source) => simHost.pageMessage(message)
        Connections {
            target: simHost
            function onScript(js) { view.runJavaScript(js) }
        }
    }
}
"""


@dataclass(frozen=True)
class CheckResult:
    check: int          # index in manifest.checks
    output: str
    expected: float
    tolerance: float
    actual: object      # the value the page reported (None: nothing)

    @property
    def ok(self) -> bool:
        a = self.actual
        return isinstance(a, (int, float)) and not isinstance(a, bool) and abs(a - self.expected) <= self.tolerance

    def __str__(self) -> str:
        return f"check {self.check}: {self.output} = {self.actual!r}, expected {self.expected} ± {self.tolerance}"


class CheckRunner(QObject):
    """One run over a package. `finished` comes once, unless cancel() was called."""

    finished = Signal()

    def __init__(self, package: Package, load_timeout_s: float = LOAD_TIMEOUT_S, theme: dict | None = None,
                 lang: str = "en", parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pkg = package
        self._load_timeout = load_timeout_s
        self.results: list[CheckResult] = []
        self.errors: list[str] = []      # page errors, a page that doesn't start or hangs
        self.done = False
        self._index = -1                 # -1: waiting for the page
        self._sandbox = WebSandbox()
        self._host = SimHost(self._sandbox)
        self._host.setLook(theme or {}, lang)
        self._engine: QQmlEngine | None = None
        self._component: QQmlComponent | None = None
        self._window: QObject | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._tick)
        self._deadline = 0.0

    def start(self) -> None:
        self._host.open_package("check", self._pkg)
        self._engine = QQmlEngine()
        self._engine.rootContext().setContextProperty("webSandbox", self._sandbox)
        self._engine.rootContext().setContextProperty("simHost", self._host)
        component = self._component = QQmlComponent(self._engine)   # keeps the window alive
        component.setData(_QML, QUrl.fromLocalFile(str(config.QML_DIR / "simchecks.qml")))
        self._window = component.create()
        if self._window is None:
            self.errors = ["check QML failed: " + "; ".join(e.toString() for e in component.errors())]
            QTimer.singleShot(0, self, self._finish)
            return
        self._deadline = time.monotonic() + self._load_timeout
        self._timer.start()

    def cancel(self) -> None:
        if not self.done:
            self.done = True
            self._teardown()

    def _tick(self) -> None:
        now, host = time.monotonic(), self._host
        if self._index < 0:
            if host.status == "ready":
                self._next()
            elif now > self._deadline:
                self.errors = list(host.errors) or [
                    "the page did not start: bf-sim.js must be loaded from /_bf/bf-sim.js and no script may block the page"
                ]
                self._finish()
        elif host.status == "hung":
            self.errors = [*host.errors, "the page stopped responding (an endless loop?)"]
            self._finish()
        elif now >= self._deadline:
            if self._index < len(self._pkg.manifest.checks):
                self.results += [
                    CheckResult(self._index, oid, value, tol, host._outputs.get(oid))
                    for oid, (value, tol) in self._pkg.manifest.checks[self._index].expect.items()
                ]
            self._next()

    def _next(self) -> None:
        """Start the next check, or finish."""
        checks, host = self._pkg.manifest.checks, self._host
        self._index += 1
        if self._index >= max(len(checks), 1):
            self.errors = list(dict.fromkeys(host.errors))
            self._finish()
            return
        if checks:
            check = checks[self._index]
            host._set({**self._pkg.manifest.defaults(), **check.params}, "check")
            host._do_action("reset")
            host._outputs = {}
            self._deadline = time.monotonic() + check.after_s + 0.4   # + time for the last state message
        else:
            self._deadline = time.monotonic() + 1.0                   # just let it run for a while

    def _finish(self) -> None:
        if self.done:
            return
        self.done = True
        self._teardown()
        self.finished.emit()

    def _teardown(self) -> None:
        # destroy the page now: a page left running would keep calling the deleted simHost;
        # the profile (sandbox) must outlive the page
        self._timer.stop()
        for obj in (self._window, self._component, self._engine):
            if obj is not None:
                obj.deleteLater()
        self._window = self._component = self._engine = None
        self._host.close()
        self._sandbox.deleteLater()


def _wait(seconds: float, until=lambda: False) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        if until():
            return True
        time.sleep(0.01)
    return until()


def run_checks(sim: str | Package, load_timeout_s: float = LOAD_TIMEOUT_S) -> list[CheckResult]:
    """Results of every check of a built-in simulation or a package. RuntimeError if the page fails."""
    pkg = simulations.get_builtin(sim) if isinstance(sim, str) else sim
    if pkg is None:
        raise RuntimeError(f"unknown simulation {sim!r}")
    runner = CheckRunner(pkg, load_timeout_s)
    runner.start()
    _wait(load_timeout_s + sum(c.after_s + 1 for c in pkg.manifest.checks) + 5, lambda: runner.done)
    runner.cancel()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    _wait(0.05)
    if runner.errors:
        raise RuntimeError(f"{pkg.id}: page errors: {runner.errors}")
    return runner.results
