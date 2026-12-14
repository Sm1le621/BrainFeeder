"""Simulation packages: manifest validation and the built-in simulations (no Qt here).

A package is a folder with manifest.json + index.html (+ assets/, preview.png). The manifest
describes the parameters the user and the tutor can change, the outputs the page reports and
`checks` — reference values that prove the physics is right (see docs/roadmap.md, 2.1).
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from brainfeeder import config

FORMAT = 1
ID_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?$")
KEY_RE = re.compile(r"^[a-z_][a-z0-9_]{0,39}$")
LANGS = ("en", "ru", "uk")
PARAM_TYPES = ("number", "bool", "choice")
LIBS: frozenset[str] = frozenset()  # libraries served at /_bf/ besides the SDK (none yet: stage 3)
MAX_CHECK_SECONDS = 30


class ManifestError(ValueError):
    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class Param:
    id: str
    label: dict[str, str]
    type: str
    default: float | bool | str
    min: float = 0.0
    max: float = 0.0
    step: float = 0.0
    unit: dict[str, str] = field(default_factory=dict)   # {lang: text}; {} for none
    options: tuple[tuple[str, dict[str, str]], ...] = ()   # choice: (value, label)

    def clamp(self, value):
        """The value converted to this parameter's type and range, or None if it can't be."""
        if self.type == "bool":
            return value if isinstance(value, bool) else None
        if self.type == "choice":
            return value if isinstance(value, str) and value in {v for v, _ in self.options} else None
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            return None
        return min(max(float(value), self.min), self.max)


@dataclass(frozen=True)
class Output:
    id: str
    label: dict[str, str]
    unit: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Check:
    params: dict
    after_s: float
    expect: dict[str, tuple[float, float]]   # output -> (value, tolerance)


@dataclass(frozen=True)
class Manifest:
    id: str
    name: dict[str, str]
    version: str
    subject: str
    description: dict[str, str]
    params: tuple[Param, ...]
    outputs: tuple[Output, ...]
    checks: tuple[Check, ...] = ()
    topics: tuple[str, ...] = ()
    author: str = ""
    license: str = ""
    libs: tuple[str, ...] = ()
    raw: dict = field(default_factory=dict, compare=False)   # the manifest as read (for QML)

    def param(self, pid: str) -> Param | None:
        return next((p for p in self.params if p.id == pid), None)

    def output(self, oid: str) -> Output | None:
        return next((o for o in self.outputs if o.id == oid), None)

    def defaults(self) -> dict:
        return {p.id: p.default for p in self.params}


def loc(text: dict[str, str] | str, lang: str = "en") -> str:
    """Localized text: the language asked for, else English, else any."""
    if isinstance(text, str):
        return text
    return text.get(lang) or text.get("en") or next(iter(text.values()), "")


def _localized(value, where: str, problems: list[str], required: bool = True) -> dict[str, str]:
    if isinstance(value, str) and value.strip():
        return {"en": value}
    if isinstance(value, dict) and value and all(
        isinstance(k, str) and isinstance(v, str) and v.strip() for k, v in value.items()
    ):
        return dict(value)
    if required or value is not None:
        problems.append(f"{where}: text or {{\"en\": ..., \"ru\": ...}} expected")
    return {}


def _unit(value, where: str, problems: list[str]) -> dict[str, str]:
    """A unit: "m/s", {"en": "d", "ru": "сут"} or nothing."""
    return {} if value in (None, "") else _localized(value, where, problems)


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _param(d, i: int, problems: list[str]) -> Param | None:
    where = f"params[{i}]"
    if not isinstance(d, dict):
        problems.append(f"{where}: object expected")
        return None
    pid = d.get("id")
    if not isinstance(pid, str) or not KEY_RE.match(pid):
        problems.append(f"{where}.id: lowercase name like 'moon_mass' expected")
        return None
    where = f"param {pid}"
    label = _localized(d.get("label"), f"{where}.label", problems)
    ptype = d.get("type")
    unit = _unit(d.get("unit"), f"{where}.unit", problems)
    if ptype == "number":
        lo, hi, step, default = d.get("min"), d.get("max"), d.get("step", 0), d.get("default")
        if not (_number(lo) and _number(hi) and lo < hi):
            problems.append(f"{where}: numbers min < max expected")
            return None
        if not _number(step) or step < 0:
            problems.append(f"{where}.step: a number >= 0 expected")
            step = 0
        if not _number(default) or not lo <= default <= hi:
            problems.append(f"{where}.default: a number between min and max expected")
            return None
        return Param(pid, label, ptype, float(default), float(lo), float(hi), float(step), unit)
    if ptype == "bool":
        if not isinstance(d.get("default"), bool):
            problems.append(f"{where}.default: true or false expected")
            return None
        return Param(pid, label, ptype, d["default"], unit=unit)
    if ptype == "choice":
        options = []
        for j, o in enumerate(d.get("options") or []):
            if isinstance(o, dict) and isinstance(o.get("value"), str) and o["value"]:
                options.append((o["value"], _localized(o.get("label", o["value"]), f"{where}.options[{j}]", problems)))
            else:
                problems.append(f"{where}.options[{j}]: {{\"value\": ..., \"label\": ...}} expected")
        if not options:
            problems.append(f"{where}.options: at least one option expected")
            return None
        if d.get("default") not in {v for v, _ in options}:
            problems.append(f"{where}.default: one of the option values expected")
            return None
        return Param(pid, label, ptype, d["default"], unit=unit, options=tuple(options))
    problems.append(f"{where}.type: one of {', '.join(PARAM_TYPES)} expected")
    return None


def _check(d, i: int, params: dict[str, Param], outputs: set[str], problems: list[str]) -> Check | None:
    where = f"checks[{i}]"
    if not isinstance(d, dict):
        problems.append(f"{where}: object expected")
        return None
    values = d.get("params", {})
    if not isinstance(values, dict) or any(k not in params or params[k].clamp(v) != v for k, v in values.items()):
        problems.append(f"{where}.params: known parameters with valid values expected")
        return None
    after = d.get("after_s", 1)
    if not _number(after) or not 0 <= after <= MAX_CHECK_SECONDS:
        problems.append(f"{where}.after_s: 0..{MAX_CHECK_SECONDS} seconds expected")
        return None
    expect = {}
    for oid, pair in (d.get("expect") or {}).items():
        if oid not in outputs or not (isinstance(pair, list) and len(pair) == 2 and all(map(_number, pair)) and pair[1] >= 0):
            problems.append(f"{where}.expect.{oid}: a known output with [value, tolerance] expected")
            return None
        expect[oid] = (float(pair[0]), float(pair[1]))
    if not expect:
        problems.append(f"{where}.expect: at least one output expected")
        return None
    return Check(dict(values), float(after), expect)


def parse_manifest(data: dict) -> Manifest:
    """A validated Manifest; ManifestError lists every problem found."""
    problems: list[str] = []
    if not isinstance(data, dict):
        raise ManifestError(["manifest: a JSON object expected"])
    if data.get("format") != FORMAT:
        problems.append(f"format: {FORMAT} expected")
    sid = data.get("id")
    if not isinstance(sid, str) or not ID_RE.match(sid):
        problems.append("id: lowercase letters, digits and '-' expected (like 'earth-moon')")
        sid = ""
    name = _localized(data.get("name"), "name", problems)
    description = _localized(data.get("description"), "description", problems, required=False)
    version = data.get("version", "1.0.0")
    subject = data.get("subject", "")
    if not isinstance(version, str) or not isinstance(subject, str):
        problems.append("version / subject: text expected")
    topics = data.get("topics", [])
    if not isinstance(topics, list) or not all(isinstance(t, str) for t in topics):
        problems.append("topics: a list of texts expected")
        topics = []
    libs = data.get("libs", [])
    if not isinstance(libs, list) or any(lib not in LIBS for lib in libs):
        problems.append(f"libs: only {sorted(LIBS) or 'none'} are available")
        libs = []

    params: list[Param] = []
    for i, d in enumerate(data.get("params") or []):
        p = _param(d, i, problems)
        if p and any(q.id == p.id for q in params):
            problems.append(f"param {p.id}: duplicate id")
        elif p:
            params.append(p)
    outputs: list[Output] = []
    for i, d in enumerate(data.get("outputs") or []):
        if not isinstance(d, dict) or not isinstance(d.get("id"), str) or not KEY_RE.match(d["id"]):
            problems.append(f"outputs[{i}].id: lowercase name like 'period_days' expected")
            continue
        if any(o.id == d["id"] for o in outputs):
            problems.append(f"output {d['id']}: duplicate id")
            continue
        outputs.append(Output(d["id"], _localized(d.get("label"), f"output {d['id']}.label", problems),
                              _unit(d.get("unit"), f"output {d['id']}.unit", problems)))
    pmap, oset = {p.id: p for p in params}, {o.id for o in outputs}
    checks = [c for i, d in enumerate(data.get("checks") or []) if (c := _check(d, i, pmap, oset, problems))]

    if problems:
        raise ManifestError(problems)
    return Manifest(
        sid, name, version, subject, description, tuple(params), tuple(outputs), tuple(checks),
        tuple(topics), str(data.get("author", "")), str(data.get("license", "")), tuple(libs), data,
    )


def load_package(folder: Path) -> Manifest:
    """Manifest of a package folder (manifest.json + index.html)."""
    try:
        data = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ManifestError([f"manifest.json: {exc}"]) from exc
    manifest = parse_manifest(data)
    if not (folder / "index.html").is_file():
        raise ManifestError(["index.html is missing"])
    return manifest


@dataclass(frozen=True)
class Package:
    manifest: Manifest
    folder: Path

    @property
    def id(self) -> str:
        return self.manifest.id


@cache
def builtin() -> tuple[Package, ...]:
    """Simulations shipped with the app (config.SIMS_DIR/<id>/), sorted by id."""
    found = []
    for folder in sorted(p for p in config.SIMS_DIR.iterdir() if p.is_dir() and not p.name.startswith("_")):
        manifest = load_package(folder)  # a broken built-in is a bug: fail loudly
        if manifest.id != folder.name:
            raise ManifestError([f"{folder.name}: manifest id {manifest.id!r} differs from the folder name"])
        found.append(Package(manifest, folder))
    return tuple(found)


def get_builtin(sim_id: str | None) -> Package | None:
    return next((p for p in builtin() if p.id == sim_id), None) if sim_id else None
