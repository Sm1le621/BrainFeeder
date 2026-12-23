"""Chats, messages and the context (skills + materials) the client sends to the model."""

from __future__ import annotations

from fastapi import APIRouter

from brainfeeder.services import chat
from brainfeeder_server.deps import CurrentUser
from brainfeeder_server.schemas import (
    ActiveLeafIn,
    ChatContextOut,
    ChatModeIn,
    ChatOut,
    ChatRenameIn,
    ChatSimulationIn,
    ContextMaterial,
    ContextSkill,
    IdsIn,
    MessageIn,
    MessageOut,
)

router = APIRouter(prefix="/chats", tags=["chats"])


def _chat(c: chat.ChatInfo) -> ChatOut:
    return ChatOut(id=c.id, title=c.title, skill_ids=c.skill_ids, material_ids=c.material_ids, mode=c.mode,
                   simulation=c.simulation, tokens=c.tokens, cost_usd=c.cost_usd)


def _message(m: chat.MessageInfo) -> MessageOut:
    return MessageOut(
        id=m.id, role=m.role, content=m.content, model=m.model, duration_ms=m.duration_ms,
        input_tokens=m.input_tokens, output_tokens=m.output_tokens, cost_usd=m.cost_usd, siblings=m.siblings,
    )


@router.get("", response_model=list[ChatOut])
def list_chats(user: CurrentUser) -> list[ChatOut]:
    return [_chat(c) for c in chat.list_chats(user.id)]


@router.post("", response_model=ChatOut, status_code=201)
def create_chat(user: CurrentUser) -> ChatOut:
    return _chat(chat.create_chat(user.id))


@router.get("/{chat_id}", response_model=ChatOut)
def get_chat(chat_id: int, user: CurrentUser) -> ChatOut:
    return _chat(chat.get_chat(user.id, chat_id))


@router.patch("/{chat_id}", response_model=ChatOut)
def rename_chat(chat_id: int, body: ChatRenameIn, user: CurrentUser) -> ChatOut:
    chat.rename_chat(user.id, chat_id, body.title)
    return _chat(chat.get_chat(user.id, chat_id))


@router.delete("/{chat_id}", status_code=204)
def delete_chat(chat_id: int, user: CurrentUser) -> None:
    chat.delete_chat(user.id, chat_id)


@router.get("/{chat_id}/messages", response_model=list[MessageOut])
def get_messages(chat_id: int, user: CurrentUser) -> list[MessageOut]:
    return [_message(m) for m in chat.get_messages(user.id, chat_id)]


@router.post("/{chat_id}/messages", response_model=MessageOut, status_code=201)
def add_message(chat_id: int, body: MessageIn, user: CurrentUser) -> MessageOut:
    return _message(chat.add_message(
        user.id, chat_id, body.role, body.content, body.provider, body.model, body.duration_ms,
        body.input_tokens, body.output_tokens, body.cost_usd, body.parent_id,
    ))


@router.put("/{chat_id}/active-leaf", response_model=list[MessageOut])
def select_branch(chat_id: int, body: ActiveLeafIn, user: CurrentUser) -> list[MessageOut]:
    return [_message(m) for m in chat.select_branch(user.id, chat_id, body.message_id)]


@router.put("/{chat_id}/skills", response_model=ChatOut)
def set_skills(chat_id: int, body: IdsIn, user: CurrentUser) -> ChatOut:
    chat.set_chat_skills(user.id, chat_id, body.ids)
    return _chat(chat.get_chat(user.id, chat_id))


@router.put("/{chat_id}/materials", response_model=ChatOut)
def set_materials(chat_id: int, body: IdsIn, user: CurrentUser) -> ChatOut:
    chat.set_chat_materials(user.id, chat_id, body.ids)
    return _chat(chat.get_chat(user.id, chat_id))


@router.put("/{chat_id}/mode", response_model=ChatOut)
def set_mode(chat_id: int, body: ChatModeIn, user: CurrentUser) -> ChatOut:
    chat.set_chat_mode(user.id, chat_id, body.mode)
    return _chat(chat.get_chat(user.id, chat_id))


@router.put("/{chat_id}/simulation", response_model=ChatOut)
def set_simulation(chat_id: int, body: ChatSimulationIn, user: CurrentUser) -> ChatOut:
    chat.set_chat_simulation(user.id, chat_id, body.simulation)
    return _chat(chat.get_chat(user.id, chat_id))


@router.get("/{chat_id}/context", response_model=ChatContextOut)
def get_context(chat_id: int, user: CurrentUser) -> ChatContextOut:
    skills_ctx, materials_ctx = chat.get_context(user.id, chat_id)
    return ChatContextOut(
        skills=[ContextSkill(name=n, content=c) for n, c in skills_ctx],
        materials=[ContextMaterial(filename=f, text=t) for f, t in materials_ctx],
    )
