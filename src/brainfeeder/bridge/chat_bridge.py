"""Chat list, messages and streaming generation for QML."""

from __future__ import annotations

import threading
import time
from datetime import datetime

from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from brainfeeder.bridge import log
from brainfeeder.bridge.agent_bridge import AgentBridge
from brainfeeder.bridge.auth_bridge import AuthBridge
from brainfeeder.bridge.library_bridges import MaterialsBridge, SkillsBridge
from brainfeeder.bridge.listmodel import DictListModel
from brainfeeder.providers import ProviderError, make_provider
from brainfeeder.providers.base import RETRYABLE_CODES, Usage
from brainfeeder.bridge.sim_host import SimHost
from brainfeeder.bridge.sim_draft import MAX_AUTO_FIXES, SimDraft
from brainfeeder.bridge.sim_library import SimLibrary, own_id
from brainfeeder.services import ServiceError, blocks, pricing, rich_text, sim_builder
from brainfeeder.services.blocks import Segment
from brainfeeder.services import modes as builtin_modes
from brainfeeder.services.prompt_builder import (
    CHARS_PER_TOKEN,
    CONTEXT_WARN_TOKENS,
    build_system_prompt,
)


MAX_ATTEMPTS = 3
RETRY_DELAYS = (2.0, 5.0)          # seconds before attempt 2 and 3
RATE_LIMIT_DELAYS = (6.0, 15.0)    # free tiers usually reset per minute
UNKNOWN = -1                       # tokens / cost not known (QML can't hold None in an int role)


def _row(m) -> dict:
    """Messages-model row for a saved message."""
    return {
        "messageId": m.id, "siblings": m.siblings,
        "role": m.role, "content": m.content, "streaming": False, "model": m.model or "",
        "durationMs": m.duration_ms or 0,
        "inputTokens": UNKNOWN if m.input_tokens is None else m.input_tokens,
        "outputTokens": UNKNOWN if m.output_tokens is None else m.output_tokens,
        "costUsd": UNKNOWN if m.cost_usd is None else m.cost_usd,
        "blockRefs": [],
    }


def _new_row(role: str, content: str, streaming: bool = False, model: str = "") -> dict:
    return {
        "messageId": 0, "siblings": [],      # 0: not saved (yet)
        "role": role, "content": content, "streaming": streaming, "model": model, "durationMs": 0,
        "inputTokens": UNKNOWN, "outputTokens": UNKNOWN, "costUsd": UNKNOWN,
        # per `bf:` block of a fresh answer: SimHost change / task id (-1: none). Not stored on the server:
        # older answers offer "Apply" instead of "Undo".
        "blockRefs": [],
    }


def fallback_model(model: str, available: list[str]) -> str | None:
    """Lighter sibling to try when `model` is overloaded, e.g. gemini-3.5-flash -> gemini-3.5-flash-lite."""
    if model.endswith("-lite"):
        return None
    candidate = f"{model}-lite"
    return candidate if candidate in available else None


