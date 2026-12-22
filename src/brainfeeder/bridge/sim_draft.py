"""The draft of the simulation builder: files from the agent's answers, their errors and checks.

A draft belongs to a chat and lives on this device (%APPDATA%/BrainFeeder/sims/drafts/) until it is
saved to "My simulations". The chat stores its id: "draft", or "draft-<n>" for a new version of own
simulation n. On another device the draft is rebuilt from the answers in the chat history.
"""

from __future__ import annotations

import json
import re
import shutil
from collections.abc import Iterable
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from brainfeeder import config
from brainfeeder.bridge import log
from brainfeeder.bridge.auth_bridge import AuthBridge
from brainfeeder.bridge.sim_checks import CheckRunner
from brainfeeder.bridge.sim_host import SimHost
from brainfeeder.bridge.sim_library import SimLibrary
from brainfeeder.services import blocks, sim_builder, user_sims
from brainfeeder.services.blocks import Segment
from brainfeeder.services.simulations import ManifestError, Package

DRAFT_RE = re.compile(r"^draft(?:-(\d{1,18}))?$")
AUTO_FIX_KEY = "builder/auto_fix"
MAX_AUTO_FIXES = 2
MAX_PROBLEMS = 12


class SimDraft(QObject):
    changed = Signal()
    autoFixRequested = Signal()    # checks failed after a fresh answer and automatic fixing is on

    def __init__(self, library: SimLibrary, sim_host: SimHost, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._library = library
        self._sim = sim_host
        self._key = ""                         # "<user>-<chat>"
        self._files: dict[str, str] = {}
        self._origin = 0                       # own simulation this draft is a new version of
        self._package: Package | None = None   # None: the files don't make a valid package
        self._file_problems: list[str] = []
        self._page_problems: list[str] = []
        self._passed = self._total = 0
        self._runner: CheckRunner | None = None
        self._fresh = False                    # from an answer given just now, not reopened
        self.auto_fixes = 0
        sim_host.changed.connect(self.changed)

    # --- properties ------------------------------------------------------------------------
    active = Property(bool, lambda self: bool(self._files), notify=changed)
    simId = Property(str, lambda self: self.sim_id if self._files else "", notify=changed)
    valid = Property(bool, lambda self: self._package is not None, notify=changed)
    shown = Property(bool, lambda self: bool(self._files) and self._sim.simId == self.sim_id, notify=changed)
    checking = Property(bool, lambda self: self._runner is not None, notify=changed)
    checksPassed = Property(int, lambda self: self._passed, notify=changed)
    checksTotal = Property(int, lambda self: self._total, notify=changed)
    problems = Property("QVariantList", lambda self: self.problem_list(), notify=changed)
    isUpdate = Property(bool, lambda self: self._library.has(f"my-{self._origin}"), notify=changed)
    name = Property("QVariantMap", lambda self: self._package.manifest.name if self._package else {}, notify=changed)

    def _get_auto(self) -> bool:
        return AuthBridge._settings().value(AUTO_FIX_KEY, False, type=bool)

    def _set_auto(self, on: bool) -> None:
        AuthBridge._settings().setValue(AUTO_FIX_KEY, bool(on))
        self.changed.emit()

    autoFix = Property(bool, _get_auto, _set_auto, notify=changed)

    @property
    def sim_id(self) -> str:
        return f"draft-{self._origin}" if self._origin else "draft"

    @property
    def files(self) -> dict[str, str]:
        return dict(self._files)

    @property
    def package(self) -> Package | None:
        return self._package

    def problem_list(self) -> list[str]:
        live = self._sim.errors if self._files and self._sim.simId == self.sim_id else []
        return list(dict.fromkeys([*self._file_problems, *self._page_problems, *live]))[:MAX_PROBLEMS]

    # --- files on this device -------------------------------------------------------------------
    @staticmethod
    def _root() -> Path:
        return config.data_dir() / "sims" / "drafts"

    def _store(self) -> None:
        try:
            user_sims.write_package(self._root() / self._key, self._files)
            (self._root() / f"{self._key}.json").write_text(json.dumps({"origin": self._origin}), encoding="utf-8")
        except OSError as exc:
            log.warning("could not store the simulation draft: %s", exc)
            self._file_problems.append(f"could not write the draft: {exc}")

    def forget(self, user_id: int, chat_id: int) -> None:
        """Delete the stored draft of a chat."""
        key = f"{user_id}-{chat_id}"
        shutil.rmtree(self._root() / key, ignore_errors=True)
        (self._root() / f"{key}.json").unlink(missing_ok=True)
        if key == self._key:
            self.clear()

    def clear(self) -> None:
        self._stop_checks()
        self._key, self._files, self._origin, self._package = "", {}, 0, None
        self._file_problems, self._page_problems = [], []
        self._passed = self._total = 0
        self._fresh = False
        self.changed.emit()

    # --- opening a chat -------------------------------------------------------------------------
    def load(self, user_id: int, chat_id: int, sim_id: str, answers: Iterable[str]) -> None:
        """The draft of an opened chat: from this device, else (sim_id is a draft) from its answers."""
        self.clear()
        answers = [a for a in answers if sim_builder.has_files(a)]
        m = DRAFT_RE.match(sim_id)
        if not answers:
            return
        self._key = f"{user_id}-{chat_id}"
        folder = self._root() / self._key
        if folder.is_dir():
            try:
                self._files = user_sims.read_package(folder)
                meta = json.loads((self._root() / f"{self._key}.json").read_text(encoding="utf-8"))
                self._origin = int(meta["origin"])
            except (OSError, ValueError, KeyError, TypeError) as exc:
                log.warning("simulation draft %s is damaged: %s", self._key, exc)
                self._files = {}
        if not self._files and m:
            self._origin = int(m[1] or 0)
            files = self._library.files(f"my-{self._origin}") if self._origin else {}
            for text in answers:
                result = sim_builder.apply_blocks(files, blocks.split(text))
                files = result[0] if result else files
            self._files = files
            if files:
                self._store()
        if self._files:
            self._validate()
        self.changed.emit()

    # --- a new answer -----------------------------------------------------------------------------
    def apply(self, user_id: int, chat_id: int, segments: list[Segment], base: dict[str, str], origin: int) -> bool:
        """Apply the file blocks of an answer to `base`; False if it has none."""
        result = sim_builder.apply_blocks(base, segments)
        if result is None:
            return False
        files, problems = result
        if origin and sim_builder.manifest_id(files) != sim_builder.manifest_id(base):
            origin = 0                                   # a different simulation, not a new version
        self._stop_checks()
        self._key = f"{user_id}-{chat_id}"
        self._files, self._origin, self._file_problems = files, origin, problems
        self._page_problems, self._passed, self._total = [], 0, 0
        self._fresh = True
        if files:
            self._store()
        self._validate()
        self.changed.emit()
        return True

    def _validate(self) -> None:
        """Turn the files into a package and start its checks."""
        try:
            manifest = user_sims.check_files(self._files)
        except ManifestError as exc:
            self._package = None
            self._file_problems += exc.problems
            self._finished()
            return
        self._package = Package(manifest, self._root() / self._key)
        self._total = len(manifest.checks)
        if not manifest.checks:
            self._file_problems.append("manifest.json: no checks; add reference values that prove the model is right")
        self._runner = CheckRunner(self._package, theme=self._sim._theme, lang=self._sim._lang, parent=self)
        self._runner.finished.connect(self._on_checked)
        self._runner.start()

    def _stop_checks(self) -> None:
        if self._runner is not None:
            runner, self._runner = self._runner, None
            runner.cancel()
            runner.deleteLater()

    @Slot()
    def _on_checked(self) -> None:
        runner, self._runner = self._runner, None
        if runner is None:
            return
        failed = {r.check for r in runner.results if not r.ok}
        measured = {r.check for r in runner.results}
        self._passed = len(measured - failed)
        self._page_problems = list(runner.errors) + [
            f"check {r.check + 1} of {self._total} failed: {r.output} = "
            f"{f'{r.actual:.6g}' if isinstance(r.actual, float) else 'nothing' if r.actual is None else r.actual}, expected {r.expected:g} ± {r.tolerance:g}"
            for r in runner.results if not r.ok
        ]
        runner.deleteLater()
        log.info("simulation draft checked: %d/%d, %d problems", self._passed, self._total, len(self.problem_list()))
        self.changed.emit()
        self._finished()

    def _finished(self) -> None:
        if self._fresh and self.autoFix and self.problem_list() and self.auto_fixes < MAX_AUTO_FIXES:
            QTimer.singleShot(0, self, self.autoFixRequested.emit)

    # --- saving -----------------------------------------------------------------------------------
    def save(self) -> str:
        """Save to "My simulations" (a new version, or a new simulation); its id or ""."""
        if self._package is None or self._runner is not None:
            return ""
        return self._library.save(self._origin, self._files, self._passed, self._total)
