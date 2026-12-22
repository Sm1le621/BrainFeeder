"""Simulations: manifest validation, the /_bf/ SDK path, SimHost and the built-ins' reference checks."""

import copy
import json
import time

import pytest

from brainfeeder import config
from brainfeeder.bridge.sim_host import SimHost
from brainfeeder.bridge.web_sandbox import SchemeHandler, WebSandbox
from brainfeeder.services import simulations
from brainfeeder.services.simulations import ManifestError, parse_manifest

GOOD = {
    "format": 1,
    "id": "demo",
    "name": {"en": "Demo", "ru": "Демо"},
    "params": [
        {"id": "speed", "label": "Speed", "type": "number", "min": 0, "max": 10, "step": 0.5, "default": 2, "unit": "m/s"},
        {"id": "trail", "label": "Trail", "type": "bool", "default": True},
        {"id": "view", "label": "View", "type": "choice", "default": "a",
         "options": [{"value": "a", "label": "A"}, {"value": "b", "label": {"en": "B"}}]},
    ],
    "outputs": [{"id": "distance_m", "label": "Distance", "unit": "m"}],
    "checks": [{"params": {"speed": 4}, "after_s": 1, "expect": {"distance_m": [4, 0.1]}}],
}


# --- manifest -------------------------------------------------------------------------------
def test_good_manifest():
    m = parse_manifest(GOOD)
    assert m.id == "demo" and [p.id for p in m.params] == ["speed", "trail", "view"]
    assert m.defaults() == {"speed": 2.0, "trail": True, "view": "a"}
    assert m.checks[0].expect == {"distance_m": (4.0, 0.1)}
    assert simulations.loc(m.name, "ru") == "Демо" and simulations.loc(m.name, "uk") == "Demo"


def test_param_clamp():
    speed, trail, view = parse_manifest(GOOD).params
    assert speed.clamp(50) == 10 and speed.clamp(-1) == 0 and speed.clamp(True) is None and speed.clamp("3") is None
    assert trail.clamp(False) is False and trail.clamp(1) is None
    assert view.clamp("b") == "b" and view.clamp("z") is None


@pytest.mark.parametrize("patch, problem", [
    (lambda d: d.update(format=2), "format"),
    (lambda d: d.update(id="Bad ID"), "id"),
    (lambda d: d["params"][0].update(min=5, max=1), "min < max"),
    (lambda d: d["params"][0].update(default=99), "default"),
    (lambda d: d["params"][1].update(default="yes"), "true or false"),
    (lambda d: d["params"][2].update(default="z"), "option"),
    (lambda d: d["params"].append(dict(d["params"][0])), "duplicate"),
    (lambda d: d["checks"][0].update(expect={"nope": [1, 0]}), "expect"),
    (lambda d: d["checks"][0].update(params={"speed": 99}), "params"),
    (lambda d: d.update(libs=["jquery"]), "libs"),
])
def test_bad_manifests_are_rejected(patch, problem):
    data = copy.deepcopy(GOOD)
    patch(data)
    with pytest.raises(ManifestError) as err:
        parse_manifest(data)
    assert any(problem in p for p in err.value.problems), err.value.problems


def test_builtin_packages_are_valid():
    ids = [p.id for p in simulations.builtin()]
    assert "pendulum" in ids
    for pkg in simulations.builtin():
        assert pkg.manifest.checks, f"{pkg.id}: a built-in simulation needs reference checks"
        assert "/_bf/bf-sim.js" in (pkg.folder / "index.html").read_text(encoding="utf-8")
    assert simulations.get_builtin("nope") is None


# --- sandbox: the shared /_bf/ folder ---------------------------------------------------------
def test_sdk_is_served_to_every_mounted_host(tmp_path):
    (tmp_path / "index.html").write_text("x")
    handler = SchemeHandler(lib_root=config.SIM_LIB_DIR)
    handler.roots["sim-a"] = tmp_path
    assert handler.locate("sim-a", "/_bf/bf-sim.js") == (config.SIM_LIB_DIR / "bf-sim.js").resolve()
    assert handler.locate("sim-a", "/_bf/../index.html") is None
    assert handler.locate("not-mounted", "/_bf/bf-sim.js") is None
    assert handler.locate("sim-a", "/index.html") == (tmp_path / "index.html").resolve()


# --- SimHost without a page -------------------------------------------------------------------
@pytest.fixture
def host():
    h = SimHost(WebSandbox())
    sent = []
    h.script.connect(sent.append)
    assert h.open("pendulum") and h.active and h.status == "loading"
    h.sent = sent
    yield h
    h.close()


def page(host, **message):
    host.pageMessage("BF:" + json.dumps(message))


