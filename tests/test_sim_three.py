"""3D simulations: three.js from /_bf/, the stage helper, and what happens without WebGL."""

import json

import pytest

from brainfeeder import config
from brainfeeder.bridge.sim_checks import run_checks
from brainfeeder.services import simulations

PAGE = """<!DOCTYPE html><html><head><script src="/_bf/bf-sim.js"></script></head>
<body><div id="view" style="width:300px;height:200px"></div><script type="module">
import { THREE, createStage } from "%s";
const box = document.getElementById("view");
const stage = createStage(box, { radius: 2 });
stage.scene.add(new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), new THREE.MeshBasicMaterial({ color: "red" })));
stage.label("Box", stage.scene.children[0], 1);
const first = stage.renderer;
if (first) setTimeout(() => first.getContext().getExtension("WEBGL_lose_context").loseContext(), 300);
function alive() {   // after the loss: a new canvas that works; without WebGL: a message
  if (!stage.webgl) return box.textContent.includes("3D is not available");
  return stage.renderer !== first && !stage.renderer.getContext().isContextLost() && box.querySelectorAll("canvas").length === 1;
}
BF.ready(() => BF.loop(() => {}, () => { stage.render(); BF.state({ alive: alive() ? 1 : 0 }); }));
</script></body></html>"""


def three_package(folder, module="/_bf/bf-three.js"):
    manifest = {
        "format": 1, "id": "three-test", "name": "3D", "version": "1.0.0", "subject": "physics", "libs": ["three"],
        "params": [], "outputs": [{"id": "alive", "label": "Alive"}],
        "checks": [{"params": {}, "after_s": 4, "expect": {"alive": [1, 0]}}],
    }
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (folder / "index.html").write_text(PAGE % module, encoding="utf-8")
    return simulations.Package(folder=folder, manifest=simulations.load_package(folder))


def test_three_is_complete():
    folder = config.SIM_LIB_DIR / "three"
    names = {p.name for p in folder.iterdir()}
    assert {"three.module.js", "three.core.js", "OrbitControls.js", "CSS2DRenderer.js", "LICENSE"} <= names
    for addon in ("OrbitControls.js", "CSS2DRenderer.js"):   # bare "three" can't be resolved in the page
        assert "from 'three'" not in (folder / addon).read_text(encoding="utf-8")


def test_stage_survives_a_lost_context(qt_app, tmp_path):
    results = run_checks(three_package(tmp_path))
    assert results and all(r.ok for r in results), [str(r) for r in results]


def test_a_module_that_cannot_be_loaded_is_reported(qt_app, tmp_path):
    with pytest.raises(RuntimeError, match="page errors"):
        run_checks(three_package(tmp_path, "/_bf/no-such-file.js"))
