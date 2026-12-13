"""keyring wrapper. API keys and the session token are stored ONLY here."""

from __future__ import annotations

import keyring
from keyring.errors import PasswordDeleteError

SERVICE = "BrainFeeder"
_SESSION_ENTRY = "session-token"


def _api_entry(user_id: int, provider: str) -> str:
    return f"user{user_id}:{provider}"


def set_api_key(user_id: int, provider: str, api_key: str) -> None:
    keyring.set_password(SERVICE, _api_entry(user_id, provider), api_key.strip())


def get_api_key(user_id: int, provider: str) -> str | None:
    return keyring.get_password(SERVICE, _api_entry(user_id, provider))


def has_api_key(user_id: int, provider: str) -> bool:
    return bool(get_api_key(user_id, provider))


def delete_api_key(user_id: int, provider: str) -> None:
    try:
        keyring.delete_password(SERVICE, _api_entry(user_id, provider))
    except PasswordDeleteError:
        pass


def set_session_token(token: str) -> None:
    keyring.set_password(SERVICE, _SESSION_ENTRY, token)


def get_session_token() -> str | None:
    return keyring.get_password(SERVICE, _SESSION_ENTRY)


def delete_session_token() -> None:
    try:
        keyring.delete_password(SERVICE, _SESSION_ENTRY)
    except PasswordDeleteError:
        pass
