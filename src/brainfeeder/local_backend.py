"""Guest mode: the same interface as ApiClient, backed by a local SQLite database.

`Backend` is what the bridges talk to: it forwards every call either to the API server
(ApiClient) or, in guest mode, to LocalApi — the bridges don't know the difference.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from brainfeeder import config
from brainfeeder.api_client import ApiClient
from brainfeeder.db.local import open_local_db
from brainfeeder.db.models import User
from brainfeeder.db.session import session_scope
from brainfeeder.services import agent, chat, materials, skills, user_sims
from brainfeeder.services.agent import AgentConfig
from brainfeeder.services.auth import UserInfo
from brainfeeder.services.chat import ChatInfo, MessageInfo, ProviderUsage
from brainfeeder.services.materials import MaterialInfo
from brainfeeder.services.skills import SkillInfo
from brainfeeder.services.user_sims import SimulationInfo, VersionInfo

GUEST_NICKNAME = "guest"
GUEST_USER_ID = 0  # what the app sees; keeps the guest's API keys apart from server accounts


def guest_db_path() -> Path:
    return config.data_dir() / "guest.db"


class LocalApi:
    """Data calls for the local guest profile (no network)."""

    def __init__(self, path: Path | None = None) -> None:
        open_local_db(path or guest_db_path())
        with session_scope() as s:
            user = s.scalar(select(User).where(User.nickname == GUEST_NICKNAME))
            if user is None:
                user = User(nickname=GUEST_NICKNAME, email="guest@localhost", password_hash=None, auth_provider="guest")
                s.add(user)
                s.flush()
            self._uid = user.id
        self.token: str | None = None
        self.on_unauthorized = None

    @property
    def user(self) -> UserInfo:
        return UserInfo(GUEST_USER_ID, GUEST_NICKNAME, "", False, False)

    # --- agent -------------------------------------------------------------------------------
    def get_agent(self) -> AgentConfig:
        return agent.get_settings(self._uid)

    def save_agent(self, provider: str, model: str, rules_text: str) -> AgentConfig:
        return agent.save_settings(self._uid, provider, model, rules_text)

    def set_speed(self, speed: str) -> AgentConfig:
        return agent.set_speed(self._uid, speed)

    # --- skills ------------------------------------------------------------------------------
    def list_skills(self) -> list[SkillInfo]:
        return skills.list_skills(self._uid)

    def create_skill(self, name: str, description: str, content: str) -> SkillInfo:
        return skills.create_skill(self._uid, name, description, content)

    def import_skill(self, filename: str, content: str, folder: str = "") -> SkillInfo:
        return skills.import_skill_text(self._uid, filename, content, folder)

    def update_skill(self, skill_id: int, name: str, description: str, content: str) -> SkillInfo:
        return skills.update_skill(self._uid, skill_id, name, description, content)

    def delete_skill(self, skill_id: int) -> None:
        skills.delete_skill(self._uid, skill_id)

    # --- materials ---------------------------------------------------------------------------
    def list_materials(self) -> list[MaterialInfo]:
        return materials.list_materials(self._uid)

    def upload_material(self, path: str | Path) -> MaterialInfo:
        return materials.add_material(self._uid, path)

    def material_text(self, material_id: int) -> str:
        return materials.get_text(self._uid, material_id)

    def delete_material(self, material_id: int) -> None:
        materials.delete_material(self._uid, material_id)

    # --- own simulations ---------------------------------------------------------------------
    def list_simulations(self) -> list[SimulationInfo]:
        return user_sims.list_simulations(self._uid)

    def create_simulation(self, files: dict[str, str], checks_passed: int = 0, checks_total: int = 0) -> SimulationInfo:
        return user_sims.create_simulation(self._uid, files, checks_passed, checks_total)

    def update_simulation(self, sim_id: int, files: dict[str, str], checks_passed: int = 0,
                          checks_total: int = 0) -> SimulationInfo:
        return user_sims.update_simulation(self._uid, sim_id, files, checks_passed, checks_total)

    def simulation_package(self, sim_id: int, version: int | None = None) -> dict[str, str]:
        return user_sims.get_package(self._uid, sim_id, version)

    def simulation_versions(self, sim_id: int) -> list[VersionInfo]:
        return user_sims.list_versions(self._uid, sim_id)

    def restore_simulation(self, sim_id: int, version: int) -> SimulationInfo:
        return user_sims.restore_version(self._uid, sim_id, version)

    def delete_simulation(self, sim_id: int) -> None:
        user_sims.delete_simulation(self._uid, sim_id)

    # --- chats -------------------------------------------------------------------------------
    def list_chats(self) -> list[ChatInfo]:
        return chat.list_chats(self._uid)

    def create_chat(self) -> ChatInfo:
        return chat.create_chat(self._uid)

    def get_chat(self, chat_id: int) -> ChatInfo:
        return chat.get_chat(self._uid, chat_id)

    def rename_chat(self, chat_id: int, title: str) -> ChatInfo:
        chat.rename_chat(self._uid, chat_id, title)
        return chat.get_chat(self._uid, chat_id)

    def delete_chat(self, chat_id: int) -> None:
        chat.delete_chat(self._uid, chat_id)

    def get_messages(self, chat_id: int) -> list[MessageInfo]:
        return chat.get_messages(self._uid, chat_id)

    def add_message(self, chat_id: int, role: str, content: str,
                    provider: str | None = None, model: str | None = None, duration_ms: int | None = None,
                    input_tokens: int | None = None, output_tokens: int | None = None,
                    cost_usd: float | None = None, parent_id: int | None = None) -> MessageInfo:
        return chat.add_message(
            self._uid, chat_id, role, content, provider, model, duration_ms, input_tokens, output_tokens, cost_usd,
            parent_id,
        )

    def select_branch(self, chat_id: int, message_id: int) -> list[MessageInfo]:
        return chat.select_branch(self._uid, chat_id, message_id)

    def usage_summary(self, since: datetime) -> list[ProviderUsage]:
        return chat.usage_summary(self._uid, since)

    def set_chat_skills(self, chat_id: int, ids: list[int]) -> ChatInfo:
        chat.set_chat_skills(self._uid, chat_id, ids)
        return chat.get_chat(self._uid, chat_id)

    def set_chat_materials(self, chat_id: int, ids: list[int]) -> ChatInfo:
        chat.set_chat_materials(self._uid, chat_id, ids)
        return chat.get_chat(self._uid, chat_id)

    def set_chat_mode(self, chat_id: int, mode: str | None) -> ChatInfo:
        chat.set_chat_mode(self._uid, chat_id, mode)
        return chat.get_chat(self._uid, chat_id)

    def set_chat_simulation(self, chat_id: int, sim_id: str | None) -> ChatInfo:
        chat.set_chat_simulation(self._uid, chat_id, sim_id)
        return chat.get_chat(self._uid, chat_id)

    def get_context(self, chat_id: int) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
        return chat.get_context(self._uid, chat_id)


class Backend:
    """Forwards data calls to the server (ApiClient) or, in guest mode, to LocalApi."""

    def __init__(self, remote: ApiClient) -> None:
        object.__setattr__(self, "remote", remote)
        object.__setattr__(self, "local", None)

    @property
    def is_local(self) -> bool:
        return self.local is not None

    def use_local(self, local: LocalApi) -> None:
        object.__setattr__(self, "local", local)

    def use_remote(self) -> None:
        object.__setattr__(self, "local", None)

    def __getattr__(self, name: str):
        target = self.local if self.local is not None else self.remote
        return getattr(target, name)

    def __setattr__(self, name: str, value) -> None:
        setattr(self.local if self.local is not None else self.remote, name, value)
