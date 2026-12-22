"""The user's own simulations: packages as {path: text} with a version history.

A package made by the builder is a handful of text files, so it is stored as JSON in the database
(server or guest SQLite) and unpacked by the client into a folder the sandbox can serve.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from sqlalchemy import delete, func, select

from brainfeeder.db.models import Simulation, SimulationVersion
from brainfeeder.db.session import session_scope
from brainfeeder.services import ServiceError
from brainfeeder.services.simulations import Manifest, ManifestError, parse_manifest

MAX_FILES = 20
MAX_PACKAGE_BYTES = 1024 * 1024
MAX_VERSIONS = 30        # older ones are dropped
MAX_SIMULATIONS = 200    # per user
SUFFIXES = (".html", ".js", ".css", ".json", ".svg", ".txt")
# up to 3 folders without dots, then a file name; no hidden files, "..", or drive letters
PATH_RE = re.compile(r"^(?:[A-Za-z0-9][A-Za-z0-9_-]{0,39}/){0,3}[A-Za-z0-9][A-Za-z0-9_-]{0,59}(?:\.[A-Za-z0-9_-]{1,20}){1,3}\Z")
_RESERVED = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)$", re.I)   # device names on Windows


@dataclass(frozen=True)
class SimulationInfo:
    id: int
    package_id: str              # the manifest id
    name: dict[str, str]
    description: dict[str, str]
    subject: str
    version: int                 # current version number (1, 2, ...)
    sha256: str
    checks_passed: int
    checks_total: int
    updated_at: datetime


@dataclass(frozen=True)
class VersionInfo:
    number: int
    sha256: str
    checks_passed: int
    checks_total: int
    created_at: datetime
    restored_from: int | None = field(default=None)


def path_problem(path: object) -> str | None:
    """Why `path` can't be a package file, or None if it can."""
    if not isinstance(path, str) or not PATH_RE.match(path) or path.lower().startswith("_bf/"):
        return "a relative path like 'index.html' or 'js/model.js' expected"
    if any(_RESERVED.match(part.split(".")[0]) for part in path.split("/")):
        return "a reserved file name"
    if not path.lower().endswith(SUFFIXES):
        return f"only {', '.join(SUFFIXES)} files are allowed"
    return None


def check_files(files: object) -> Manifest:
    """Validate a whole package; ManifestError lists every problem."""
    if not isinstance(files, dict) or not files:
        raise ManifestError(["the package has no files"])
    problems = []
    if len(files) > MAX_FILES:
        problems.append(f"too many files (max {MAX_FILES})")
    for path, text in files.items():
        if why := path_problem(path):
            problems.append(f"{str(path)[:80]}: {why}")
        elif not isinstance(text, str) or "\x00" in text:
            problems.append(f"{path}: text expected")
    if len({str(p).lower() for p in files}) != len(files):
        problems.append("file names must differ by more than letter case")
    if problems:
        raise ManifestError(problems)
    if sum(len(t.encode("utf-8", "replace")) for t in files.values()) > MAX_PACKAGE_BYTES:
        problems.append(f"the package is larger than {MAX_PACKAGE_BYTES // 1024} KB")
    if not files.get("index.html", "").strip():
        problems.append("index.html is missing")
    manifest = None
    if "manifest.json" not in files:
        problems.append("manifest.json is missing")
    else:
        try:
            manifest = parse_manifest(json.loads(files["manifest.json"]))
        except ManifestError as exc:
            problems += [f"manifest.json: {p}" for p in exc.problems]
        except (ValueError, RecursionError) as exc:
            problems.append(f"manifest.json: {exc}")
    if problems or manifest is None:
        raise ManifestError(problems)
    return manifest


