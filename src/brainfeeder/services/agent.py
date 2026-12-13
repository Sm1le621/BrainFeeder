"""Per-user agent settings: provider, model, rules."""

from __future__ import annotations

from dataclasses import dataclass

from brainfeeder.db.models import AgentSettings
from brainfeeder.db.session import session_scope

DEFAULT_PROVIDER = "anthropic"
DEFAULT_MODEL = "claude-opus-5-5"
SPEEDS = ("fast", "balanced", "deep")
DEFAULT_SPEED = "balanced"


@dataclass
class AgentConfig:
    provider: str
    model: str
    rules_text: str
    speed: str = DEFAULT_SPEED


def get_settings(user_id: int) -> AgentConfig:
    with session_scope() as s:
        row = s.get(AgentSettings, user_id)
        if row is None:
            row = AgentSettings(
                user_id=user_id, provider=DEFAULT_PROVIDER, model=DEFAULT_MODEL, rules_text="",
                speed=DEFAULT_SPEED,
            )
            s.add(row)
            s.flush()
        return _config(row)


def _config(row: AgentSettings) -> AgentConfig:
    speed = row.speed if row.speed in SPEEDS else DEFAULT_SPEED
    return AgentConfig(row.provider, row.model, row.rules_text, speed)


def save_settings(user_id: int, provider: str, model: str, rules_text: str) -> AgentConfig:
    with session_scope() as s:
        row = s.get(AgentSettings, user_id)
        if row is None:
            row = AgentSettings(user_id=user_id)
            s.add(row)
        row.provider = provider
        row.model = model.strip()
        row.rules_text = rules_text
        return _config(row)


def set_speed(user_id: int, speed: str) -> AgentConfig:
    if speed not in SPEEDS:
        raise ValueError(f"unknown speed: {speed}")
    with session_scope() as s:
        row = s.get(AgentSettings, user_id)
        if row is None:
            row = AgentSettings(user_id=user_id, provider=DEFAULT_PROVIDER, model=DEFAULT_MODEL, rules_text="")
            s.add(row)
        row.speed = speed
        s.flush()
        return _config(row)
