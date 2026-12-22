"""The open simulation: its page in the sandbox, parameters, live outputs and the tutor's view of it.

The page (with /_bf/bf-sim.js) reports through console messages "BF:{json}" that SimPanel.qml
forwards to pageMessage(); the app answers with JavaScript the panel runs (`script` signal).
No object of the app is exposed to the page.

The tutor sees the model through prompt_context() and changes it with `bf:sim` blocks
(apply_agent / undo); `bf:sim-task` blocks become tasks checked against the live outputs.
"""

from __future__ import annotations

import json
import math
import operator
import time
from dataclasses import dataclass, field

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot

from brainfeeder.bridge import log
from brainfeeder.bridge.web_sandbox import WebSandbox
from brainfeeder.services import simulations
from brainfeeder.services.simulations import Manifest, Package, loc

PREFIX = "BF:"
MAX_MESSAGE = 64 * 1024
HANG_AFTER_S = 6.0          # no heartbeat for this long: the page is stuck
MAX_RECENT = 12             # user actions / events remembered for the next prompt
MAX_ERRORS = 20
OPS = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}
ACTIONS = ("play", "pause", "reset")

TUTOR_GUIDE = """How to work with the simulation:
- Refer to what the user sees in it. The values above are live readings taken when the user sent the message.
- To change the model, put a block like this in your answer; the app applies it and the user can undo it:
```bf:sim
{"set": {"<parameter id>": <value>}, "action": "play", "note": "<what to watch, one short sentence>"}
```
  "set" and "action" (play / pause / reset) are optional. Use only the parameter ids and ranges listed above.
- To give the user a task the app checks by itself on the live outputs, use:
```bf:sim-task
{"goal": "<what to achieve>", "check": {"output": "<output id>", "op": "<", "value": 0.02}, "hint": "<a hint>"}
```
  "op" is one of <, <=, >, >=; for "about equal" add "tolerance" and use "op": "=".
- Change one or two things at a time and explain what to look at. Do not claim readings you were not given."""


@dataclass
class Change:
    id: int
    by: str                                   # "agent" | "user" | "page"
    values: dict[str, tuple[object, object]]  # parameter -> (old, new)
    action: str = ""
    note: str = ""
    undone: bool = False


@dataclass
class Task:
    id: int
    goal: str
    output: str
    op: str
    value: float
    tolerance: float = 0.0
    hint: str = ""
    done: bool = False
    reported: bool = False   # the tutor was told it is done
    done_at: float = field(default=0.0, compare=False)

    def met(self, outputs: dict) -> bool:
        v = outputs.get(self.output)
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v):
            return False
        if self.op == "=":
            return abs(v - self.value) <= self.tolerance
        return OPS[self.op](v, self.value)


def fmt(value) -> str:
    if isinstance(value, bool):
        return "on" if value else "off"
    if isinstance(value, float):
        return f"{value:.4g}"
    return json.dumps(value, ensure_ascii=False) if isinstance(value, str) else str(value)


