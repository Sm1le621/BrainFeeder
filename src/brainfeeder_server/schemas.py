"""Request / response models."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from brainfeeder.services.agent import AgentConfig
from brainfeeder.services.auth import UserInfo


# --- auth ----------------------------------------------------------------------------------------
class UserOut(BaseModel):
    id: int
    nickname: str
    email: str
    google_linked: bool
    has_password: bool

    @classmethod
    def of(cls, u: UserInfo) -> UserOut:
        return cls(id=u.id, nickname=u.nickname, email=u.email, google_linked=u.google_linked, has_password=u.has_password)


class SessionOut(BaseModel):
    token: str
    user: UserOut


class RegisterIn(BaseModel):
    nickname: str = Field(max_length=64)
    email: str = Field(max_length=255)
    password: str = Field(max_length=256)


class LoginIn(BaseModel):
    login: str = Field(max_length=255)
    password: str = Field(max_length=256)


class GoogleCodeIn(BaseModel):
    """Authorization code obtained by the desktop app (loopback redirect + PKCE)."""
    code: str = Field(max_length=2048)
    code_verifier: str = Field(min_length=43, max_length=128)
    redirect_uri: str = Field(pattern=r"^http://127\.0\.0\.1:\d{1,5}/?$")


class DeleteAccountIn(BaseModel):
    confirm_nickname: str


class ServerConfigOut(BaseModel):
    version: str
    google_client_id: str | None


# --- agent ---------------------------------------------------------------------------------------
class AgentOut(BaseModel):
    provider: str
    model: str
    rules_text: str
    speed: str

    @classmethod
    def of(cls, c: AgentConfig) -> AgentOut:
        return cls(provider=c.provider, model=c.model, rules_text=c.rules_text, speed=c.speed)


class AgentIn(BaseModel):
    provider: str = Field(max_length=32)
    model: str = Field(max_length=128)
    rules_text: str = Field(max_length=100_000)


class SpeedIn(BaseModel):
    speed: Literal["fast", "balanced", "deep"]


# --- skills --------------------------------------------------------------------------------------
class SkillOut(BaseModel):
    id: int
    name: str
    description: str
    content: str


class SkillIn(BaseModel):
    name: str = Field(default="", max_length=128)
    description: str = Field(default="", max_length=2000)
    content: str = Field(max_length=500_000)


class SkillImportIn(BaseModel):
    filename: str = Field(max_length=255)
    folder: str = Field(default="", max_length=255)
    content: str = Field(max_length=500_000)


# --- materials -----------------------------------------------------------------------------------
class MaterialOut(BaseModel):
    id: int
    filename: str
    mime: str
    char_count: int
    preview: str


class MaterialTextOut(BaseModel):
    id: int
    text: str


# --- simulations ---------------------------------------------------------------------------------
class SimulationIn(BaseModel):
    files: dict[str, str] = Field(max_length=100)   # path -> text; limits: services/user_sims.py
    checks_passed: int = Field(default=0, ge=0, le=1000)
    checks_total: int = Field(default=0, ge=0, le=1000)


class SimulationOut(BaseModel):
    id: int
    package_id: str
    name: dict[str, str]
    description: dict[str, str]
    subject: str
    version: int
    sha256: str
    checks_passed: int
    checks_total: int
    updated_at: datetime


class SimulationPackageOut(BaseModel):
    files: dict[str, str]


class SimulationVersionOut(BaseModel):
    number: int
    sha256: str
    checks_passed: int
    checks_total: int
    created_at: datetime
    restored_from: int | None = None


# --- chats ---------------------------------------------------------------------------------------
class ChatOut(BaseModel):
    id: int
    title: str
    skill_ids: list[int]
    material_ids: list[int]
    mode: str | None = None
    simulation: str | None = None
    tokens: int = 0                  # answers of all branches; only in GET /chats/{id}
    cost_usd: float | None = None


class ActiveLeafIn(BaseModel):
    message_id: int


class ChatSimulationIn(BaseModel):
    simulation: str | None = Field(default=None, max_length=64, pattern=r"^[a-z0-9][a-z0-9-]*$")


class ChatModeIn(BaseModel):
    mode: str | None = Field(default=None, max_length=32, pattern=r"^[a-z0-9][a-z0-9-]*$")


class ChatRenameIn(BaseModel):
    title: str = Field(min_length=1, max_length=255)


class IdsIn(BaseModel):
    ids: list[int] = Field(max_length=500)


class MessageOut(BaseModel):
    id: int
    role: str
    content: str
    model: str | None = None
    duration_ms: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd: float | None = None
    siblings: list[int] = []         # ids of all versions of this message, itself included


class MessageIn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2_000_000)
    provider: str | None = Field(default=None, max_length=32)
    model: str | None = Field(default=None, max_length=128)
    duration_ms: int | None = Field(default=None, ge=0)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    cost_usd: float | None = Field(default=None, ge=0)
    parent_id: int | None = Field(default=None, ge=0)   # None: after the last message on screen; 0: a new first one


class ContextSkill(BaseModel):
    name: str
    content: str


class ContextMaterial(BaseModel):
    filename: str
    text: str


class ChatContextOut(BaseModel):
    skills: list[ContextSkill]
    materials: list[ContextMaterial]


# --- usage ---------------------------------------------------------------------------------------
class ProviderUsageOut(BaseModel):
    provider: str
    answers: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    unpriced: int