class ChatBridge(QObject):
    chatChanged = Signal()
    generatingChanged = Signal()
    contextChanged = Signal()
    errorOccurred = Signal(str, str)  # code, detail
    statusChanged = Signal()
    usageChanged = Signal()
    answered = Signal(int, str)              # a complete new answer: message id, text
    branchChanged = Signal(int)              # another version is shown from this row on

    _chunk = Signal(str)
    _reset = Signal()                      # discard partial text before a retry
    _status = Signal(str, int, str)        # state ("thinking"|"writing"|"retrying"), attempt, model
    # chat id, text, error code, detail, duration ms, model used, (input tokens, output tokens, cost) or None,
    # the saved MessageInfo or None
    _done = Signal(int, str, str, str, int, str, object, object)

    def __init__(
        self,
        auth_bridge: AuthBridge,
        agent_bridge: AgentBridge,
        skills_bridge: SkillsBridge,
        materials_bridge: MaterialsBridge,
        sim_host: SimHost | None = None,
        sim_library: SimLibrary | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._auth = auth_bridge
        self._api = auth_bridge._backend  # chats live on the server; generation runs on this device
        self._agent = agent_bridge
        self._skills = skills_bridge
        self._materials = materials_bridge
        self._sim = sim_host
        # own simulations and the builder's draft (nothing to show them in without a SimHost)
        self.sim_library = sim_library or SimLibrary(auth_bridge)
        self.sim_draft = SimDraft(self.sim_library, sim_host, self) if sim_host is not None else None
        self.sim_library.packageChanged.connect(self._on_package_changed)
        self._sim_id = ""          # simulation of the open chat (or of the next new chat)
        self._chats = DictListModel(["chatId", "title"], self)
        self._messages = DictListModel(
            ["role", "content", "streaming", "model", "durationMs", "inputTokens", "outputTokens", "costUsd",
             "blockRefs", "messageId", "siblings"], self
        )
        self._replaced: list[dict] = []   # rows hidden while another answer is written; back if it fails
        self._total_tokens, self._total_cost = 0, UNKNOWN   # answers of all branches of the open chat
        self._last_draft = ""      # simulation id of the draft a branch without files has hidden
        self._chat_id = 0
        self._skill_ids: list[int] = []
        self._material_ids: list[int] = []
        self._mode = ""            # built-in mode id of the open chat (or of the next new chat)
        self._generating = False
        self._stop: threading.Event | None = None
        self._run_provider = ""
        self._run_model = ""
        self._state = ""          # "", "thinking", "writing", "retrying"
        self._attempt = 0
        self._active_model = ""   # model currently answering (may be the fallback)
        self._started_at = 0.0

        self._chunk.connect(self._on_chunk)
        self._reset.connect(self._on_reset)
        self._status.connect(self._on_status)
        self._done.connect(self._on_done)
        auth_bridge.userChanged.connect(self.reload)
        skills_bridge.changed.connect(self._prune_selection)
        materials_bridge.changed.connect(self._prune_selection)
        agent_bridge.settingsChanged.connect(self.contextChanged)

    # --- properties --------------------------------------------------------------
    chats = Property(QObject, lambda self: self._chats, constant=True)
    messages = Property(QObject, lambda self: self._messages, constant=True)
    currentChatId = Property(int, lambda self: self._chat_id, notify=chatChanged)
    generating = Property(bool, lambda self: self._generating, notify=generatingChanged)
    state = Property(str, lambda self: self._state, notify=statusChanged)
    attempt = Property(int, lambda self: self._attempt, notify=statusChanged)
    maxAttempts = Property(int, lambda self: MAX_ATTEMPTS, constant=True)
    activeModel = Property(str, lambda self: self._active_model, notify=statusChanged)
    # Epoch ms when the current generation started; QML computes the live elapsed time.
    startedAt = Property(float, lambda self: self._started_at * 1000, notify=statusChanged)
    activeSkillIds = Property("QVariantList", lambda self: list(self._skill_ids), notify=contextChanged)
    activeMaterialIds = Property(
        "QVariantList", lambda self: list(self._material_ids), notify=contextChanged
    )

    chatMode = Property(str, lambda self: self._mode, notify=contextChanged)
    chatSimulation = Property(str, lambda self: self._sim_id, notify=contextChanged)
    # [{modeId, name, description}]: built-in modes in picker order (QML shows translated names)
    modes = Property(
        "QVariantList",
        lambda self: [
            {"modeId": m.id, "name": m.name, "description": m.description} for m in builtin_modes.all_modes()
        ],
        constant=True,
    )

    def _current_title(self) -> str:
        row = self._chats.find("chatId", self._chat_id)
        return self._chats.items[row]["title"] if row >= 0 else ""

    currentTitle = Property(str, _current_title, notify=chatChanged)

    def _context_tokens(self) -> int:
        chars = len(self._agent.config.rules_text)
        if self._sim is not None:
            chars += len(self._sim.prompt_context() or "")
        mode = self._mode_context()
        chars += len(mode[1]) if mode else 0
        chars += len(self._draft_context() or "")
        for sid in self._skill_ids:
            s = self._skills.by_id(sid)
            chars += len(s["content"]) if s else 0
        for mid in self._material_ids:
            m = self._materials.by_id(mid)
            chars += m["charCount"] if m else 0
        return chars // CHARS_PER_TOKEN

    def _mode_context(self) -> tuple[str, str] | None:
        """(name, instructions) of the chat's mode; the builder mode brings its reference along."""
        mode = builtin_modes.get_mode(self._mode)
        if mode is None:
            return None
        if mode.id != sim_builder.MODE_ID:
            return mode.name, mode.body
        local = not self._agent.needsKey(self._agent.config.provider)   # small context: one example
        return mode.name, mode.body + "\n\n" + sim_builder.reference(compact=local)

    def _draft_base(self) -> tuple[dict[str, str], int]:
        """(files, own simulation number) the builder works on: what is open in the panel, else the draft."""
        if self.sim_draft is None:
            return {}, 0
        if self._sim.active and self._sim.simId != self.sim_draft.simId:
            return self.sim_library.files(self._sim.simId), own_id(self._sim.simId)
        return self.sim_draft.files, self.sim_draft._origin

    def _draft_context(self) -> str | None:
        if self._mode != sim_builder.MODE_ID:
            return None
        files, _ = self._draft_base()
        return sim_builder.draft_context(files) if files else None

    def _builder_cost(self) -> float:
        """Rough USD for the next answer in the builder mode; -1 if the price is unknown."""
        if self._mode != sim_builder.MODE_ID:
            return UNKNOWN
        cfg = self._agent.config
        history = sum(len(sim_builder.strip_files(m["content"])) for m in self._messages.items) // CHARS_PER_TOKEN
        output = sim_builder.EDIT_OUTPUT_TOKENS if self._draft_base()[0] else sim_builder.NEW_OUTPUT_TOKENS
        cost = pricing.estimate_cost(
            cfg.provider, cfg.model, Usage(input_tokens=self._context_tokens() + history, output_tokens=output))
        return UNKNOWN if cost is None else cost

    builderCostUsd = Property(float, _builder_cost, notify=contextChanged)

    contextTokens = Property(int, _context_tokens, notify=contextChanged)
    contextWarnTokens = Property(int, lambda self: CONTEXT_WARN_TOKENS, constant=True)

    def _chat_cost(self) -> float:
        """Known cost of the open chat's answers (all branches) in USD; -1 if no answer has a price."""
        return self._total_cost

    def _chat_tokens(self) -> int:
        return self._total_tokens

    def _count_usage(self, tokens: tuple | None) -> None:
        tin, tout, cost = tokens or (0, 0, None)
        self._total_tokens += tin + tout
        if cost is not None:
            self._total_cost = max(self._total_cost, 0) + cost

    chatCostUsd = Property(float, _chat_cost, notify=usageChanged)
    chatTokens = Property(int, _chat_tokens, notify=usageChanged)

    # --- loading ---------------------------------------------------------------------
    def _uid(self) -> int | None:
        return self._auth.user.id if self._auth.user else None

    def _fail(self, exc: Exception) -> None:
        if isinstance(exc, ServiceError):
            self.errorOccurred.emit(exc.code, exc.detail)
        else:
            log.exception("chat operation failed", exc_info=exc)
            self.errorOccurred.emit("unknown", str(exc))

    def _reload_chats(self) -> None:
        uid = self._uid()
        items = []
        if uid is not None:
            try:
                items = [{"chatId": c.id, "title": c.title} for c in self._api.list_chats()]
            except Exception as exc:  # noqa: BLE001
                self._fail(exc)
        self._chats.reset(items)

    @Slot()
    def reload(self) -> None:
        self.stop()
        self._reload_chats()
        self._open(0)

    def _open(self, chat_id: int) -> None:
        uid = self._uid()
        self._chat_id = 0
        self._skill_ids, self._material_ids = [], []
        self._mode = ""
        self._sim_id = self._last_draft = ""
        self._total_tokens, self._total_cost = 0, UNKNOWN
        messages = []
        if uid is not None and chat_id:
            try:
                info = self._api.get_chat(chat_id)
                messages = [_row(m) for m in self._api.get_messages(chat_id)]
                self._chat_id = info.id
                self._skill_ids, self._material_ids = info.skill_ids, info.material_ids
                self._mode = info.mode or ""
                self._sim_id = info.simulation or ""
                self._total_tokens = info.tokens
                self._total_cost = UNKNOWN if info.cost_usd is None else info.cost_usd
            except Exception as exc:  # noqa: BLE001
                self._fail(exc)
        self._messages.reset(messages)
        if self.sim_draft is not None:
            if self._chat_id:
                self.sim_draft.load(uid, self._chat_id, self._sim_id,
                                    [m["content"] for m in messages if m["role"] == "assistant"])
            else:
                self.sim_draft.clear()
            self.sim_draft.auto_fixes = 0
        self._show_simulation(reopen=self._sim_id.startswith("draft"))   # each chat has its own draft
        self.chatChanged.emit()
        self.contextChanged.emit()
        self.usageChanged.emit()

    @Slot()
    def newChat(self) -> None:
        if self._generating:
            return
        self._open(0)

    @Slot(int)
    def selectChat(self, chat_id: int) -> None:
        if self._generating or chat_id == self._chat_id:
            return
        self._open(chat_id)

    @Slot(int)
    def deleteChat(self, chat_id: int) -> None:
        uid = self._uid()
        if uid is None or (self._generating and chat_id == self._chat_id):
            return
        try:
            self._api.delete_chat(chat_id)
        except Exception as exc:  # noqa: BLE001
            self._fail(exc)
        else:
            if self.sim_draft is not None:
                self.sim_draft.forget(uid, chat_id)
        self._reload_chats()
        if chat_id == self._chat_id:
            self._open(0)

    @Slot(int, str)
    def renameChat(self, chat_id: int, title: str) -> None:
        uid = self._uid()
        if uid is None or not title.strip():
            return
        try:
            self._api.rename_chat(chat_id, title)
        except Exception as exc:  # noqa: BLE001
            self._fail(exc)
        self._reload_chats()
        self.chatChanged.emit()

    # --- context selection ------------------------------------------------------------
    def _persist_selection(self) -> None:
        uid = self._uid()
        if uid is None or not self._chat_id:
            return
        try:
            self._api.set_chat_skills(self._chat_id, self._skill_ids)
            self._api.set_chat_materials(self._chat_id, self._material_ids)
        except Exception as exc:  # noqa: BLE001
            self._fail(exc)

    @Slot(int)
    def toggleSkill(self, skill_id: int) -> None:
        ids = self._skill_ids
        ids.remove(skill_id) if skill_id in ids else ids.append(skill_id)
        self._persist_selection()
        self.contextChanged.emit()

    @Slot(int)
    def toggleMaterial(self, material_id: int) -> None:
        ids = self._material_ids
        ids.remove(material_id) if material_id in ids else ids.append(material_id)
        self._persist_selection()
        self.contextChanged.emit()

    @Slot(str)
    def setMode(self, mode_id: str) -> None:
        """Choose the built-in mode of the open chat ("" = none); a new chat gets it on the first message."""
        if mode_id and builtin_modes.get_mode(mode_id) is None:
            return
        self._mode = mode_id
        self._persist_mode()
        self.contextChanged.emit()

    def _persist_mode(self) -> None:
        if self._uid() is None or not self._chat_id:
            return
        try:
            self._api.set_chat_mode(self._chat_id, self._mode or None)
        except Exception as exc:  # noqa: BLE001
            self._fail(exc)

    @Slot(str)
    def setSimulation(self, sim_id: str) -> None:
        """Show a simulation (built-in, own or this chat's draft) next to the chat ("" closes it)."""
        is_draft = self.sim_draft is not None and sim_id == self.sim_draft.simId
        if sim_id and not is_draft and not self.sim_library.has(sim_id):
            return
        self._sim_id = sim_id
        self._persist_simulation()
        self._show_simulation()
        self.contextChanged.emit()

    def _persist_simulation(self) -> None:
        if self._uid() is None or not self._chat_id:
            return
        try:
            self._api.set_chat_simulation(self._chat_id, self._sim_id or None)
        except Exception as exc:  # noqa: BLE001
            self._fail(exc)

    def _show_simulation(self, reopen: bool = False) -> None:
        if self._sim is None:
            return
        if self._sim_id and self._sim_id == self._sim.simId and not reopen:
            return
        is_draft = self._sim_id != "" and self._sim_id == self.sim_draft.simId
        pkg = self.sim_draft.package if is_draft else self.sim_library.package(self._sim_id) if self._sim_id else None
        if pkg is not None:
            old = self._sim.manifest_obj   # an edited, saved or copied model keeps the values the user set
            keep = self._sim.params if old is not None and old.id == pkg.manifest.id else None
            self._sim.open_package(self._sim_id, pkg, keep)
            return
        self._sim.close()
        if not is_draft:         # a broken draft stays chosen: the next answer may repair it
            self._sim_id = ""

    @Slot(str)
    def _on_package_changed(self, sim_id: str) -> None:
        """An own simulation was saved, rolled back or deleted while it is open."""
        if sim_id and sim_id == self._sim_id:
            if self.sim_library.has(sim_id):
                self._show_simulation(reopen=True)
            else:
                self.setSimulation("")

    # --- the simulation builder ----------------------------------------------------------------
    @Slot(result=bool)
    def saveDraft(self) -> bool:
        """Save the draft to "My simulations" and show the saved one instead."""
        uid = self._uid()
        if self.sim_draft is None or uid is None or not self._chat_id:
            return False
        sim_id = self.sim_draft.save()
        if not sim_id:
            return False
        self.setSimulation(sim_id)
        self.sim_draft.forget(uid, self._chat_id)
        self.contextChanged.emit()
        return True

    @Slot(str, bool)
    def fixDraft(self, intro: str, automatic: bool) -> None:
        """Send the draft's errors to the agent. `intro`: the first line in the user's language."""
        draft = self.sim_draft
        if draft is None or self._generating or not draft.problem_list():
            return
        fixes = draft.auto_fixes + 1 if automatic else 0
        if fixes > MAX_AUTO_FIXES:
            return
        if self._mode != sim_builder.MODE_ID:
            self.setMode(sim_builder.MODE_ID)
        self.setSimulation(draft.simId)
        self.send(intro + "\n" + "\n".join(f"- {p}" for p in draft.problem_list()))
        draft.auto_fixes = fixes

    @Slot(str, result=str)
    def modeText(self, mode_id: str) -> str:
        """Instructions of a built-in mode, e.g. to copy it into an own skill."""
        mode = builtin_modes.get_mode(mode_id)
        return mode.body if mode else ""

    @Slot(str, bool, result="QVariantList")
    def answerSegments(self, text: str, streaming: bool) -> list[dict]:
        """Parts of an answer for MessageItem: Markdown text, formulas, diagrams and `bf:` blocks."""
        result = []
        for s in blocks.split(text, streaming) if blocks.has_blocks(text) else [Segment("text", text)]:
            if s.kind == "text":
                result += [Segment(p.kind, p.text).to_dict() for p in rich_text.split(s.text)]
            else:
                result.append(s.to_dict())
        return result

    @Slot()
    def _prune_selection(self) -> None:
        """Drop ids of skills/materials that were deleted."""
        self._skill_ids = [i for i in self._skill_ids if self._skills.by_id(i)]
        self._material_ids = [i for i in self._material_ids if self._materials.by_id(i)]
        self.contextChanged.emit()

    # --- generation -------------------------------------------------------------------
    def _check_ready(self) -> tuple[str, str, str] | None:
        """(provider, model, api key) for a new generation, or None after reporting why not."""
        cfg = self._agent.config
        if not cfg.model:
            self.errorOccurred.emit("no_model", "")
            return None
        api_key = self._agent.api_key(cfg.provider)
        if not api_key:
            self.errorOccurred.emit("no_api_key", self._agent.providerName(cfg.provider))
            return None
        return cfg.provider, cfg.model, api_key

    @Slot(str)
    def send(self, text: str) -> None:
        text = text.strip()
        uid = self._uid()
        if not text or uid is None or self._generating:
            return
        ready = self._check_ready()
        if ready is None:
            return
        try:
            if not self._chat_id:
                self._chat_id = self._api.create_chat().id
                self._persist_selection()
                self._persist_mode()
                self._persist_simulation()
            saved = self._api.add_message(self._chat_id, "user", text)
        except Exception as exc:  # noqa: BLE001
            self._fail(exc)
            return
        self._reload_chats()
        self.chatChanged.emit()
        self._messages.append(_row(saved))
        if self.sim_draft is not None:
            self.sim_draft.auto_fixes = 0
        self._start_generation(uid, *ready)

    # --- branches: other versions of a message ----------------------------------------------------
    def _cut(self, row: int) -> list[dict]:
        """Remove the rows from `row` on; the removed rows."""
        removed = list(self._messages.items[row:])
        for i in range(self._messages.count - 1, row - 1, -1):
            self._messages.remove_row(i)
        return removed

    @Slot(int, str, result=bool)
    def editMessage(self, row: int, text: str) -> bool:
        """Ask a question in other words: a new version next to the old one, with its own answer."""
        text, uid, items = text.strip(), self._uid(), self._messages.items
        if not text or uid is None or self._generating or not 0 <= row < len(items) or items[row]["role"] != "user":
            return False
        ready = self._check_ready()
        if ready is None:
            return False
        # an answer that could not be saved has no id: continue from the last saved message above
        parent = next((m["messageId"] for m in reversed(items[:row]) if m["messageId"]), 0)
        try:
            saved = self._api.add_message(self._chat_id, "user", text, parent_id=parent)
        except Exception as exc:  # noqa: BLE001
            self._fail(exc)
            return False
        self._cut(row)
        self._messages.append(_row(saved))
        self._rebuild_draft()
        self._reload_chats()
        self._start_generation(uid, *ready)
        return True

    @Slot(int)
    def regenerate(self, row: int) -> None:
        """Another answer to the same question; the old one stays in its branch."""
        uid, items = self._uid(), self._messages.items
        if (uid is None or self._generating or not 1 <= row < len(items) or items[row]["role"] != "assistant"
                or items[row - 1]["role"] != "user" or not items[row - 1]["messageId"]):
            return
        ready = self._check_ready()
        if ready is None:
            return
        self._replaced = self._cut(row)
        self._rebuild_draft()
        self._start_generation(uid, *ready)

    @Slot(int, int)
    def selectBranch(self, row: int, message_id: int) -> None:
        """Show another version of the message in `row`, with everything that followed it."""
        if self._generating or not self._chat_id or not 0 <= row < self._messages.count:
            return
        try:
            messages = self._api.select_branch(self._chat_id, message_id)
        except Exception as exc:  # noqa: BLE001
            self._fail(exc)
            return
        self._cut(row)
        for m in messages[row:]:
            self._messages.append(_row(m))
        self._rebuild_draft()
        self.contextChanged.emit()
        self.branchChanged.emit(row)

    def _rebuild_draft(self) -> None:
        """The builder's draft follows the branch: its files come from the answers on screen."""
        draft, uid = self.sim_draft, self._uid()
        if draft is None or uid is None:
            return
        if self._sim_id.startswith("draft"):
            self._last_draft = self._sim_id
        elif self._sim_id or self._mode != sim_builder.MODE_ID:
            return                                 # no draft in this chat, or something else is open
        draft.forget(uid, self._chat_id)
        draft.load(uid, self._chat_id, self._last_draft or "draft",
                   [m["content"] for m in self._messages.items if m["role"] == "assistant"])
        self._sim_id = draft.simId if draft.active else ""
        self._persist_simulation()
        self._show_simulation(reopen=True)
        self.contextChanged.emit()

    @Slot()
    def retry(self) -> None:
        """Run generation again for the last user message that got no answer."""
        uid = self._uid()
        items = self._messages.items
        if uid is None or self._generating or not items or items[-1]["role"] != "user":
            return
        ready = self._check_ready()
        if ready is not None:
            self._start_generation(uid, *ready)

    def _start_generation(self, uid: int, provider_id: str, model: str, api_key: str) -> None:
        question = self._messages.items[-1]["messageId"]   # the answer follows this message
        self._messages.append(_new_row("assistant", "", streaming=True, model=model))
        self._stop = threading.Event()
        self._run_provider, self._run_model = provider_id, model
        self._generating = True
        self._state, self._attempt, self._started_at = "thinking", 1, time.time()
        self._active_model = model
        self.generatingChanged.emit()
        self.statusChanged.emit()

        cfg = self._agent.config
        chat_id, stop, rules, speed = self._chat_id, self._stop, cfg.rules_text, cfg.speed
        mode_ctx = self._mode_context()
        draft_ctx = self._draft_context()
        # the simulation as the user sees it right now (read in the GUI thread)
        sim_ctx = self._sim.prompt_context() if self._sim is not None else None
        if sim_ctx:
            self._sim.mark_sent()
        backup = fallback_model(model, self._agent.modelsFor(provider_id))

        def work() -> None:
            started = time.monotonic()
            parts: list[str] = []
            code, detail = "", ""
            used = model
            usage: Usage | None = None
            saved = None
            try:
                skills_ctx, materials_ctx = self._api.get_context(chat_id)
                system = build_system_prompt(rules, skills_ctx, materials_ctx, mode_ctx, sim_ctx, draft_ctx)
                branch = self._api.get_messages(chat_id)
                end = next((i for i, m in enumerate(branch) if m.id == question), len(branch) - 1)
                history = [
                    {"role": m.role, "content": sim_builder.strip_files(m.content) if m.role == "assistant" else m.content}
                    for m in branch[:end + 1]
                ]
                provider = make_provider(provider_id, api_key)
                for attempt in range(1, MAX_ATTEMPTS + 1):
                    # Last attempt after overload / rate limit: switch to the lighter sibling model
                    if attempt == MAX_ATTEMPTS and backup and code in ("server", "rate_limit"):
                        used = backup
                    if attempt > 1:
                        delays = RATE_LIMIT_DELAYS if code == "rate_limit" else RETRY_DELAYS
                        log.warning("retrying %s/%s after %s: %s (attempt %d)", provider_id, model, code, detail, attempt)
                        self._status.emit("retrying", attempt, used)
                        if parts:
                            parts.clear()
                            self._reset.emit()
                        if stop.wait(delays[attempt - 2]):
                            break
                        self._status.emit("thinking", attempt, used)
                    code, detail = "", ""
                    try:
                        t0 = time.monotonic()
                        provider.last_usage = None
                        for piece in provider.stream(system, history, used, stop, speed):
                            if not parts:
                                log.info("%s/%s first token after %.1fs (speed=%s)", provider_id, used, time.monotonic() - t0, speed)
                                self._status.emit("writing", attempt, used)
                            parts.append(piece)
                            self._chunk.emit(piece)
                        usage = provider.last_usage
                        break
                    except ProviderError as exc:
                        code, detail = exc.code, exc.detail
                        log.warning("%s/%s failed: %s %s", provider_id, used, code, detail)
                        if code not in RETRYABLE_CODES or stop.is_set():
                            break
            except (ProviderError, ServiceError) as exc:
                code, detail = exc.code, exc.detail
            except Exception as exc:  # noqa: BLE001
                log.exception("generation failed")
                code, detail = "unknown", str(exc)
            if stop.is_set():
                code, detail = "", ""  # the user pressed Stop: not an error
            duration = int((time.monotonic() - started) * 1000)
            text = "".join(parts)
            if stop.is_set() or code:
                usage = None  # an interrupted answer has no final token counts
            cost = pricing.estimate_cost(provider_id, used, usage)
            if not code:
                log.info(
                    "%s/%s answered in %.1fs, %d chars, tokens %s, cost %s", provider_id, used, duration / 1000,
                    len(text), f"{usage.input_tokens}->{usage.output_tokens}" if usage else "?",
                    f"${cost:.4f}" if cost is not None else "?",
                )
            if text:  # save on the server from this thread, so the UI never waits for the network
                try:
                    saved = self._api.add_message(
                        chat_id, "assistant", text, provider_id, used, duration,
                        usage.input_tokens if usage else None, usage.output_tokens if usage else None, cost,
                        parent_id=question or None,
                    )
                except ServiceError as exc:
                    log.warning("could not save the answer: %s %s", exc.code, exc.detail)
                    code, detail = code or exc.code, detail or exc.detail
            tokens = (usage.input_tokens, usage.output_tokens, cost) if usage else None
            self._done.emit(chat_id, text, code, detail, duration, used, tokens, saved)

        threading.Thread(target=work, daemon=True).start()

    @Slot(str)
    def _on_chunk(self, piece: str) -> None:
        last = self._messages.count - 1
        if last >= 0 and self._messages.items[last].get("streaming"):
            content = self._messages.items[last]["content"] + piece
            self._messages.update_row(last, content=content)

    @Slot()
    def _on_reset(self) -> None:
        last = self._messages.count - 1
        if last >= 0 and self._messages.items[last].get("streaming"):
            self._messages.update_row(last, content="")

    @Slot(str, int, str)
    def _on_status(self, state: str, attempt: int, model: str) -> None:
        if not self._generating:
            return
        self._state, self._attempt, self._active_model = state, attempt, model
        last = self._messages.count - 1
        if last >= 0 and self._messages.items[last].get("streaming"):
            self._messages.update_row(last, model=model)
        self.statusChanged.emit()

    @Slot(int, str, str, str, int, str, object, object)
    def _on_done(
        self, chat_id: int, text: str, code: str, detail: str, duration_ms: int, used_model: str, tokens, saved
    ) -> None:
        complete = None
        if chat_id == self._chat_id:
            last = self._messages.count - 1
            if last >= 0 and self._messages.items[last].get("streaming"):
                if text:
                    tin, tout, cost = tokens or (UNKNOWN, UNKNOWN, None)
                    finished = not code and not (self._stop is not None and self._stop.is_set())
                    self._count_usage(tokens)
                    self._messages.update_row(
                        last, messageId=saved.id if saved else 0, siblings=saved.siblings if saved else [],
                        content=text, streaming=False, durationMs=duration_ms, model=used_model,
                        inputTokens=tin, outputTokens=tout, costUsd=UNKNOWN if cost is None else cost,
                        blockRefs=self._apply_blocks(text) if finished else [],
                    )
                    if finished and saved:
                        complete = (saved.id, text)
                else:
                    self._messages.remove_row(last)
                    if self._replaced:             # no new answer: the old one is still there
                        for row in self._replaced:
                            self._messages.append(row)
                        self._replaced = []
                        self._rebuild_draft()
            self._replaced = []
            self.usageChanged.emit()
        self._generating = False
        self._stop = None
        self._state, self._attempt = "", 0
        self.generatingChanged.emit()
        self.statusChanged.emit()
        self._reload_chats()
        if complete:
            self.answered.emit(*complete)
        if code:
            self.errorOccurred.emit(code, detail)

    def _apply_blocks(self, text: str) -> list[int]:
        """Apply the tutor's `bf:sim` changes and register `bf:sim-task` tasks of a finished answer.

        Returns one id per block segment (SimHost change / task id, -1 for other blocks)."""
        if self._sim is None or not blocks.has_blocks(text):
            return []
        segments = blocks.split(text)
        self._apply_files(segments)
        if not self._sim.active:
            return []
        refs = []
        for seg in segments:
            if seg.kind != "block":
                continue
            ref = None
            if seg.type == "sim":
                ref = self._sim.apply_agent(seg.data)
            elif seg.type == "sim-task":
                ref = self._sim.add_task(seg.data)
            refs.append(-1 if ref is None else ref)
        return refs

    def _apply_files(self, segments: list[blocks.Segment]) -> None:
        """Files from the simulation builder: update the draft and show it in the panel."""
        if self.sim_draft.apply(self._uid(), self._chat_id, segments, *self._draft_base()) and self.sim_draft.simId:
            self._sim_id = self.sim_draft.simId
            self._persist_simulation()
            self._show_simulation(reopen=True)
            self.contextChanged.emit()

    @Slot()
    def stop(self) -> None:
        if self._stop is not None:
            self._stop.set()

    # --- spending ---------------------------------------------------------------------------
    @Slot(result="QVariantList")
    def monthUsage(self) -> list[dict]:
        """Answers per provider since the 1st of this month (local time), for the Settings page."""
        if self._uid() is None:
            return []
        since = datetime.now().astimezone().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        try:
            rows = self._api.usage_summary(since)
        except Exception as exc:  # noqa: BLE001  (a summary card: no error toast on every visit)
            log.warning("usage summary unavailable: %s", exc)
            return []
        return [
            {
                "provider": r.provider, "name": self._agent.providerName(r.provider), "answers": r.answers,
                "tokens": r.input_tokens + r.output_tokens, "costUsd": r.cost_usd, "unpriced": r.unpriced,
            }
            for r in rows
        ]

    @Slot()
    def openPricesFile(self) -> None:
        """Open %APPDATA%/BrainFeeder/prices.json (created from a template) in the default editor."""
        try:
            path = pricing.ensure_prices_file()
        except OSError as exc:
            self.errorOccurred.emit("unknown", str(exc))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
