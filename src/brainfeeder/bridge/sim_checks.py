"""Run a simulation's manifest `checks` in a hidden sandboxed page: is the physics right?

Each check sets its parameters (others at their defaults), resets the model, waits `after_s`
seconds and compares the outputs with the expected values. Used by the tests and, later, by the
AI simulation builder to reject models that look fine but compute nonsense.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from PySide6.QtCore import QCoreApplication, QEvent, QUrl
from PySide6.QtQml import QQmlComponent, QQmlEngine

from brainfeeder import config
from brainfeeder.bridge.sim_host import SimHost
from brainfeeder.bridge.web_sandbox import WebSandbox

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


def _wait(seconds: float, until=lambda: False) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        if until():
            return True
        time.sleep(0.01)
    return until()


def run_checks(sim_id: str, load_timeout_s: float = 20) -> list[CheckResult]:
    """Results of every check of a built-in simulation. Raises RuntimeError if the page doesn't load."""
    sandbox = WebSandbox()
    host = SimHost(sandbox)
    if not host.open(sim_id):
        raise RuntimeError(f"unknown simulation {sim_id!r}")
    manifest = host.manifest_obj
    engine = QQmlEngine()
    engine.rootContext().setContextProperty("webSandbox", sandbox)
    engine.rootContext().setContextProperty("simHost", host)
    component = QQmlComponent(engine)
    component.setData(_QML, QUrl.fromLocalFile(str(config.QML_DIR / "simchecks.qml")))
    window = component.create()
    if window is None:
        raise RuntimeError("check QML failed: " + "; ".join(e.toString() for e in component.errors()))
    try:
        if not _wait(load_timeout_s, lambda: host.status == "ready"):
            raise RuntimeError(f"{sim_id}: the page did not start ({host.status}); errors: {host.errors}")
        results = []
        for index, check in enumerate(manifest.checks):
            host._set({**manifest.defaults(), **check.params}, "check")
            host._do_action("reset")
            host._outputs = {}
            _wait(check.after_s + 0.4)   # + time for the last state message
            results += [
                CheckResult(index, oid, value, tol, host._outputs.get(oid))
                for oid, (value, tol) in check.expect.items()
            ]
        if host.errors:
            raise RuntimeError(f"{sim_id}: page errors: {host.errors}")
        return results
    finally:
        # destroy the page now: a page left running would keep calling the deleted simHost
        window.deleteLater()
        engine.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        host.close()
        sandbox.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        _wait(0.05)
