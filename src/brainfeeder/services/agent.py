"""Per-user agent settings: provider, model, rules."""

from __future__ import annotations

from dataclasses import dataclass

from brainfeeder.db.models import AgentSettings
from brainfeeder.db.session import session_scope

DEFAULT_PROVIDER = "anthropic"
DEFAULT_MODEL = "claude-opus-5-5"


@dataclass
class AgentConfig:
    provider: str
    model: str
    rules_text: str


def get_settings(user_id: int) -> AgentConfig:
    with session_scope() as s:
        row = s.get(AgentSettings, user_id)
        if row is None:
            row = AgentSettings(
                user_id=user_id, provider=DEFAULT_PROVIDER, model=DEFAULT_MODEL, rules_text=""
            )
            s.add(row)
            s.flush()
        return AgentConfig(row.provider, row.model, row.rules_text)


def save_settings(user_id: int, provider: str, model: str, rules_text: str) -> AgentConfig:
    with session_scope() as s:
        row = s.get(AgentSettings, user_id)
        if row is None:
            row = AgentSettings(user_id=user_id)
            s.add(row)
        row.provider = provider
        row.model = model.strip()
        row.rules_text = rules_text
        return AgentConfig(row.provider, row.model, row.rules_text)