def package_hash(files: dict[str, str]) -> str:
    blob = json.dumps(files, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8", "replace")).hexdigest()


def write_package(folder: Path, files: dict[str, str]) -> None:
    """Put the files into `folder`, replacing it. Paths are checked: they may come from a server."""
    for path in files:
        if why := path_problem(path):
            raise ManifestError([f"{path!r}: {why}"])
    folder.parent.mkdir(parents=True, exist_ok=True)
    tmp = folder.parent / f".{folder.name[:16]}-{uuid.uuid4().hex[:8]}"
    try:
        for path, text in files.items():
            target = tmp / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8", errors="replace", newline="")
        if folder.exists():
            shutil.rmtree(folder)
        tmp.rename(folder)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def read_package(folder: Path) -> dict[str, str]:
    """Text files of a package folder (files of other types are skipped)."""
    return {
        rel: p.read_bytes().decode("utf-8")
        for p in sorted(folder.rglob("*"))
        if p.is_file() and path_problem(rel := p.relative_to(folder).as_posix()) is None
    }


# --- storage -------------------------------------------------------------------------------------
def _info(s: Simulation, v: SimulationVersion) -> SimulationInfo:
    return SimulationInfo(
        s.id, s.package_id, json.loads(s.name), json.loads(s.description), s.subject,
        v.number, v.sha256, v.checks_passed, v.checks_total, v.created_at,
    )


def _validated(files: object) -> Manifest:
    try:
        return check_files(files)
    except ManifestError as exc:
        raise ServiceError("bad_package", str(exc)[:1000]) from exc


def _own(s, user_id: int, sim_id: int) -> Simulation:
    sim = s.get(Simulation, sim_id)
    if sim is None or sim.user_id != user_id:
        raise ServiceError("not_found")
    return sim


def _version(s, sim: Simulation, number: int | None = None) -> SimulationVersion:
    v = s.scalar(select(SimulationVersion).where(
        SimulationVersion.simulation_id == sim.id,
        SimulationVersion.number == (sim.current_version if number is None else number),
    ))
    if v is None:
        raise ServiceError("not_found")
    return v


def _add_version(s, sim: Simulation, manifest: Manifest, files: dict[str, str], passed: int, total: int,
                 restored_from: int | None = None) -> SimulationVersion:
    sim.package_id = manifest.id
    sim.name = json.dumps(manifest.name, ensure_ascii=False)
    sim.description = json.dumps(manifest.description, ensure_ascii=False)
    sim.subject = manifest.subject[:64]
    sim.current_version += 1
    v = SimulationVersion(
        simulation_id=sim.id, number=sim.current_version, sha256=package_hash(files),
        files=json.dumps(files, ensure_ascii=False), checks_passed=passed, checks_total=total,
        restored_from=restored_from,
    )
    s.add(v)
    s.execute(delete(SimulationVersion).where(
        SimulationVersion.simulation_id == sim.id, SimulationVersion.number <= sim.current_version - MAX_VERSIONS,
    ))
    s.flush()
    s.refresh(v)
    return v


def list_simulations(user_id: int) -> list[SimulationInfo]:
    with session_scope() as s:
        rows = s.execute(
            select(Simulation, SimulationVersion)
            .join(SimulationVersion, (SimulationVersion.simulation_id == Simulation.id)
                  & (SimulationVersion.number == Simulation.current_version))
            .where(Simulation.user_id == user_id)
            .order_by(SimulationVersion.created_at.desc(), Simulation.id.desc())
        )
        return [_info(sim, v) for sim, v in rows]


def create_simulation(user_id: int, files: dict[str, str], checks_passed: int = 0,
                      checks_total: int = 0) -> SimulationInfo:
    manifest = _validated(files)
    with session_scope() as s:
        if s.scalar(select(func.count()).select_from(Simulation).where(Simulation.user_id == user_id)) >= MAX_SIMULATIONS:
            raise ServiceError("too_many_simulations", str(MAX_SIMULATIONS))
        sim = Simulation(user_id=user_id, package_id=manifest.id, name="{}", description="{}", subject="",
                         current_version=0)
        s.add(sim)
        s.flush()
        return _info(sim, _add_version(s, sim, manifest, files, checks_passed, checks_total))


def update_simulation(user_id: int, sim_id: int, files: dict[str, str], checks_passed: int = 0,
                      checks_total: int = 0) -> SimulationInfo:
    """Save a new version (nothing happens when the files are the same as in the current one)."""
    manifest = _validated(files)
    with session_scope() as s:
        sim = _own(s, user_id, sim_id)
        current = _version(s, sim)
        if current.sha256 == package_hash(files):
            current.checks_passed, current.checks_total = checks_passed, checks_total
            s.flush()
            return _info(sim, current)
        return _info(sim, _add_version(s, sim, manifest, files, checks_passed, checks_total))


def get_package(user_id: int, sim_id: int, number: int | None = None) -> dict[str, str]:
    with session_scope() as s:
        return json.loads(_version(s, _own(s, user_id, sim_id), number).files)


def list_versions(user_id: int, sim_id: int) -> list[VersionInfo]:
    """Versions of a simulation, newest first."""
    with session_scope() as s:
        sim = _own(s, user_id, sim_id)
        rows = s.scalars(select(SimulationVersion).where(SimulationVersion.simulation_id == sim.id)
                         .order_by(SimulationVersion.number.desc()))
        return [VersionInfo(v.number, v.sha256, v.checks_passed, v.checks_total, v.created_at, v.restored_from)
                for v in rows]


def restore_version(user_id: int, sim_id: int, number: int) -> SimulationInfo:
    """Roll back: the old version's files become a new version, so nothing is lost."""
    with session_scope() as s:
        sim = _own(s, user_id, sim_id)
        old = _version(s, sim, number)
        if number == sim.current_version:
            return _info(sim, old)
        files = json.loads(old.files)
        return _info(sim, _add_version(s, sim, _validated(files), files, old.checks_passed, old.checks_total, number))


def delete_simulation(user_id: int, sim_id: int) -> None:
    with session_scope() as s:
        sim = s.get(Simulation, sim_id)
        if sim is not None and sim.user_id == user_id:
            s.execute(delete(SimulationVersion).where(SimulationVersion.simulation_id == sim.id))
            s.delete(sim)