def last_sent(host):
    js = host.sent[-1]
    return json.loads(js[js.index("(") + 1:js.rindex(")")])


def test_handshake_and_state(host):
    host.setLook({"accent": "#123456", "dark": True}, "ru")
    page(host, t="hello")
    init = last_sent(host)
    assert host.status == "ready" and init["t"] == "init" and init["lang"] == "ru"
    assert init["params"]["length_m"] == 1 and init["theme"]["accent"] == "#123456"
    page(host, t="state", v={"period_s": 2.01, "unknown": 5, "angle_deg": "x"})
    assert host.outputs == {"period_s": 2.01, "angle_deg": "x"}
    host.pageMessage("not ours")
    host.pageMessage("BF:{broken")
    page(host, t="error", message="boom")
    assert host.errors == ["boom"]


def test_user_params_are_clamped_and_stepped(host):
    host.setParam("length_m", 2.33)
    assert host.params["length_m"] == 2.35 and last_sent(host) == {"t": "param", "id": "length_m", "v": 2.35}
    host.setParam("length_m", 99)
    assert host.params["length_m"] == 5
    count = len(host.sent)
    host.setParam("nope", 1)
    host.setParam("view", "sideways")
    assert len(host.sent) == count
    assert "user changed length_m 1 → 2.35" in host.prompt_context()


def test_agent_change_and_undo(host):
    change = host.apply_agent({"set": {"length_m": 2, "bogus": 1}, "action": "pause", "note": "Watch the period"})
    assert host.params["length_m"] == 2 and not host.playing
    info = host.changeInfo(change)
    assert info["values"] == [{"id": "length_m", "old": 1.0, "new": 2.0}] and info["note"] == "Watch the period"
    assert host.undo(change) and host.params["length_m"] == 1.0 and host.changeInfo(change)["undone"]
    assert not host.undo(change)
    assert host.apply_agent({"set": {"length_m": 1}}) is None  # nothing to change
    assert host.applyBlock({"set": {"gravity": 1.62}}) > 0 and host.params["gravity"] == 1.62


def test_page_param_and_actions(host):
    page(host, t="param", id="amplitude_deg", v=45)
    assert host.params["amplitude_deg"] == 45
    host.togglePlay()
    assert not host.playing and last_sent(host) == {"t": "action", "name": "pause"}
    host.action("explode")
    assert last_sent(host)["name"] == "pause"


def test_tasks_are_checked_on_live_outputs(host):
    assert host.add_task({"goal": "x", "check": {"output": "nope", "op": "<", "value": 1}}) is None
    assert host.add_task({"goal": "x", "check": {"output": "period_s", "op": "~", "value": 1}}) is None
    task = host.add_task({"goal": "Make the period 3 s", "check": {"output": "period_s", "op": "=", "value": 3, "tolerance": 0.05}})
    assert host.taskStatus(task) == "active"
    page(host, t="state", v={"period_s": 2.5})
    assert host.taskStatus(task) == "active"
    page(host, t="state", v={"period_s": 3.02})
    assert host.taskStatus(task) == "done"
    assert '"Make the period 3 s" — DONE by the user' in host.prompt_context()
    host.mark_sent()
    assert "Make the period" not in host.prompt_context()


def test_prompt_context(host):
    page(host, t="state", v={"period_s": 2.0099})
    page(host, t="event", name="stopped", data={"after_s": 12})
    ctx = host.prompt_context()
    assert '<simulation id="pendulum" name="Pendulum">' in ctx
    assert "- length_m, Length: 1 m; 0.1…5, step 0.05" in ctx
    assert '- view, View: "both"; "both" / "swing" / "phase"' in ctx
    assert "period_s, Measured period: 2.01 s" in ctx and "energy_j, Total energy: not measured yet" in ctx
    assert 'event: stopped {"after_s": 12}' in ctx and "```bf:sim" in ctx
    host.mark_sent()
    assert "Since the last message" not in host.prompt_context()


def test_hang_detection(host):
    page(host, t="hello")
    host._last_alive = time.monotonic() - 60
    host._check_alive()
    assert host.status == "hung"
    page(host, t="alive")
    assert host.status == "ready"


def test_close_and_unknown(host):
    host.close()
    assert not host.active and host.prompt_context() is None and host.params == {}
    assert not host.open("nope")


# --- the built-ins compute the right physics (WebEngine) ---------------------------------------
@pytest.mark.parametrize("sim_id", [p.id for p in simulations.builtin()])
def test_builtin_reference_checks(sim_id, qt_app):
    from brainfeeder.bridge.sim_checks import run_checks

    results = run_checks(sim_id)
    assert results and all(r.ok for r in results), "\n".join(str(r) for r in results if not r.ok)
