/* 3D for BrainFeeder simulations (served at /_bf/bf-three.js), on top of three.js. "libs": ["three"] in the manifest.
 *
 *   <script type="module">
 *   import { THREE, createStage } from "/_bf/bf-three.js";
 *   const stage = createStage(document.getElementById("view"), { radius: 10 });
 *   stage.scene.add(mesh);                  your objects and lights
 *   stage.label("Earth", mesh, 1.2);        a text above an object; returns { text, visible } to change it
 *   stage.render();                         call it in draw() of BF.loop
 *
 * createStage(container, options):
 *   radius      size of the scene: the camera is placed so that a sphere of this radius fits
 *   direction   [x, y, z] from the centre to the camera, default [0, 0.6, 1]; y is up
 *   background  a colour; default: the app theme
 *   shadows     true: shadow maps (also set castShadow / receiveShadow and a light's castShadow)
 * The stage has scene, camera, controls (mouse: rotate, wheel: zoom), renderer and webgl. It follows the size of
 * the container. Without WebGL (webgl is false, renderer is null) a message is shown, and the model keeps running.
 */
import * as THREE from "./three/three.module.js";
import { OrbitControls } from "./three/OrbitControls.js";
import { CSS2DObject, CSS2DRenderer } from "./three/CSS2DRenderer.js";

const NO_WEBGL = {
  en: "3D is not available: the graphics driver does not support WebGL or has stopped. The readings below still work.",
  ru: "3D недоступно: видеодрайвер не поддерживает WebGL или перестал отвечать. Показания ниже по-прежнему работают.",
  uk: "3D недоступне: відеодрайвер не підтримує WebGL або перестав відповідати. Показники нижче й далі працюють.",
};

function createStage(container, options = {}) {
  const BF = window.BF;
  const radius = options.radius || 10;
  const direction = new THREE.Vector3(...(options.direction || [0, 0.6, 1])).normalize();
  if (getComputedStyle(container).position === "static") container.style.position = "relative";
  container.style.overflow = "hidden";

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(40, 1, radius / 100, radius * 40);
  let renderer = null, controls = null, note = null;
  let touched = false, width = 0, height = 0;
  const labels = new CSS2DRenderer();
  labels.domElement.style.cssText = "position:absolute;left:0;top:0;pointer-events:none";

  function start() {   // true if WebGL works
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true });
    } catch (e) {
      renderer = null;
      return false;
    }
    const canvas = renderer.domElement;
    renderer.shadowMap.enabled = !!options.shadows;
    canvas.style.display = "block";
    canvas.addEventListener("webglcontextlost", () => setTimeout(recover, 1000, canvas, 5));
    container.prepend(canvas);
    if (controls) {
      controls.disconnect();
      controls.connect(canvas);
    } else {
      controls = new OrbitControls(camera, canvas);
      controls.enableDamping = true;
      controls.enablePan = false;
      controls.minDistance = radius * 0.15;
      controls.maxDistance = radius * 12;
      controls.addEventListener("start", () => { touched = true; });
    }
    width = height = 0;   // resize() sets the size of the new canvas
    return true;
  }

  // The graphics driver was reset (sleep, an update): if the browser does not bring the canvas back, take a new one
  function recover(canvas, attempts) {
    if (renderer && (renderer.domElement !== canvas || !renderer.getContext().isContextLost())) return;
    if (renderer) renderer.dispose();
    canvas.remove();
    if (start()) showNote(false);
    else if (attempts > 1) setTimeout(recover, 2000, canvas, attempts - 1);
    else showNote(true);
  }

  function showNote(on) {
    labels.domElement.style.display = on ? "none" : "";
    if (note) note.remove();
    note = null;
    if (!on) return;
    note = document.createElement("div");
    note.textContent = NO_WEBGL[BF.lang] || NO_WEBGL.en;
    note.style.cssText = "position:absolute;inset:0;display:grid;place-items:center;padding:24px;text-align:center;"
      + "font:14px system-ui,sans-serif;color:var(--bf-muted,#888)";
    container.appendChild(note);
  }

  container.appendChild(labels.domElement);
  if (!start()) showNote(true);

  function applyTheme() {
    const bg = options.background || BF.theme.bg || "#ffffff";
    try { scene.background = new THREE.Color(bg); } catch (e) { scene.background = null; }
  }
  applyTheme();
  BF.on("theme", applyTheme);

  // Keep the whole scene in view until the user moves the camera
  camera.position.copy(direction).multiplyScalar(radius * 3);
  camera.lookAt(0, 0, 0);
  function resize() {
    const w = container.clientWidth, h = container.clientHeight;
    if (!w || !h || (w === width && h === height)) return;
    width = w; height = h;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    if (!touched) {
      const half = THREE.MathUtils.degToRad(camera.fov / 2);
      const narrow = Math.min(half, Math.atan(Math.tan(half) * camera.aspect));
      camera.position.copy(direction).multiplyScalar(radius / Math.sin(narrow));
      camera.lookAt(0, 0, 0);
    }
    if (renderer) {
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      renderer.setSize(w, h);
      labels.setSize(w, h);
    }
  }

  return {
    scene, camera,
    get controls() { return controls; },
    get renderer() { return renderer; },
    get webgl() { return renderer !== null; },

    label(text, object, height = 0) {
      const el = document.createElement("div");
      el.textContent = text;
      el.style.cssText = "font:12px system-ui,sans-serif;white-space:nowrap;transform-origin:center;color:" + (options.labelColor || "var(--bf-text,#222)");
      const item = new CSS2DObject(el);
      item.position.set(0, height, 0);
      item.center.set(0.5, 1);
      object.add(item);
      return {
        get text() { return el.textContent; },
        set text(value) { if (el.textContent !== value) el.textContent = value; },
        get visible() { return item.visible; },
        set visible(value) { item.visible = value; },
      };
    },

    render() {
      resize();
      if (!renderer || !width) return;
      controls.update();
      renderer.render(scene, camera);
      labels.render(scene, camera);
    },
  };
}

export { THREE, OrbitControls, CSS2DObject, createStage };
