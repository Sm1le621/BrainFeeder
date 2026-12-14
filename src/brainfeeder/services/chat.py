"""Chats and messages persistence."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import func, select

from brainfeeder.db.models import Chat, Material, Message, Skill
from brainfeeder.db.session import session_scope
from brainfeeder.services import ServiceError

TITLE_LEN = 60
MODE_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
SIM_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")


@dataclass(frozen=True)
class ChatInfo:
    id: int
    title: str
    skill_ids: list[int] = field(default_factory=list)
    material_ids: list[int] = field(default_factory=list)
    mode: str | None = None
    simulation: str | None = None


@dataclass(frozen=True)
class MessageInfo:
    id: int
    role: str
    content: str
    model: str | None = None
    duration_ms: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd: float | None = None


@dataclass(frozen=True)
class ProviderUsage:
    """Answers of one provider since a date: tokens and the known part of the cost."""

    provider: str
    answers: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    unpriced: int  # answers without a known price (not included in cost_usd)


def _message(m: Message) -> MessageInfo:
    return MessageInfo(
        m.id, m.role, m.content, m.model, m.duration_ms, m.input_tokens, m.output_tokens, m.cost_usd
    )


def _info(chat: Chat) -> ChatInfo:
    return ChatInfo(
        chat.id,
        chat.title,
        [s.id for s in chat.skills],
        [m.id for m in chat.materials],
        chat.mode,
        chat.simulation,
    )


def _own_chat(s, user_id: int, chat_id: int) -> Chat:
    chat = s.get(Chat, chat_id)
    if chat is None or chat.user_id != user_id:
        raise ServiceError("not_found")
    return chat


def make_title(text: str) -> str:
    line = " ".join(text.split())
    return line if len(line) <= TITLE_LEN else line[: TITLE_LEN - 1].rstrip() + "…"


def create_chat(user_id: int) -> ChatInfo:
    with session_scope() as s:
        chat = Chat(user_id=user_id, title="")
        s.add(chat)
        s.flush()
        return _info(chat)


def list_chats(user_id: int) -> list[ChatInfo]:
    with session_scope() as s:
        rows = s.scalars(
            select(Chat).where(Chat.user_id == user_id).order_by(Chat.updated_at.desc(), Chat.id.desc())
        )
        return [_info(c) for c in rows]


def get_chat(user_id: int, chat_id: int) -> ChatInfo:
    with session_scope() as s:
        return _info(_own_chat(s, user_id, chat_id))


def rename_chat(user_id: int, chat_id: int, title: str) -> None:
    with session_scope() as s:
        _own_chat(s, user_id, chat_id).title = title.strip()[:255]


def delete_chat(user_id: int, chat_id: int) -> None:
    with session_scope() as s:
        s.delete(_own_chat(s, user_id, chat_id))


def get_messages(user_id: int, chat_id: int) -> list[MessageInfo]:
    with session_scope() as s:
        chat = _own_chat(s, user_id, chat_id)
        return [_message(m) for m in chat.messages]


def add_message(
    user_id: int,
    chat_id: int,
    role: str,
    content: str,
    provider: str | None = None,
    model: str | None = None,
    duration_ms: int | None = None,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    cost_usd: float | None = None,
) -> MessageInfo:
    with session_scope() as s:
        chat = _own_chat(s, user_id, chat_id)
        msg = Message(
            chat_id=chat.id, role=role, content=content, provider=provider, model=model,
            duration_ms=duration_ms, input_tokens=input_tokens, output_tokens=output_tokens, cost_usd=cost_usd,
        )
        s.add(msg)
        if role == "user" and not chat.title:
            chat.title = make_title(content)
        chat.updated_at = func.now()
        s.flush()
        return _message(msg)


def set_chat_mode(user_id: int, chat_id: int, mode: str | None) -> None:
    """Built-in agent mode of the chat (an id from modes/); None or "" for no mode."""
    if mode and not MODE_RE.fullmatch(mode):
        raise ServiceError("bad_input", "mode")
    with session_scope() as s:
        _own_chat(s, user_id, chat_id).mode = mode or None


def set_chat_simulation(user_id: int, chat_id: int, sim_id: str | None) -> None:
    """Simulation shown next to the chat (a built-in id); None or "" to close it."""
    if sim_id and not SIM_RE.fullmatch(sim_id):
        raise ServiceError("bad_input", "simulation")
    with session_scope() as s:
        _own_chat(s, user_id, chat_id).simulation = sim_id or None


def set_chat_skills(user_id: int, chat_id: int, skill_ids: list[int]) -> None:
    with session_scope() as s:
        chat = _own_chat(s, user_id, chat_id)
        ids = set(skill_ids)
        chat.skills = list(
            s.scalars(select(Skill).where(Skill.user_id == user_id, Skill.id.in_(ids)))
        ) if ids else []


def set_chat_materials(user_id: int, chat_id: int, material_ids: list[int]) -> None:
    with session_scope() as s:
        chat = _own_chat(s, user_id, chat_id)
        ids = set(material_ids)
        chat.materials = list(
            s.scalars(select(Material).where(Material.user_id == user_id, Material.id.in_(ids)))
        ) if ids else []


def get_context(user_id: int, chat_id: int) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """Return (skills as (name, content), materials as (filename, text)) attached to a chat."""
    with session_scope() as s:
        chat = _own_chat(s, user_id, chat_id)
        skills = [(sk.name, sk.content) for sk in chat.skills]
        materials = [(m.filename, m.text_content) for m in chat.materials]
        return skills, materials


def usage_summary(user_id: int, since: datetime) -> list[ProviderUsage]:
    """Assistant answers per provider since `since`, most expensive first."""
    # UTC: SQLite (guest mode) stores CURRENT_TIMESTAMP in UTC and drops the timezone on compare
    since = (since if since.tzinfo else since.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
    with session_scope() as s:
        rows = s.execute(
            select(
                Message.provider,
                func.count(Message.id),
                func.coalesce(func.sum(Message.input_tokens), 0),
                func.coalesce(func.sum(Message.output_tokens), 0),
                func.coalesce(func.sum(Message.cost_usd), 0.0),
                func.count(Message.id) - func.count(Message.cost_usd),
            )
            .join(Chat, Chat.id == Message.chat_id)
            .where(
                Chat.user_id == user_id,
                Message.role == "assistant",
                Message.provider.is_not(None),
                Message.created_at >= since,
            )
            .group_by(Message.provider)
        ).all()
    result = [
        ProviderUsage(provider, int(n), int(tin), int(tout), float(cost), int(unpriced))
        for provider, n, tin, tout, cost, unpriced in rows
    ]
    return sorted(result, key=lambda u: (-u.cost_usd, -u.answers, u.provider))
