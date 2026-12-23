# Formulas and diagrams

`index.html` is a hidden sandboxed page of the app (`src/brainfeeder/bridge/rich_renderer.py`): it turns TeX and
Mermaid source from the answers into PNG images. Everything is local, the page has no network access.

- `mathjax/` — MathJax 4.1.3 (Apache-2.0), only the parts for TeX → SVG: `startup.js`, `core.js`, `loader.js`,
  `input/tex*`, `output/svg.js`; without the menu and the speech modules. `font/` is `@mathjax/mathjax-newcm-font`
  4.1.3 without scripts the chat does not need (Arabic, Braille, Cherokee, Devanagari, Hebrew, phonetics, …);
  `mhchem/` is `@mathjax/mathjax-mhchem-font-extension` 4.1.3 (arrows of `\ce{…}`).
- `mermaid/` — Mermaid 13.0.0 (MIT), `dist/mermaid.min.js`.

The files are unchanged copies from the npm packages.
