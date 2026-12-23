"""Pictures of formulas and diagrams for QML (context property `rich`).

The page in render/ (MathJax, Mermaid) runs in a hidden sandboxed view, created when the first
formula appears. It answers with PNGs, served as image://rich/<key>. Text with formulas is asked
for again when `revision` changes: until its picture is ready a formula is shown as its source.
"""

from __future__ import annotations

import base64
import hashlib
import json
from collections import OrderedDict

from PySide6.QtCore import Property, QObject, QSize, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QFont, QFontMetricsF, QImage, QPainter
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickImageProvider

from brainfeeder import config
from brainfeeder.bridge import log
from brainfeeder.bridge.web_sandbox import WebSandbox
from brainfeeder.services import rich_text

HOST = "render"
MAX_CACHED = 400
JOB_TIMEOUT_MS = 20_000
MATH_SCALE = 1.16        # TeX letters are smaller than interface letters of the same size

_QML = b"""
import QtQuick
import QtQuick.Window
import "components"

Window {
    width: 900
    height: 600
    visible: false
    SandboxedWebView {
        id: view
        anchors.fill: parent
        page: renderer.url
        onConsoleMessage: (level, message, line, source) => renderer.pageMessage(message)
        onRenderProcessTerminated: renderer.pageLost()
        Connections {
            target: renderer
            function onScript(js) { view.runJavaScript(js) }
        }
    }
}
"""


def selftest() -> list[str]:
    """Problems with drawing a formula and a diagram (the build's selftest)."""
    from brainfeeder.bridge.sim_checks import _wait

    sandbox = WebSandbox()
    rich = RichRenderer(sandbox)
    jobs = (("display", "\\frac{a}{b} \\text{ да } \\ce{H2O}"), ("mermaid", "graph TD\n A --> B"))
    try:
        for job in jobs:
            rich.picture(*job)
        _wait(40, lambda: not rich._jobs)
        results = [rich.picture(*job) for job in jobs]
        return [f"{kind}: {r}" for (kind, _), r in zip(jobs, results) if r["state"] != "ready"]
    finally:
        rich.close()
        _wait(0.1)
        sandbox.deleteLater()


class RichImageProvider(QQuickImageProvider):
    def __init__(self, renderer: RichRenderer) -> None:
        super().__init__(QQuickImageProvider.ImageType.Image)
        self._renderer = renderer

    def requestImage(self, id_: str, size: QSize, requested: QSize) -> QImage:  # noqa: N802 - Qt API
        key, _, half = id_.partition("/")
        entry = self._renderer.cache.get(key)
        image = QImage.fromData(entry["png"]) if entry and entry["state"] == "ready" else QImage()
        if half and not image.isNull():
            image = self._renderer.pad(image, entry, int(half))
        if size is not None:
            size.setWidth(image.width())
            size.setHeight(image.height())
        return image


