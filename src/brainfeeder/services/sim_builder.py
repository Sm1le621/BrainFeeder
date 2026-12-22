"""The AI simulation builder: its reference for the model, and the files the model answers with.

The agent sends files as `bf:sim-file` blocks (a whole file) or `bf:sim-edit` blocks (search and
replace). The current files go into the system prompt, so older copies are cut out of the history.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from functools import cache

from brainfeeder import config
from brainfeeder.services import blocks, simulations, user_sims
from brainfeeder.services.blocks import Segment

MODE_ID = "builder"
FILE_TYPES = ("sim-file", "sim-edit")
EXAMPLES = ("pendulum", "earth-moon")   # the first one only for local models
# Typical answer sizes for the cost shown before a generation
NEW_OUTPUT_TOKENS = 14_000
EDIT_OUTPUT_TOKENS = 4_000

_FORMAT = '''## Answer format
Send every new file, or a file you rewrite completely, as one block. Close it with the same number of backticks:
````bf:sim-file path="index.html"
<!DOCTYPE html>
...
````
A new simulation always needs both `manifest.json` and `index.html`. More .js / .css / .json / .svg files are allowed but rarely needed.

To change a file that is already in <draft>, prefer edits, they are much shorter:
````bf:sim-edit path="index.html"
<<<<<<< SEARCH
const g = 9.8;
=======
const g = 9.81;
>>>>>>> REPLACE
````
SEARCH must be copied from the current file exactly, including spaces, and must occur in it only once; add neighbouring lines if needed. A block may hold several SEARCH / REPLACE pairs, applied in order. Keep the manifest "id" when you change a simulation; use a new id for a different one.
Earlier files in the conversation are replaced by a note in square brackets. Never write such notes yourself: always send real blocks.'''

_RULES = f'''## Page rules
- The page runs offline in a sandbox: no network, CDNs, external fonts or images, no alert() / prompt(), no localStorage. Only its own files and `/_bf/bf-sim.js`.
- Draw with Canvas 2D or SVG by default. Use 3D only when depth matters for understanding (orbits, fields, crystals, molecules) or the user asks for it: then set "libs": ["three"] in the manifest and import from "/_bf/bf-three.js" in a <script type="module"> (see "3D" below). There are no other libraries.
- In 3D: compute the model separately from the scene, so outputs and checks work even without WebGL. Create geometries, materials and textures once and only move them in draw. Paint textures on a canvas, there are no image files. Add lights, or use MeshBasicMaterial.
- Load the SDK in <head>: <script src="/_bf/bf-sim.js"></script>, and start everything inside BF.ready(...).
- Do not build sliders or play / pause buttons: the app shows the controls for all "params" and the readings of all "outputs" itself.
- Take colours from BF.theme (bg, text, muted, border, accent) with fallbacks, or from CSS var(--bf-bg) etc., so the page works in light and dark themes. Use BF.lang for text inside the page.
- Handle devicePixelRatio and any size: the panel may be 300 to 1200 px wide.
- "reset" must return the model to its starting state for the current parameters. Report outputs with BF.state(...) on every draw; use null while a value is not known yet.
- Advance the model only in the step function of BF.loop, by the dt it gets. Never use endless loops or unbounded arrays.

## manifest.json
"format": 1; "id": lowercase letters, digits and '-' (max 40); "name", "description": {{"en": ..., "ru": ..., "uk": ...}}; "version": "1.0.0"; "subject": physics | astronomy | electronics | chemistry | biology | math; "topics": [texts].
"params": [{{"id", "label", "type": "number" | "bool" | "choice", "default", ...}}]; number: "min", "max", "step", "unit"; choice: "options": [{{"value", "label"}}]. The ids are lowercase with '_'; a number's default lies on the step grid.
"outputs": [{{"id", "label", "unit"}}].
"checks": [{{"params": {{changed values, others stay default}}, "after_s": seconds of real time to wait, "expect": {{"<output id>": [value, tolerance]}}}}]. Give 2–4 checks, each with after_s as small as possible (at most {simulations.MAX_CHECK_SECONDS}, together under 20 s), on values that do not depend on the exact moment.'''


@cache
def reference(compact: bool = False) -> str:
    """What the model must know to build a simulation. compact: one example instead of two."""
    sdk = (config.SIM_LIB_DIR / "bf-sim.js").read_text(encoding="utf-8")
    three = (config.SIM_LIB_DIR / "bf-three.js").read_text(encoding="utf-8")
    parts = [_FORMAT, _RULES, "## SDK\n" + _header(sdk), "## 3D\n" + _header(three)]
    for sim_id in EXAMPLES[:1] if compact else EXAMPLES:
        pkg = simulations.get_builtin(sim_id)
        if pkg is not None:
            parts.append(f'## Example: {sim_id}\n' + _files_xml(user_sims.read_package(pkg.folder)))
    return "\n\n".join(parts)


def _header(source: str) -> str:
    return source[source.index("/*"):source.index("*/") + 2]


def _files_xml(files: dict[str, str]) -> str:
    order = sorted(files, key=lambda p: (p != "manifest.json", p != "index.html", p))
    return "\n".join(f'<file path="{p}">\n{_lf(files[p]).rstrip()}\n</file>' for p in order)


def _lf(text: str) -> str:
    return text.replace("\r\n", "\n")


def draft_context(files: dict[str, str]) -> str:
    return "<draft>\n" + _files_xml(files) + "\n</draft>"


def strip_files(text: str) -> str:
    """An old answer without the bodies of its file blocks."""
    if not has_files(text):
        return text
    return blocks.replace(text, FILE_TYPES, lambda t, attrs: (
        f"[{'edits of' if t == 'sim-edit' else 'file'} {attrs.get('path', '?')}: left out, "
        "the current version is in <draft>]"
    ))


def has_files(text: str) -> bool:
    return any(f"bf:{t}" in text for t in FILE_TYPES)


# --- applying an answer --------------------------------------------------------------------------
_EDIT = re.compile(
    r"^<{5,9} ?SEARCH[ \t]*\n(?P<old>.*?)^={5,9}[ \t]*\n(?P<new>.*?)^>{5,9} ?REPLACE[ \t]*$", re.M | re.S
)


def apply_edits(text: str, body: str) -> tuple[str, list[str]]:
    """Apply SEARCH / REPLACE pairs; pairs that don't fit are skipped and reported."""
    pairs = [(m["old"], m["new"]) for m in _EDIT.finditer(body.replace("\r\n", "\n") + "\n")]
    if not pairs:
        return text, ["no SEARCH / REPLACE pairs found in the edit block"]
    text, problems = text.replace("\r\n", "\n"), []
    for i, (old, new) in enumerate(pairs, 1):
        span = _find(text, old)
        if isinstance(span, str):
            problems.append(f"edit {i}: {span}")
        else:
            start, end = span
            if not text[start:end].endswith("\n") and end < len(text):
                new = new.rstrip("\n")      # a part of a line
            text = text[:start] + new + text[end:]
    return text, problems


