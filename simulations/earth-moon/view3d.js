// The 3D view of "Earth and Moon". The orbit has radius R; sizes and heights above the ecliptic are both
// enlarged K times, so the shadows meet the bodies exactly when the model counts an eclipse:
//   solar: the Moon's height < SOLAR_LIMIT  <=>  its offset < Earth radius + Moon radius
//   lunar: the Moon's height < LUNAR_LIMIT  <=>  its offset < umbra radius + Moon radius
import { THREE, createStage } from "/_bf/bf-three.js";

export const K = 3;
const R = 10, SUN_AT = 13, RAD = Math.PI / 180;
const MOON_TO_EARTH = 0.2725;

export function create(container, { solarLimit, lunarLimit, text, latitude }) {
  const EARTH_R = R * K * solarLimit * RAD / (1 + MOON_TO_EARTH), MOON_R = EARTH_R * MOON_TO_EARTH;
  const UMBRA_R = R * K * lunarLimit * RAD - MOON_R;
  const stage = createStage(container, {
    radius: SUN_AT * 1.08, direction: [0.25, 0.55, 1], background: "#0b0d17", labelColor: "#c9cbd8", shadows: true,
  });
  const { scene } = stage;

  // geocentric longitude and height (degrees) -> scene; y is ecliptic north, longitude grows counterclockwise from above
  const place = (v, lon, lat, r) => {
    const b = K * lat * RAD;
    return v.set(r * Math.cos(b) * Math.cos(lon * RAD), r * Math.sin(b), -r * Math.cos(b) * Math.sin(lon * RAD));
  };

  // ---- light: parallel rays from the Sun; the shadow map covers only the Sun–Earth line ----
  const light = new THREE.DirectionalLight(0xffffff, 3);
  light.castShadow = true;
  light.shadow.mapSize.set(1024, 1024);
  Object.assign(light.shadow.camera, { left: -1.2, right: 1.2, top: 1.2, bottom: -1.2, near: 0.5, far: SUN_AT + 2 });
  light.shadow.bias = -0.002;
  scene.add(light, light.target, new THREE.AmbientLight(0x8890b0, 0.35));

  // ---- the Sun ----
  const sun = new THREE.Mesh(new THREE.SphereGeometry(0.9, 32, 16), new THREE.MeshBasicMaterial({ color: "#ffd56b" }));
  sun.add(glow(5));
  scene.add(sun);
  stage.label(text("sun"), sun, 1.1);

  // ---- the Earth ----
  const earth = new THREE.Mesh(new THREE.SphereGeometry(EARTH_R, 48, 32),
    new THREE.MeshStandardMaterial({ map: earthTexture(), roughness: 0.85 }));
  earth.receiveShadow = true;
  earth.rotation.z = -23.4 * RAD;
  scene.add(earth);
  const earthPoint = new THREE.Group();   // labels stay upright, not tilted with the axis
  scene.add(earthPoint);
  stage.label(text("earth"), earthPoint, EARTH_R * 1.25);

  // ---- the Moon: the same side always faces the Earth ----
  const moon = new THREE.Mesh(new THREE.SphereGeometry(MOON_R, 32, 24),
    new THREE.MeshStandardMaterial({ map: moonTexture(), roughness: 1 }));
  moon.castShadow = true;
  scene.add(moon);
  stage.label(text("moon"), moon, MOON_R * 1.9);

  // ---- the Earth's umbra and the Moon's shadow ----
  const shadowMaterial = new THREE.MeshBasicMaterial({
    color: "#8fa0ff", transparent: true, opacity: 0.13, depthWrite: false, side: THREE.DoubleSide,
  });
  const umbraLength = R * 1.25;
  const umbraEnd = EARTH_R + (UMBRA_R - EARTH_R) * 1.25;
  const umbra = new THREE.Mesh(new THREE.CylinderGeometry(umbraEnd, EARTH_R, umbraLength, 40, 1, true), shadowMaterial);
  const moonShadow = new THREE.Mesh(new THREE.CylinderGeometry(MOON_R * 0.2, MOON_R, R, 24, 1, true), shadowMaterial);
  scene.add(umbra, moonShadow);

  // ---- the ecliptic, the orbit (bright above the ecliptic) and the line of nodes ----
  const plane = new THREE.Mesh(new THREE.CircleGeometry(R * 1.12, 96), new THREE.MeshBasicMaterial({
    color: "#5b6cff", transparent: true, opacity: 0.09, depthWrite: false, side: THREE.DoubleSide,
  }));
  plane.rotation.x = -Math.PI / 2;
  scene.add(plane);
  const N = 240;
  const above = line("#a79bff"), below = line("#5a5d78"), nodes = line("#8a8da6", 2), height = line("#ffffff", 2);
  function line(color, points = N * 2) {
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(points * 3), 3));
    const l = new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.95 }));
    l.frustumCulled = false;
    scene.add(l);
    return l;
  }
  const nodePoints = [new THREE.Group(), new THREE.Group()];
  scene.add(...nodePoints);
  stage.label("☊ " + text("node"), nodePoints[0], 0.2);
  stage.label("☋", nodePoints[1], 0.2);

  const v = new THREE.Vector3(), w = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0);
  let drawnNode = null, drawnTilt = null;
  function drawOrbit(node, tilt) {
    if (node === drawnNode && tilt === drawnTilt) return;
    drawnNode = node; drawnTilt = tilt;
    const a = above.geometry.attributes.position, b = below.geometry.attributes.position;
    let na = 0, nb = 0;
    for (let i = 0; i < N; i++) {
      const l0 = node + i * 360 / N, l1 = node + (i + 1) * 360 / N;
      place(v, l0, latitude(l0, node), R); place(w, l1, latitude(l1, node), R);
      if (i < N / 2) { a.setXYZ(na++, v.x, v.y, v.z); a.setXYZ(na++, w.x, w.y, w.z); }
      else { b.setXYZ(nb++, v.x, v.y, v.z); b.setXYZ(nb++, w.x, w.y, w.z); }
    }
    above.geometry.setDrawRange(0, na); below.geometry.setDrawRange(0, nb);
    a.needsUpdate = b.needsUpdate = true;
    const n = nodes.geometry.attributes.position;
    nodePoints.forEach((point, i) => {
      place(point.position, node + 180 * i, 0, R * 1.12);
      n.setXYZ(i, point.position.x, 0, point.position.z);
    });
    n.needsUpdate = true;
  }

  const LIT = new THREE.Color("#ffffff"), ECLIPSED = new THREE.Color("#7a2a18");
  function draw({ moonLon, sunLon, nodeLon, tilt }) {
    drawOrbit(nodeLon, tilt);
    place(sun.position, sunLon, 0, SUN_AT);
    light.position.copy(sun.position);

    const lat = latitude(moonLon, nodeLon);
    place(moon.position, moonLon, lat, R);
    moon.rotation.y = (moonLon + 180) * RAD;
    const h = height.geometry.attributes.position;   // the Moon's height above the ecliptic
    h.setXYZ(0, moon.position.x, moon.position.y, moon.position.z);
    h.setXYZ(1, moon.position.x, 0, moon.position.z);
    h.needsUpdate = true;

    // shadows point away from the Sun
    v.copy(sun.position).negate().normalize();
    umbra.quaternion.setFromUnitVectors(up, v);
    umbra.position.copy(v).multiplyScalar(umbraLength / 2);
    moonShadow.quaternion.copy(umbra.quaternion);
    moonShadow.position.copy(moon.position).addScaledVector(v, R / 2);

    // a lunar eclipse: how deep the Moon is in the umbra
    const along = moon.position.dot(v);
    const offset = Math.sqrt(Math.max(moon.position.lengthSq() - along * along, 0));
    const depth = along > 0 ? THREE.MathUtils.clamp((UMBRA_R + MOON_R - offset) / (2 * MOON_R), 0, 1) : 0;
    moon.material.color.lerpColors(LIT, ECLIPSED, depth);
    stage.render();
  }

  return { draw, get webgl() { return stage.webgl; } };
}

