"""Common provider interface."""

from __future__ import annotations

import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass
from collections.abc import Iterator
from typing import TypedDict


class ChatMessage(TypedDict):
    role: str  # "user" | "assistant"
    content: str


# Response speed vs depth chosen by the user; each provider maps it to its own knob.
SPEEDS = ("fast", "balanced", "deep")
RETRYABLE_CODES = {"connection", "rate_limit", "server"}


@dataclass(frozen=True)
class Usage:
    """Tokens of one answer, as the provider reported them.

    input_tokens counts the whole prompt, cached part included; cached_tokens is the part read
    from the provider's prompt cache and cache_write_tokens the part written to it (both cheaper or
    dearer than plain input). cost_usd is set only when the provider reports the price itself
    (OpenRouter); otherwise services/pricing.py estimates it.
    """

    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    cache_write_tokens: int = 0
    cost_usd: float | None = None
    model: str = ""  # the model that actually answered, when the provider says (e.g. a fallback)


class ProviderError(Exception):
    """codes: auth, no_credits, rate_limit, model_not_found, bad_request, connection, server, refusal,
    local_not_running, unknown"""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


class Provider(ABC):
    id: str = ""
    display_name: str = ""
    default_models: list[str] = []
    # (model id, tag) shown in the picker's "Recommended" section; tags are translated in QML
    recommended: list[tuple[str, str]] = []
    # True: recommend only models present in the fetched list (ids we could not verify)
    recommend_only_if_listed: bool = False
    needs_key: bool = True   # False for local runtimes (Ollama / LM Studio)
    key_url: str = ""
    can_transcribe: bool = False   # transcribe() works: dictation can use this provider
    # Set by stream() once the answer is complete; None while streaming, after Stop or on error.
    last_usage: Usage | None = None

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
        speed: str = "balanced",
    ) -> Iterator[str]:
        """Yield text chunks. Must return promptly once `stop` is set.

        `speed` ("fast" | "balanced" | "deep") trades answer depth for latency where the model
        supports it (Claude effort, Gemini thinking level, OpenAI reasoning effort).
        Sets `last_usage` to None at the start and to the token counts once the answer is complete.
        """

    def transcribe(self, wav: bytes) -> str:
        """Text of a speech recording; "" if there are no words in it."""
        raise ProviderError("bad_request", f"{self.display_name} does not recognise speech here")

    @abstractmethod
    def list_models(self) -> list[str]: ...

    def test_connection(self) -> int:
        """Raise ProviderError on failure; return number of available models."""
        return len(self.list_models())


_NO_CREDITS_MARKERS = (
    "credit balance is too low",   # Anthropic (400)
    "insufficient_quota",          # OpenAI (429)
    "exceeded your current quota",  # OpenAI
    "insufficient credits",        # OpenRouter (402)
)


def is_no_credits(status: int | None, detail: str, body: object = None) -> bool:
    text = f"{detail} {body}".lower()
    return status == 402 or any(marker in text for marker in _NO_CREDITS_MARKERS)


def map_openai_style_error(sdk, exc: Exception) -> ProviderError:
    """anthropic and openai SDKs share the same exception hierarchy names."""
    detail = getattr(exc, "message", None) or str(exc)
    # Empty balance looks like 400/402/429 depending on the provider; retrying won't help.
    if is_no_credits(getattr(exc, "status_code", None), detail, getattr(exc, "body", None)):
        return ProviderError("no_credits", detail)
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