def _find(text: str, old: str) -> tuple[int, int] | str:
    """Span of the whole lines `old`; if they aren't there exactly, trailing spaces are ignored."""
    if not old.strip():
        return "SEARCH is empty"
    lines = text.splitlines(keepends=True)
    wanted = old.splitlines()
    for clean in (lambda s: s.rstrip("\n"), str.rstrip):
        have, want = [clean(x) for x in lines], [clean(x) for x in wanted]
        hits = [i for i in range(len(have) - len(want) + 1) if have[i:i + len(want)] == want]
        if len(hits) == 1:
            start = sum(len(x) for x in lines[:hits[0]])
            return start, start + sum(len(x) for x in lines[hits[0]:hits[0] + len(want)])
        if len(hits) > 1:
            return f"SEARCH occurs {len(hits)} times, it must be unique: {wanted[0].strip()[:80]!r}"
    fragment = old.rstrip("\n")      # a part of a line
    if text.count(fragment) == 1 and "\n" not in fragment:
        start = text.index(fragment)
        return start, start + len(fragment)
    return f"SEARCH text not found: {wanted[0].strip()[:80]!r}"


def apply_blocks(base: dict[str, str], segments: Iterable[Segment]) -> tuple[dict[str, str], list[str]] | None:
    """The package after the file blocks of an answer: (files, problems), or None if it has none.

    An answer that brings its own index.html and a manifest with another id starts a new package."""
    segs = [s for s in segments if s.type in FILE_TYPES]
    if not segs:
        return None
    whole = {s.attrs.get("path"): s.text for s in segs if s.type == "sim-file" and s.kind == "block"}
    if {"index.html", "manifest.json"} <= whole.keys():
        new_id = manifest_id(whole)
        if new_id and new_id != manifest_id(base):
            base = {}
    files, problems = dict(base), []
    for s in segs:
        path = s.attrs.get("path", "")
        why = user_sims.path_problem(path)
        if why:
            problems.append(f"{path or 'a file without a path'}: {why}")
        elif s.kind != "block":
            problems.append(f"{path}: the answer was cut off before the end of the block, send it again")
        elif s.type == "sim-file":
            files[path] = s.text + "\n"
        elif path not in files:
            problems.append(f"{path}: there is no such file to edit")
        else:
            files[path], failed = apply_edits(files[path], s.text)
            problems += [f"{path}: {p}" for p in failed]
    return files, problems


def manifest_id(files: dict[str, str]) -> str:
    data, _ = blocks.loads_tolerant(files.get("manifest.json", ""))
    return data["id"] if isinstance(data, dict) and isinstance(data.get("id"), str) else ""


def own_copy(files: dict[str, str]) -> dict[str, str]:
    """A built-in (or somebody's) package as the start of the user's own version."""
    data = json.loads(files["manifest.json"])
    suffix = {"en": "my version", "ru": "моя версия", "uk": "моя версія"}
    name = data["name"] if isinstance(data["name"], dict) else {"en": data["name"]}
    data["name"] = {k: v if v.endswith(f"({suffix.get(k, suffix['en'])})") else f"{v} ({suffix.get(k, suffix['en'])})"
                    for k, v in name.items()}
    data.setdefault("based_on", data["id"])
    return {**{p: _lf(t) for p, t in files.items()}, "manifest.json": json.dumps(data, ensure_ascii=False, indent=2) + "\n"}