// ---- textures drawn in code ----
function canvasTexture(width, height, paint) {
  const c = document.createElement("canvas");
  c.width = width; c.height = height;
  paint(c.getContext("2d"), width, height);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 4;
  return t;
}

function glow(size) {
  const map = canvasTexture(128, 128, g => {
    const r = g.createRadialGradient(64, 64, 8, 64, 64, 64);
    r.addColorStop(0, "rgba(255,214,110,0.9)"); r.addColorStop(0.35, "rgba(255,180,60,0.3)"); r.addColorStop(1, "rgba(255,160,40,0)");
    g.fillStyle = r; g.fillRect(0, 0, 128, 128);
  });
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map, transparent: true, depthWrite: false }));
  s.scale.set(size, size, 1);
  return s;
}

// Rough outlines of the continents, [longitude, latitude]
const LAND = [
  [[-168, 66], [-156, 71], [-125, 70], [-95, 72], [-80, 73], [-62, 60], [-56, 52], [-66, 45], [-75, 38], [-81, 26], [-90, 30], [-97, 26], [-95, 18], [-88, 21], [-83, 10], [-78, 8], [-92, 14], [-106, 21], [-117, 32], [-125, 42], [-130, 54], [-150, 60], [-165, 55]],
  [[-78, 8], [-62, 10], [-50, 1], [-35, -7], [-39, -18], [-48, -27], [-58, -38], [-66, -47], [-69, -55], [-75, -48], [-72, -30], [-71, -18], [-81, -6]],
  [[-17, 15], [-10, 30], [-5, 36], [10, 37], [20, 32], [33, 31], [43, 12], [51, 11], [40, -4], [40, -16], [32, -29], [19, -35], [12, -18], [9, 2], [4, 6], [-8, 4]],
  [[-9, 37], [-9, 44], [0, 48], [8, 54], [6, 60], [14, 68], [28, 71], [45, 67], [70, 73], [105, 78], [140, 73], [180, 69], [178, 63], [163, 60], [156, 51], [140, 54], [128, 38], [121, 38], [122, 30], [108, 20], [105, 9], [100, 14], [95, 17], [88, 22], [80, 8], [73, 20], [60, 25], [57, 18], [44, 13], [35, 30], [36, 36], [27, 37], [22, 37], [14, 45], [16, 38], [8, 44], [3, 42], [-2, 37]],
  [[114, -22], [122, -17], [131, -12], [137, -15], [142, -11], [150, -23], [153, -30], [147, -38], [138, -34], [129, -32], [116, -35]],
  [[-55, 60], [-43, 60], [-22, 70], [-20, 80], [-35, 83], [-65, 80], [-55, 70]],
  [[-180, -78], [-120, -73], [-65, -65], [-60, -75], [0, -70], [60, -67], [140, -66], [180, -78], [180, -90], [-180, -90]],
];
function earthTexture() {
  return canvasTexture(1024, 512, (g, w, h) => {
    g.fillStyle = "#2b6cb5"; g.fillRect(0, 0, w, h);
    LAND.forEach((shape, i) => {
      g.fillStyle = i >= 5 ? "#eef2f5" : "#5d9a55";
      g.beginPath();
      shape.forEach(([lon, lat], j) => g[j ? "lineTo" : "moveTo"]((lon + 180) / 360 * w, (90 - lat) / 180 * h));
      g.fill();
    });
    g.fillStyle = "#eef2f5"; g.fillRect(0, 0, w, h * 0.03);
  });
}

function moonTexture() {   // the maria are on the near side, around the middle of the map
  return canvasTexture(512, 256, (g, w, h) => {
    g.fillStyle = "#d9d5c8"; g.fillRect(0, 0, w, h);
    g.fillStyle = "#8f8d88";
    for (const [lon, lat, rx, ry] of [[-15, 33, 18, 13], [18, 28, 10, 8], [31, 8, 12, 9], [59, 17, 6, 5], [52, -8, 9, 9], [-50, 15, 18, 26], [-22, -21, 10, 8], [-39, -24, 6, 6], [35, -15, 6, 6]]) {
      g.beginPath(); g.ellipse((lon + 180) / 360 * w, (90 - lat) / 180 * h, rx / 360 * w, ry / 180 * h, 0, 0, 7); g.fill();
    }
    g.fillStyle = "#f4f1e6";
    for (const [lon, lat] of [[-11, -43], [-20, 10], [-47, 24]]) {
      g.beginPath(); g.arc((lon + 180) / 360 * w, (90 - lat) / 180 * h, 4, 0, 7); g.fill();
    }
  });
}
