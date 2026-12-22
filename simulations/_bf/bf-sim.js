/* BrainFeeder simulation SDK (served at /_bf/bf-sim.js).
 *
 * The page talks to the app through console messages ("BF:" + JSON) and the app answers with
 * BF._receive(...) — no object of the app is exposed to the page.
 *
 *   BF.ready(() => { ... })            parameters, theme and language are known
 *   BF.param("moon_mass")              current value; BF.params — all of them
 *   BF.on("param", (id, value) => {})  a parameter changed (the user, the tutor or the page)
 *   BF.on("play" | "pause" | "reset" | "theme", () => {})
 *   BF.setParam(id, value)             the page's own controls change a parameter
 *   BF.state({period_s: 2.01})         outputs for the app and the tutor (sent at most 10 times/s)
 *   BF.event("eclipse", {type: "solar"}) something the tutor should know about
 *   BF.loop(step, draw)                fixed-step physics on real time, paused with BF.playing
 *   BF.theme, BF.lang, BF.playing
 */
(function () {
  "use strict";
  const handlers = {};
  const readyCallbacks = [];
  let isReady = false;
  let pendingState = null;
  let stateTimer = null;
  let lastStateAt = 0;

  function send(message) {
    console.log("BF:" + JSON.stringify(message, (key, value) =>
      typeof value === "number" && !isFinite(value) ? null : value));
  }

  function emit(name, ...args) {
    for (const cb of handlers[name] || []) {
      try { cb(...args); } catch (e) { reportError(e); }
    }
  }

  function reportError(e) {
    send({ t: "error", message: String(e && e.stack ? e.stack.split("\n").slice(0, 3).join(" | ") : e).slice(0, 500) });
  }

  function flushState() {
    stateTimer = null;
    if (!pendingState) return;
    send({ t: "state", v: pendingState });
    pendingState = null;
    lastStateAt = Date.now();
  }

  function applyTheme(theme) {
    BF.theme = theme || {};
    const root = document.documentElement.style;
    for (const [key, value] of Object.entries(BF.theme)) {
      if (typeof value === "string") root.setProperty("--bf-" + key, value);
    }
    document.documentElement.dataset.theme = BF.theme.dark ? "dark" : "light";
  }

  const BF = {
    params: {},
    theme: {},
    lang: "en",
    playing: true,

    ready(cb) { isReady ? cb() : readyCallbacks.push(cb); },
    param(id) { return BF.params[id]; },
    on(name, cb) { (handlers[name] = handlers[name] || []).push(cb); },

    setParam(id, value) {
      if (BF.params[id] === value) return;
      BF.params[id] = value;
      send({ t: "param", id: String(id), v: value });
      emit("param", id, value);
    },

    state(values) {
      pendingState = Object.assign(pendingState || {}, values);
      const wait = 100 - (Date.now() - lastStateAt);
      if (wait <= 0) flushState();
      else if (!stateTimer) stateTimer = setTimeout(flushState, wait);
    },

    event(name, data) {
      send({ t: "event", name: String(name), data: data === undefined ? null : data });
    },

    // step(dt) advances the model by dt seconds (called in small fixed steps), draw() renders it.
    // Real elapsed time is used, so a throttled timer only makes the steps bunch up.
    loop(step, draw, dt = 0.002) {
      let last = performance.now();
      setInterval(() => {
        const now = performance.now();
        let left = Math.min((now - last) / 1000, 2);
        last = now;
        if (BF.playing) {
          try {
            while (left > 1e-9) { const h = Math.min(dt, left); step(h); left -= h; }
          } catch (e) { reportError(e); }
        }
        try { draw(); } catch (e) { reportError(e); }
      }, 16);
    },

    // Called by the app (runJavaScript)
    _receive(message) {
      switch (message.t) {
        case "init":
          BF.params = Object.assign({}, message.params);
          BF.lang = message.lang || "en";
          BF.playing = message.playing !== false;
          applyTheme(message.theme);
          if (!isReady) {
            isReady = true;
            for (const cb of readyCallbacks.splice(0)) { try { cb(); } catch (e) { reportError(e); } }
          }
          break;
        case "param":
          BF.params[message.id] = message.v;
          emit("param", message.id, message.v);
          break;
        case "action":
          if (message.name === "play") BF.playing = true;
          if (message.name === "pause") BF.playing = false;
          emit(message.name);
          break;
        case "theme":
          applyTheme(message.theme);
          emit("theme");
          break;
      }
    },
  };

  window.BF = BF;
  window.addEventListener("error", e => send({ t: "error", message: `${e.message} (${(e.filename || "").split("/").pop()}:${e.lineno})` }));
  // a script or module that could not be loaded (such errors don't bubble)
  window.addEventListener("error", e => {
    const el = e.target;
    if (el && el !== window && el.tagName === "SCRIPT") send({ t: "error", message: `could not load ${el.getAttribute("src") || "a module imported by the page"}` });
  }, true);
  window.addEventListener("unhandledrejection", e => reportError(e.reason));
  setInterval(() => send({ t: "alive" }), 1000);
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => send({ t: "hello" }));
  else send({ t: "hello" });
})();
