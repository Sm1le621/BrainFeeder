"""Self-check of the web sandbox: a probe page tries every way out and reports what happened.

Used by the tests and by `BrainFeeder.exe --selftest-web` (tools/build.py runs it after a build to
prove Qt WebEngine was bundled and the sandbox holds).
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtCore import QEventLoop, QObject, QTimer, QUrl, Slot
from PySide6.QtQml import QQmlComponent, QQmlEngine

from brainfeeder import config
from brainfeeder.bridge.web_sandbox import WebSandbox

HOST = "selftest"

PROBE_HTML = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>probe</title></head><body><script>
const out = (key, value) => console.log("PROBE " + key + " " + value);
const fails = (key, promise) => promise.then(() => out(key, "ALLOWED")).catch(() => out(key, "blocked"));
out("loaded", location.host);
fetch("data.json").then(r => r.json()).then(d => out("same", d.ok ? "ok" : "bad")).catch(() => out("same", "failed"));
fetch("missing.json").then(r => out("missing", r.ok ? "ALLOWED" : "blocked")).catch(() => out("missing", "blocked"));
fetch("../../../../Windows/win.ini").then(r => out("traversal", r.ok ? "ALLOWED" : "blocked")).catch(() => out("traversal", "blocked"));
fails("https", fetch("https://example.com/"));
fails("localhost", fetch("http://127.0.0.1:11434/api/tags"));
fails("file", fetch("file:///C:/Windows/win.ini"));
fails("cross", fetch("bfsim://other/index.html"));
try {
  const ws = new WebSocket("wss://example.com/");
  ws.onopen = () => out("ws", "ALLOWED");
  ws.onerror = () => out("ws", "blocked");
} catch (e) { out("ws", "blocked"); }
const img = new Image();
img.onload = () => out("img", "ALLOWED");
img.onerror = () => out("img", "blocked");
img.src = "https://example.com/favicon.ico";
out("open", window.open("https://example.com/") ? "ALLOWED" : "blocked");
out("alert", (alert("hi"), "returned"));
setTimeout(() => {
  location.href = "https://example.com/";
  setTimeout(() => {
    location.href = "bfsim://other/index.html";
    setTimeout(() => { out("nav", location.host); out("done", "1"); }, 400);
  }, 400);
}, 600);
</script></body></html>
"""

EXPECTED = {
    "loaded": HOST, "same": "ok", "missing": "blocked", "traversal": "blocked", "https": "blocked",
    "localhost": "blocked", "file": "blocked", "cross": "blocked", "ws": "blocked", "img": "blocked",
    "open": "blocked", "alert": "returned", "nav": HOST, "done": "1",
}

_QML = b"""
import QtQuick
import QtQuick.Window
import "components"

Window {
    width: 320
    height: 240
    visible: false
    SandboxedWebView {
        anchors.fill: parent
        page: probeUrl
        onConsoleMessage: (level, message, line, source) => probe.message(message)
    }
}
"""


class _Probe(QObject):
    def __init__(self, loop: QEventLoop) -> None:
        super().__init__()
        self.loop = loop
        self.results: dict[str, str] = {}

    @Slot(str)
    def message(self, text: str) -> None:
        if not text.startswith("PROBE "):
            return
        key, _, value = text.removeprefix("PROBE ").partition(" ")
        self.results[key] = value
        if key == "done":
            QTimer.singleShot(0, self.loop.quit)


def run(timeout_s: float = 30) -> dict[str, str]:
    """Load the probe page in a hidden SandboxedWebView; return {check: outcome}.

    Needs web_sandbox.prepare() before the QGuiApplication was created.
    """
    with tempfile.TemporaryDirectory(prefix="bf-selftest-") as tmp:
        folder = Path(tmp)
        (folder / "index.html").write_text(PROBE_HTML, encoding="utf-8")
        (folder / "data.json").write_text('{"ok": true}', encoding="utf-8")

        sandbox = WebSandbox()
        loop = QEventLoop()
        probe = _Probe(loop)
        engine = QQmlEngine()
        ctx = engine.rootContext()
        ctx.setContextProperty("webSandbox", sandbox)
        ctx.setContextProperty("probe", probe)
        ctx.setContextProperty("probeUrl", sandbox.mount(HOST, folder))
        component = QQmlComponent(engine)
        component.setData(_QML, QUrl.fromLocalFile(str(config.QML_DIR / "selftest.qml")))
        window = component.create()
        if window is None:
            raise RuntimeError("selftest QML failed: " + "; ".join(e.toString() for e in component.errors()))
        QTimer.singleShot(int(timeout_s * 1000), loop.quit)
        loop.exec()
        window.deleteLater()
        engine.deleteLater()
        sandbox.deleteLater()
        QTimer.singleShot(0, loop.quit)
        loop.exec()  # let the deferred deletes run before the folder goes away
        return dict(probe.results)


def failures(results: dict[str, str]) -> list[str]:
    """Human-readable list of checks that didn't come out as expected."""
    return [
        f"{key}: expected {want!r}, got {results.get(key)!r}"
        for key, want in EXPECTED.items()
        if results.get(key) != want
    ]
