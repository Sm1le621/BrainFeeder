"""Chats and messages persistence."""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import func, select

from brainfeeder.db.models import Chat, Material, Message, Skill
from brainfeeder.db.session import session_scope
from brainfeeder.services import ServiceError

TITLE_LEN = 60


@dataclass(frozen=True)
class ChatInfo:
    id: int
    title: str
    skill_ids: list[int] = field(default_factory=list)
    material_ids: list[int] = field(default_factory=list)


@dataclass(frozen=True)
class MessageInfo:
    id: int
    role: str
    content: str
    model: str | None = None
    duration_ms: int | None = None


def _info(chat: Chat) -> ChatInfo:
    return ChatInfo(
        chat.id,
        chat.title,
        [s.id for s in chat.skills],
        [m.id for m in chat.materials],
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
        return [MessageInfo(m.id, m.role, m.content, m.model, m.duration_ms) for m in chat.messages]


def add_message(
    user_id: int,
    chat_id: int,
    role: str,
    content: str,
    provider: str | None = None,
    model: str | None = None,
    duration_ms: int | None = None,
) -> MessageInfo:
    with session_scope() as s:
        chat = _own_chat(s, user_id, chat_id)
        msg = Message(
            chat_id=chat.id, role=role, content=content, provider=provider, model=model,
            duration_ms=duration_ms,
        )
        s.add(msg)
        if role == "user" and not chat.title:
            chat.title = make_title(content)
        chat.updated_at = func.now()
        s.flush()
        return MessageInfo(msg.id, msg.role, msg.content, msg.model, msg.duration_ms)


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