class RichRenderer(QObject):
    changed = Signal()
    script = Signal(str)

    def __init__(self, sandbox: WebSandbox, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._sandbox = sandbox
        self._url = sandbox.mount(HOST, config.RENDER_DIR)
        self.cache: OrderedDict[str, dict] = OrderedDict()   # key: state, png, w, h, depth, error
        self._jobs: dict[str, dict] = {}                     # asked for, not answered yet
        self._style: dict = {"text": "#1E1E26", "font": "sans-serif", "px": 15.0, "scale": 2.0, "vars": {}}
        self._style_key = ""
        self._metrics = 15.0, 4.0        # ascent and descent of the interface font
        self._revision = 0
        self._engine = self._component = self._window = None
        self._page_ready = False
        self._notify = QTimer(self)      # many pictures at once: one update
        self._notify.setSingleShot(True)
        self._notify.setInterval(30)
        self._notify.timeout.connect(self._bump)
        self._watchdog = QTimer(self)
        self._watchdog.setSingleShot(True)
        self._watchdog.setInterval(JOB_TIMEOUT_MS)
        self._watchdog.timeout.connect(self._give_up)

    revision = Property(int, lambda self: self._revision, notify=changed)
    url = Property(QUrl, lambda self: self._url, constant=True)

    def _bump(self) -> None:
        self._revision += 1
        self.changed.emit()

    # --- for QML --------------------------------------------------------------------------------
    @Slot("QVariantMap")
    def setLook(self, look: dict) -> None:  # noqa: N802 (QML API)
        """{text, font, px, scale, vars: Mermaid theme variables}; pictures are made for one look."""
        key = json.dumps(look, sort_keys=True)
        if key != self._style_key:
            self._style, self._style_key = {**self._style, **look}, key
            font = QFont(self._style["font"])
            font.setPixelSize(round(self._style["px"]))
            metrics = QFontMetricsF(font)
            self._metrics = metrics.ascent(), metrics.descent()
            self._bump()

    @Slot(str, result=str)
    def text(self, markdown: str) -> str:
        """Markdown for a TextEdit: formulas are pictures, or their source while they are made."""
        lines: dict[int, list[dict]] = {}

        def look_up(tex: str, display: bool, line: int) -> None:
            _, entry = self._entry("inline-display" if display else "inline", tex)
            if entry is not None and entry["state"] == "ready":
                lines.setdefault(line, []).append(entry)

        def picture(tex: str, display: bool, line: int) -> str | None:
            key, entry = self._entry("inline-display" if display else "inline", tex)
            if entry is None or entry["state"] != "ready":
                return None
            half = halves[line]
            return (f'<img src="image://rich/{key}/{half}" width="{round(entry["w"])}" height="{2 * half}" '
                    'style="vertical-align: middle" />')

        rich_text.replace_formulas(markdown, look_up)
        if not lines:
            return markdown
        halves = {line: self._half(entries) for line, entries in lines.items()}
        return rich_text.replace_formulas(markdown, picture)

    # Qt Quick puts the middle of a "vertical-align: middle" picture on the middle of its line, not on
    # the baseline, and the line grows to half the picture on both sides of the baseline. So all
    # formulas of a line get one height 2 * half, with the baseline where the text has it.
    def _shift(self, half: float) -> float:
        """How far the middle of a line with such pictures is above its baseline."""
        ascent, descent = self._metrics
        return (max(ascent, half) - max(descent, half)) / 2

    def _half(self, entries: list[dict]) -> int:
        above = max(e["h"] - e["depth"] for e in entries)
        below = max(e["depth"] for e in entries)
        half = 1
        while half + self._shift(half) < above or half - self._shift(half) < below:
            half += 1
        return half

    def pad(self, image: QImage, entry: dict, half: int) -> QImage:
        """The picture inside the height its line needs."""
        k = image.width() / entry["w"]
        padded = QImage(image.width(), round(2 * half * k), QImage.Format.Format_ARGB32_Premultiplied)
        padded.fill(Qt.GlobalColor.transparent)
        painter = QPainter(padded)
        painter.drawImage(0, round((half + self._shift(half) - (entry["h"] - entry["depth"])) * k), image)
        painter.end()
        return padded

    @Slot(str, str, result="QVariantMap")
    def picture(self, kind: str, source: str) -> dict:
        """{state: "ready" | "pending" | "error", source, width, height, error} for "display" / "mermaid"."""
        key, entry = self._entry(kind, source)
        if entry is None:
            return {"state": "pending"}
        if entry["state"] == "error":
            return {"state": "error", "error": entry["error"]}
        return {"state": "ready", "source": f"image://rich/{key}", "width": entry["w"], "height": entry["h"]}

    # --- jobs -----------------------------------------------------------------------------------
    def _entry(self, kind: str, source: str) -> tuple[str, dict | None]:
        key = hashlib.sha1(f"{kind}\0{self._style_key}\0{source}".encode()).hexdigest()
        entry = self.cache.get(key)
        if entry is not None:
            self.cache.move_to_end(key)
        elif len(source) > rich_text.MAX_SOURCE:
            entry = {"state": "error", "error": "too long"}
        elif key not in self._jobs:
            px = float(self._style["px"])
            self._jobs[key] = {
                "id": key, "kind": kind, "src": source, "px": px if kind == "mermaid" else px * MATH_SCALE,
                "scale": float(self._style["scale"]), "color": self._style["text"],
                "theme": {"font": self._style["font"], "vars": self._style["vars"]},
            }
            self._start_page()
            if self._page_ready:
                self._send(self._jobs[key])
        return key, entry

    def _send(self, job: dict) -> None:
        self.script.emit(f"render({json.dumps(job)})")
        if not self._watchdog.isActive():
            self._watchdog.start()

    def _start_page(self) -> None:
        if self._window is not None:
            return
        self._engine = QQmlEngine()
        self._engine.rootContext().setContextProperty("webSandbox", self._sandbox)
        self._engine.rootContext().setContextProperty("renderer", self)
        self._component = QQmlComponent(self._engine)
        self._component.setData(_QML, QUrl.fromLocalFile(str(config.QML_DIR / "richrenderer.qml")))
        self._window = self._component.create()
        if self._window is None:
            log.error("rich renderer: %s", "; ".join(e.toString() for e in self._component.errors()))
            self._fail_jobs("the renderer could not start")
            return
        self._watchdog.start()

    @Slot(str)
    def pageMessage(self, message: str) -> None:  # noqa: N802 (QML API)
        if not message.startswith("BF:"):
            log.debug("rich renderer page: %s", message)
            return
        try:
            data = json.loads(message[3:])
            if data["t"] == "ready":
                self._page_ready = True
                for job in list(self._jobs.values()):
                    self._send(job)
                return
            job = self._jobs.pop(data["id"], None)
            if job is None:
                return
            if data["t"] == "image":
                entry = {"state": "ready", "png": base64.b64decode(data["png"]),
                         "w": float(data["w"]), "h": float(data["h"]), "depth": float(data["depth"])}
            else:
                entry = {"state": "error", "error": str(data["error"])}
        except (ValueError, KeyError, TypeError) as exc:
            log.warning("rich renderer: bad message: %s", exc)
            return
        self._store(job["id"], entry)
        self._watchdog.stop()
        if self._jobs:
            self._watchdog.start()

    def _store(self, key: str, entry: dict) -> None:
        self.cache[key] = entry
        while len(self.cache) > MAX_CACHED:
            self.cache.popitem(last=False)
        self._notify.start()

    def _fail_jobs(self, error: str) -> None:
        jobs, self._jobs = self._jobs, {}
        for key in jobs:
            self._store(key, {"state": "error", "error": error})

    def _give_up(self) -> None:
        """A picture takes too long (an endless layout?): start with a new page next time."""
        log.warning("rich renderer: no answer, %d jobs dropped", len(self._jobs))
        self._fail_jobs("timeout")
        self.close()

    @Slot()
    def pageLost(self) -> None:  # noqa: N802 (QML API)
        log.warning("rich renderer: the page process ended")
        self._fail_jobs("the renderer stopped")
        QTimer.singleShot(0, self, self.close)

    def close(self) -> None:
        """Destroy the page (before the sandbox goes away)."""
        self._watchdog.stop()
        self._page_ready = False
        for obj in (self._window, self._component, self._engine):
            if obj is not None:
                obj.deleteLater()
        self._window = self._component = self._engine = None
