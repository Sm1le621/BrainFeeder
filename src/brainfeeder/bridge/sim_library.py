"""The user's own simulations for QML, and the way from a simulation id to a package on disk.

Ids: a built-in's id ("pendulum") or "my-<n>" for an own simulation (n: its id in the storage).
Packages of own simulations are unpacked into %APPDATA%/BrainFeeder/sims/<sha256>/.
"""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot

from brainfeeder import config
from brainfeeder.bridge import log
from brainfeeder.bridge.auth_bridge import AuthBridge
from brainfeeder.bridge.listmodel import DictListModel
from brainfeeder.services import ServiceError, sim_builder, simulations, user_sims
from brainfeeder.services.simulations import ManifestError, Package
from brainfeeder.services.user_sims import SimulationInfo

_MY = re.compile(r"^my-(\d{1,18})$")
_SHA = re.compile(r"^[0-9a-f]{64}$")


def own_id(sim_id: str) -> int:
    """5 for "my-5", 0 for anything else."""
    m = _MY.match(sim_id or "")
    return int(m[1]) if m else 0


class SimLibrary(QObject):
    errorOccurred = Signal(str, str)   # code, detail
    changed = Signal()
    packageChanged = Signal(str)       # simId: saved, rolled back or deleted

    def __init__(self, auth_bridge: AuthBridge, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._auth = auth_bridge
        self._api = auth_bridge._backend
        self._infos: dict[int, SimulationInfo] = {}
        self._model = DictListModel(
            ["simId", "name", "description", "subject", "version", "checksPassed", "checksTotal"], self)
        auth_bridge.userChanged.connect(self.reload)

    model = Property(QObject, lambda self: self._model, constant=True)

    @Slot()
    def reload(self) -> None:
        infos: list[SimulationInfo] = []
        if self._auth.user is not None:
            try:
                infos = self._api.list_simulations()
            except Exception as exc:  # noqa: BLE001
                self._fail(exc)
        self._infos = {i.id: i for i in infos}
        self._model.reset([
            {"simId": f"my-{i.id}", "name": i.name, "description": i.description, "subject": i.subject,
             "version": i.version, "checksPassed": i.checks_passed, "checksTotal": i.checks_total}
            for i in infos
        ])
        self.changed.emit()

    def _fail(self, exc: Exception) -> None:
        if isinstance(exc, ServiceError):
            self.errorOccurred.emit(exc.code, exc.detail)
        else:
            log.exception("simulation library operation failed", exc_info=exc)
            self.errorOccurred.emit("unknown", str(exc))

    # --- packages -----------------------------------------------------------------------------
    def has(self, sim_id: str) -> bool:
        return simulations.get_builtin(sim_id) is not None or own_id(sim_id) in self._infos

    def package(self, sim_id: str) -> Package | None:
        """The package of a built-in or own simulation, downloaded if it isn't on this device yet."""
        if (builtin := simulations.get_builtin(sim_id)) is not None:
            return builtin
        info = self._infos.get(own_id(sim_id))
        if info is None:
            return None
        try:
            return self._cached(info)
        except ManifestError as exc:
            self.errorOccurred.emit("bad_package", str(exc))
        except Exception as exc:  # noqa: BLE001
            self._fail(exc)
        return None

    def _cached(self, info: SimulationInfo) -> Package:
        if not _SHA.match(info.sha256):      # it becomes a folder name
            raise ManifestError(["bad package hash"])
        folder: Path = config.data_dir() / "sims" / info.sha256
        if folder.is_dir():
            try:
                files = user_sims.read_package(folder)
                if user_sims.package_hash(files) == info.sha256:
                    return Package(user_sims.check_files(files), folder)
            except (OSError, ValueError) as exc:
                log.warning("cached simulation %s is damaged: %s", info.sha256[:12], exc)
        files = self._api.simulation_package(info.id, info.version)
        if user_sims.package_hash(files) != info.sha256:
            raise ManifestError(["the downloaded package is damaged"])
        manifest = user_sims.check_files(files)
        user_sims.write_package(folder, files)
        return Package(manifest, folder)

    def files(self, sim_id: str) -> dict[str, str]:
        pkg = self.package(sim_id)
        return user_sims.read_package(pkg.folder) if pkg else {}

    # --- changes ------------------------------------------------------------------------------
    def save(self, number: int, files: dict[str, str], passed: int, total: int) -> str:
        """Save files as a new version of own simulation `number`, or as a new one (0); "" on failure."""
        try:
            if number in self._infos:
                info = self._api.update_simulation(number, files, passed, total)
            else:
                info = self._api.create_simulation(files, passed, total)
        except Exception as exc:  # noqa: BLE001
            self._fail(exc)
            return ""
        self.reload()
        self.packageChanged.emit(f"my-{info.id}")
        return f"my-{info.id}"

    @Slot(str, result=str)
    def fork(self, sim_id: str) -> str:
        """Copy a simulation into "My simulations"; the copy's id or ""."""
        files = self.files(sim_id)
        if not files:
            return ""
        info = self._infos.get(own_id(sim_id))
        checks = len(user_sims.check_files(files).checks)
        # built-ins pass their checks (the tests and the build make sure of it)
        passed, total = (info.checks_passed, info.checks_total) if info else (checks, checks)
        return self.save(0, sim_builder.own_copy(files), passed, total)

    @Slot(str, result=bool)
    def remove(self, sim_id: str) -> bool:
        try:
            self._api.delete_simulation(own_id(sim_id))
        except Exception as exc:  # noqa: BLE001
            self._fail(exc)
            return False
        self.reload()
        self.packageChanged.emit(sim_id)
        return True

    @Slot(str, result="QVariantList")
    def versions(self, sim_id: str) -> list[dict]:
        """[{number, date, checksPassed, checksTotal, restoredFrom, current}], newest first."""
        info = self._infos.get(own_id(sim_id))
        if info is None:
            return []
        try:
            rows = self._api.simulation_versions(info.id)
        except Exception as exc:  # noqa: BLE001
            self._fail(exc)
            return []
        return [
            {"number": v.number, "date": v.created_at.timestamp() * 1000, "checksPassed": v.checks_passed,
             "checksTotal": v.checks_total, "restoredFrom": v.restored_from or 0, "current": v.number == info.version}
            for v in rows
        ]

    @Slot(str, int, result=bool)
    def restore(self, sim_id: str, number: int) -> bool:
        try:
            self._api.restore_simulation(own_id(sim_id), number)
        except Exception as exc:  # noqa: BLE001
            self._fail(exc)
            return False
        self.reload()
        self.packageChanged.emit(sim_id)
        return True