class SimHost(QObject):
    changed = Signal()           # a simulation opened / closed, status changed
    valuesChanged = Signal()     # parameters, outputs or play state
    historyChanged = Signal()    # agent changes and tasks (for the chat widgets)
    script = Signal(str)         # JavaScript for the page (SimPanel runs it)
    reloadRequested = Signal()

    def __init__(self, sandbox: WebSandbox, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._sandbox = sandbox
        self._pkg: Package | None = None
        self._id = ""                # a built-in's id, "my-<n>" or "draft[-<n>]"
        self._url = QUrl()
        self._params: dict = {}
        self._outputs: dict = {}
        self._playing = True
        self._status = ""            # "", "loading", "ready", "hung"
        self._errors: list[str] = []
        self._theme: dict = {}
        self._lang = "en"
        self._last_alive = 0.0
        self._next_id = 1
        self._changes: dict[int, Change] = {}
        self._tasks: dict[int, Task] = {}
        self._recent: list[str] = []
        self._watchdog = QTimer(self)
        self._watchdog.setInterval(1000)
        self._watchdog.timeout.connect(self._check_alive)

    # --- properties ------------------------------------------------------------------------
    active = Property(bool, lambda self: self._pkg is not None, notify=changed)
    simId = Property(str, lambda self: self._id, notify=changed)
    url = Property(QUrl, lambda self: self._url, notify=changed)
    manifest = Property("QVariantMap", lambda self: self._pkg.manifest.raw if self._pkg else {}, notify=changed)
    status = Property(str, lambda self: self._status, notify=changed)
    errors = Property("QVariantList", lambda self: list(self._errors), notify=changed)
    params = Property("QVariantMap", lambda self: dict(self._params), notify=valuesChanged)
    outputs = Property("QVariantMap", lambda self: dict(self._outputs), notify=valuesChanged)
    playing = Property(bool, lambda self: self._playing, notify=valuesChanged)

    def _catalog(self) -> list[dict]:
        return [
            {"simId": p.id, "name": p.manifest.name, "description": p.manifest.description,
             "subject": p.manifest.subject, "topics": list(p.manifest.topics)}
            for p in simulations.builtin()
        ]

    # built-in simulations for the Simulations page (names and descriptions are {lang: text})
    catalog = Property("QVariantList", _catalog, constant=True)

    @property
    def package(self) -> Package | None:
        return self._pkg

    @property
    def manifest_obj(self) -> Manifest | None:
        return self._pkg.manifest if self._pkg else None

    # --- opening ------------------------------------------------------------------------------
    @Slot(str, result=bool)
    def open(self, sim_id: str) -> bool:
        """Open a built-in simulation (the same id again keeps its state)."""
        if self._pkg and self._id == sim_id:
            return True
        pkg = simulations.get_builtin(sim_id)
        if pkg is None:
            log.warning("simulation %r not found", sim_id)
            self.close()
            return False
        self.open_package(sim_id, pkg)
        return True

    def open_package(self, sim_id: str, pkg: Package, params: dict | None = None) -> None:
        """Open any package under `sim_id`; `params` that still fit the manifest replace the defaults."""
        self.close()
        self._pkg, self._id = pkg, sim_id
        self._url = self._sandbox.mount(f"sim-{sim_id}", pkg.folder)
        self._params = pkg.manifest.defaults()
        for pid, value in (params or {}).items():
            param = pkg.manifest.param(pid)
            value = param.clamp(value) if param else None
            if value is not None:
                self._params[pid] = value
        self._status = "loading"
        self._last_alive = time.monotonic()
        self._watchdog.start()
        self.changed.emit()
        self.valuesChanged.emit()

    @Slot()
    def close(self) -> None:
        if self._pkg is None:
            return
        self._sandbox.unmount(f"sim-{self._id}")
        self._pkg, self._id, self._url = None, "", QUrl()
        self._params, self._outputs, self._errors = {}, {}, []
        self._changes, self._tasks, self._recent = {}, {}, []
        self._playing, self._status = True, ""
        self._watchdog.stop()
        self.changed.emit()
        self.valuesChanged.emit()
        self.historyChanged.emit()

    @Slot()
    def restart(self) -> None:
        """Reload a stuck page; parameters are sent again on its hello."""
        if self._pkg:
            self._status, self._outputs = "loading", {}
            self._last_alive = time.monotonic()
            self.changed.emit()
            self.valuesChanged.emit()
            self.reloadRequested.emit()

    @Slot("QVariantMap", str)
    def setLook(self, theme: dict, lang: str) -> None:
        """Theme colours and language for the page (SimPanel sends them from Theme / settings)."""
        self._theme, self._lang = dict(theme), lang or "en"
        if self._status == "ready":
            self._send({"t": "theme", "theme": self._theme})

    # --- page messages ---------------------------------------------------------------------------
    @Slot(str)
    def pageMessage(self, text: str) -> None:
        if not self._pkg or not text.startswith(PREFIX) or len(text) > MAX_MESSAGE:
            return
        try:
            msg = json.loads(text[len(PREFIX):])
        except ValueError:
            return
        if not isinstance(msg, dict):
            return
        kind = msg.get("t")
        self._last_alive = time.monotonic()
        if kind == "hello":
            self._status = "ready"
            self.changed.emit()
            self._send({"t": "init", "params": self._params, "theme": self._theme, "lang": self._lang,
                        "playing": self._playing})
        elif kind == "alive":
            if self._status == "hung":
                self._status = "ready"
                self.changed.emit()
        elif kind == "state" and isinstance(msg.get("v"), dict):
            self._on_state(msg["v"])
        elif kind == "param":
            self._on_page_param(msg.get("id"), msg.get("v"))
        elif kind == "event" and isinstance(msg.get("name"), str):
            data = msg.get("data")
            detail = f" {json.dumps(data, ensure_ascii=False)[:200]}" if data not in (None, {}) else ""
            self._remember(f"event: {msg['name'][:60]}{detail}")
        elif kind == "error":
            self._errors = (self._errors + [str(msg.get("message", ""))[:500]])[-MAX_ERRORS:]
            log.warning("simulation %s: %s", self._pkg.id, self._errors[-1])
            self.changed.emit()

    def _on_state(self, values: dict) -> None:
        manifest = self._pkg.manifest
        for key, value in values.items():
            if manifest.output(key) and (value is None or isinstance(value, (int, float, str, bool))):
                self._outputs[key] = value
        self.valuesChanged.emit()
        newly_done = False
        for task in self._tasks.values():
            if not task.done and task.met(self._outputs):
                task.done, task.done_at = True, time.time()
                newly_done = True
        if newly_done:
            self.historyChanged.emit()

    def _on_page_param(self, pid, value) -> None:
        param = self._pkg.manifest.param(pid) if isinstance(pid, str) else None
        value = param.clamp(value) if param else None
        if value is None or self._params.get(pid) == value:
            return
        old = self._params[pid]
        self._params[pid] = value
        self._record("page", {pid: (old, value)})
        self.valuesChanged.emit()

    def _check_alive(self) -> None:
        if self._status == "ready" and time.monotonic() - self._last_alive > HANG_AFTER_S:
            self._status = "hung"
            log.warning("simulation %s stopped responding", self._pkg.id if self._pkg else "?")
            self.changed.emit()

    def _send(self, message: dict) -> None:
        self.script.emit(f"window.BF && BF._receive({json.dumps(message, ensure_ascii=False)})")

    # --- the user's controls --------------------------------------------------------------------
    @Slot(str, "QVariant")
    def setParam(self, pid: str, value) -> None:
        if self._set({pid: value}, "user") is None:
            log.debug("simulation: rejected %s=%r", pid, value)

    @Slot(str)
    def action(self, name: str) -> None:
        if not self._pkg or name not in ACTIONS:
            return
        self._do_action(name)
        self._remember(f"user pressed {name}")

    @Slot()
    def togglePlay(self) -> None:
        self.action("pause" if self._playing else "play")

    def _do_action(self, name: str) -> None:
        if name in ("play", "pause"):
            self._playing = name == "play"
            self.valuesChanged.emit()
        self._send({"t": "action", "name": name})

    def _set(self, values: dict, by: str, action: str = "", note: str = "") -> int | None:
        """Apply parameter values; returns the change id, or None if nothing valid changed."""
        if not self._pkg:
            return None
        diff = {}
        for pid, value in values.items():
            param = self._pkg.manifest.param(pid)
            value = param.clamp(value) if param else None
            if param and param.type == "number" and value is not None and param.step:
                value = round(round((value - param.min) / param.step) * param.step + param.min, 10)
                value = min(max(value, param.min), param.max)
            if value is not None and self._params.get(pid) != value:
                diff[pid] = (self._params[pid], value)
        if not diff and not action:
            return None
        for pid, (_, new) in diff.items():
            self._params[pid] = new
            self._send({"t": "param", "id": pid, "v": new})
        if action:
            self._do_action(action)
        change_id = self._record(by, diff, action, note)
        self.valuesChanged.emit()
        return change_id

    def _record(self, by: str, diff: dict, action: str = "", note: str = "") -> int:
        change = Change(self._next_id, by, diff, action, note)
        self._next_id += 1
        self._changes[change.id] = change
        if by != "agent" and diff:
            self._remember(f"{by} changed " + ", ".join(f"{k} {fmt(a)} → {fmt(b)}" for k, (a, b) in diff.items()))
        return change.id

    def _remember(self, line: str) -> None:
        self._recent = (self._recent + [line])[-MAX_RECENT:]

    # --- the tutor ----------------------------------------------------------------------------
    def apply_agent(self, data: dict) -> int | None:
        """Apply a `bf:sim` block; returns the change id (for the "Undo" button) or None."""
        if not self._pkg or not isinstance(data, dict):
            return None
        values = data.get("set") if isinstance(data.get("set"), dict) else {}
        action = data.get("action") if data.get("action") in ACTIONS else ""
        note = data.get("note") if isinstance(data.get("note"), str) else ""
        return self._set(values, "agent", action, note[:300])

    @Slot("QVariantMap", result=int)
    def applyBlock(self, data: dict) -> int:
        """Apply a `bf:sim` block from an older answer again ("Apply" button); -1 if nothing changed."""
        change = self.apply_agent(dict(data))
        if change is not None:
            self.historyChanged.emit()
        return -1 if change is None else change

    @Slot(int, result=bool)
    def undo(self, change_id: int) -> bool:
        change = self._changes.get(change_id)
        if not self._pkg or change is None or change.undone:
            return False
        for pid, (old, _) in change.values.items():
            self._params[pid] = old
            self._send({"t": "param", "id": pid, "v": old})
        change.undone = True
        self._remember("user undid the tutor's change: " + ", ".join(
            f"{k} back to {fmt(a)}" for k, (a, _) in change.values.items()) if change.values else "user undid the tutor's action")
        self.valuesChanged.emit()
        self.historyChanged.emit()
        return True

    @Slot(int, result="QVariantMap")
    def changeInfo(self, change_id: int) -> dict:
        """{values: [{id, old, new}], action, note, undone} for the chat widget; {} if unknown."""
        change = self._changes.get(change_id)
        if change is None:
            return {}
        return {
            "values": [{"id": k, "old": a, "new": b} for k, (a, b) in change.values.items()],
            "action": change.action, "note": change.note, "undone": change.undone,
        }

    def add_task(self, data: dict) -> int | None:
        """Register a `bf:sim-task` block; returns the task id or None if it can't be checked."""
        if not self._pkg or not isinstance(data, dict):
            return None
        check = data.get("check") if isinstance(data.get("check"), dict) else {}
        output, op, value = check.get("output"), check.get("op", ""), check.get("value")
        tolerance = check.get("tolerance", 0)
        if (not isinstance(output, str) or not self._pkg.manifest.output(output) or op not in (*OPS, "=")
                or not isinstance(value, (int, float)) or isinstance(value, bool)
                or not isinstance(tolerance, (int, float)) or tolerance < 0):
            return None
        task = Task(self._next_id, str(data.get("goal", ""))[:300], output, op, float(value), float(tolerance),
                    str(data.get("hint", ""))[:300])
        self._next_id += 1
        task.done = task.met(self._outputs)
        self._tasks[task.id] = task
        self.historyChanged.emit()
        return task.id

    @Slot("QVariantMap", result=int)
    def addTaskBlock(self, data: dict) -> int:
        """Start a `bf:sim-task` from an older answer ("Start task" button); -1 if it can't be checked."""
        task = self.add_task(dict(data))
        return -1 if task is None else task

    @Slot(int, result=str)
    def taskStatus(self, task_id: int) -> str:
        task = self._tasks.get(task_id)
        return "" if task is None else "done" if task.done else "active"

    def prompt_context(self) -> str | None:
        """The <simulation> block for the system prompt: what the model is and what it shows now."""
        if not self._pkg:
            return None
        m, lang = self._pkg.manifest, self._lang
        lines = [f'<simulation id="{m.id}" name="{loc(m.name, "en")}">']
        if m.description:
            lines.append(loc(m.description, lang))
        lines.append(f"State: {'running' if self._playing else 'paused'}"
                     + (" — the page is not responding" if self._status == "hung" else ""))
        lines.append("Parameters (id, label: current value; allowed values):")
        for p in m.params:
            current = fmt(self._params.get(p.id))
            if p.type == "number":
                allowed = f"{fmt(p.min)}…{fmt(p.max)}" + (f", step {fmt(p.step)}" if p.step else "")
            elif p.type == "bool":
                allowed = "true / false"
            else:
                allowed = " / ".join(json.dumps(v, ensure_ascii=False) for v, _ in p.options)
            unit = f" {loc(p.unit, 'en')}" if p.unit else ""
            lines.append(f"- {p.id}, {loc(p.label, lang)}: {current}{unit}; {allowed}")
        lines.append("Outputs (live readings):")
        for o in m.outputs:
            value = self._outputs.get(o.id)
            shown = "not measured yet" if value is None else fmt(value) + (f" {loc(o.unit, 'en')}" if o.unit else "")
            lines.append(f"- {o.id}, {loc(o.label, lang)}: {shown}")
        if self._recent:
            lines.append("Since the last message: " + "; ".join(self._recent))
        tasks = [t for t in self._tasks.values() if not t.reported or not t.done]
        if tasks:
            lines.append("Tasks you gave: " + "; ".join(
                f'"{t.goal}" — {"DONE by the user" if t.done else "not done yet"}' for t in tasks))
        lines.append("</simulation>")
        return "\n".join(lines) + "\n\n" + TUTOR_GUIDE

    def mark_sent(self) -> None:
        """The context went to the tutor: forget reported actions and finished tasks."""
        self._recent = []
        for task in self._tasks.values():
            if task.done:
                task.reported = True
