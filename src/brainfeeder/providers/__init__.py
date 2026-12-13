"""AI provider registry."""

from __future__ import annotations

from brainfeeder.providers.anthropic_provider import AnthropicProvider
from brainfeeder.providers.base import ChatMessage, Provider, ProviderError
from brainfeeder.providers.gemini_provider import GeminiProvider
from brainfeeder.providers.local_provider import LocalProvider
from brainfeeder.providers.openai_provider import OpenAIProvider, OpenRouterProvider

PROVIDERS: dict[str, type[Provider]] = {
    cls.id: cls
    for cls in (AnthropicProvider, OpenAIProvider, GeminiProvider, OpenRouterProvider, LocalProvider)
}


def make_provider(provider_id: str, api_key: str) -> Provider:
    try:
        cls = PROVIDERS[provider_id]
    except KeyError:
        raise ProviderError("bad_request", f"Unknown provider: {provider_id}") from None
    return cls(api_key)


__all__ = ["PROVIDERS", "ChatMessage", "Provider", "ProviderError", "make_provider"]
