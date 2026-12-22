three.js 0.188.0 (MIT, see LICENSE), from the npm package `three`: `build/three.core.js`, `build/three.module.js`,
`examples/jsm/controls/OrbitControls.js`, `examples/jsm/renderers/CSS2DRenderer.js`.

The only change: the two add-ons import `./three.module.js` instead of the bare name `three`, so pages need no import map.
Simulations use it through `/_bf/bf-three.js`.
