"""Anthropic Claude via the official SDK."""

from __future__ import annotations

import threading
from collections.abc import Iterator

import anthropic

from brainfeeder.providers.base import ChatMessage, Provider, ProviderError, Usage, map_openai_style_error

# Models that support server-side refusal fallbacks (beta). When the primary model
# declines a request, the API transparently continues on a fallback model.
_FALLBACK_MODELS = {"claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5"}
_FALLBACK_BETA = "server-side-fallback-2026-07-01"

_EFFORT = {"fast": "low", "balanced": "medium", "deep": "high"}
# Model families that accept output_config.effort (older ones reject it with a 400).
_EFFORT_PREFIXES = (
    "claude-fable-", "claude-mythos-", "claude-opus-5", "claude-sonnet-5", "claude-haiku-5",
    "claude-opus-4-6", "claude-opus-4-7", "claude-opus-4-8", "claude-sonnet-4-6",
)


def supports_effort(model: str) -> bool:
    return model.startswith(_EFFORT_PREFIXES)


def usage_of(message) -> Usage | None:
    """Usage of a final Message. input_tokens there excludes the cached part, so add it back."""
    u = getattr(message, "usage", None)
    if u is None:
        return None
    cached = getattr(u, "cache_read_input_tokens", None) or 0
    written = getattr(u, "cache_creation_input_tokens", None) or 0
    return Usage(
        input_tokens=(getattr(u, "input_tokens", None) or 0) + cached + written,
        output_tokens=getattr(u, "output_tokens", None) or 0,
        cached_tokens=cached,
        cache_write_tokens=written,
        model=getattr(message, "model", None) or "",  # the fallback model, if one answered
    )


class AnthropicProvider(Provider):
    id = "anthropic"
    display_name = "Anthropic Claude"
    default_models = ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-2"]
    recommended = [
        ("claude-opus-5-5", "smartest"),
        ("claude-sonnet-5-5", "balanced"),
        ("claude-haiku-5-5", "fastest"),
    ]
    key_url = "https://platform.claude.com/settings/keys"

    def __init__(self, api_key: str) -> None:
        super().__init__(api_key)
        self.client = anthropic.Anthropic(api_key=api_key)

    def stream(
        self,
        system: str,
        messages: list[ChatMessage],
        model: str,
        stop: threading.Event,
        speed: str = "balanced",
    ) -> Iterator[str]:
        params = dict(
            model=model,
            max_tokens=64000,
            system=system,
            messages=[{"role": m["role"], "content": m["content"]} for m in messages],
            # Cache the (possibly large) system prompt with materials between turns.
            cache_control={"type": "ephemeral"},
        )
        if supports_effort(model):
            params["output_config"] = {"effort": _EFFORT.get(speed, "medium")}
        self.last_usage = None
        try:
            if model in _FALLBACK_MODELS:
                ctx = self.client.beta.messages.stream(
                    **params, betas=[_FALLBACK_BETA], fallbacks="default"
                )
            else:
                ctx = self.client.messages.stream(**params)
            with ctx as stream:
                for text in stream.text_stream:
                    if stop.is_set():
                        return
                    yield text
                final = stream.get_final_message()
        except anthropic.AnthropicError as exc:
            raise map_openai_style_error(anthropic, exc) from exc
        if final.stop_reason == "refusal":
            details = getattr(final, "stop_details", None)
            raise ProviderError("refusal", getattr(details, "explanation", "") or "")
        self.last_usage = usage_of(final)

    def list_models(self) -> list[str]:
        try:
            return [m.id for m in self.client.models.list()]
        except anthropic.AnthropicError as exc:
            raise map_openai_style_error(anthropic, exc) from exc
