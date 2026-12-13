"""Common provider interface."""

from __future__ import annotations

import threading
from abc import ABC, abstractmethod
from collections.abc import Iterator
from typing import TypedDict


class ChatMessage(TypedDict):
    role: str  # "user" | "assistant"
    content: str


class ProviderError(Exception):
    """codes: auth, rate_limit, model_not_found, bad_request, connection, server, refusal, unknown"""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


class Provider(ABC):
    id: str = ""
    display_name: str = ""
    default_models: list[str] = []
    key_url: str = ""

    def __init__(self, api_key: str) -> None:
        if not api_key:
            raise ProviderError("auth", "API key is missing")
        self.api_key = api_key

    @abstractmethod
    def stream(
        self,
        system: str,
        messages: list[ChatMessage],
        model: str,
        stop: threading.Event,
    ) -> Iterator[str]:
        """Yield text chunks. Must return promptly once `stop` is set."""

    @abstractmethod
    def list_models(self) -> list[str]: ...

    def test_connection(self) -> int:
        """Raise ProviderError on failure; return number of available models."""
        return len(self.list_models())


def map_openai_style_error(sdk, exc: Exception) -> ProviderError:
    """anthropic and openai SDKs share the same exception hierarchy names."""
    detail = getattr(exc, "message", None) or str(exc)
    if isinstance(exc, (sdk.AuthenticationError, sdk.PermissionDeniedError)):
        return ProviderError("auth", detail)
    if isinstance(exc, sdk.RateLimitError):
        return ProviderError("rate_limit", detail)
    if isinstance(exc, sdk.NotFoundError):
        return ProviderError("model_not_found", detail)
    if isinstance(exc, (sdk.BadRequestError, sdk.UnprocessableEntityError)):
        return ProviderError("bad_request", detail)
    if isinstance(exc, sdk.APIConnectionError):  # includes APITimeoutError
        return ProviderError("connection", detail)
    if isinstance(exc, sdk.APIStatusError):
        return ProviderError("server", detail)
    return ProviderError("unknown", detail)
