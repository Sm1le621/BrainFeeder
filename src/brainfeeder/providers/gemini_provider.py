"""Google Gemini via google-genai."""

from __future__ import annotations

import threading
from collections.abc import Iterator

from google import genai
from google.genai import errors, types

from brainfeeder.providers.base import ChatMessage, Provider, ProviderError


def _map_error(exc: Exception) -> ProviderError:
    detail = getattr(exc, "message", None) or str(exc)
    if isinstance(exc, errors.ClientError):
        code = getattr(exc, "code", 0)
        if code in (401, 403):
            return ProviderError("auth", detail)
        if code == 429:
            return ProviderError("rate_limit", detail)
        if code == 404:
            return ProviderError("model_not_found", detail)
        if code == 400 and "API key" in detail:
            return ProviderError("auth", detail)
        return ProviderError("bad_request", detail)
    if isinstance(exc, errors.ServerError):
        return ProviderError("server", detail)
    if isinstance(exc, errors.APIError):
        return ProviderError("unknown", detail)
    return ProviderError("connection", detail)


class GeminiProvider(Provider):
    id = "gemini"
    display_name = "Google Gemini"
    default_models: list[str] = []
    key_url = "https://aistudio.google.com/apikey"

    def __init__(self, api_key: str) -> None:
        super().__init__(api_key)
        self.client = genai.Client(api_key=api_key)

    def stream(
        self, system: str, messages: list[ChatMessage], model: str, stop: threading.Event
    ) -> Iterator[str]:
        contents = [
            types.Content(
                role="model" if m["role"] == "assistant" else "user",
                parts=[types.Part(text=m["content"])],
            )
            for m in messages
        ]
        config = types.GenerateContentConfig(system_instruction=system)
        try:
            for chunk in self.client.models.generate_content_stream(
                model=model, contents=contents, config=config
            ):
                if stop.is_set():
                    return
                if chunk.text:
                    yield chunk.text
        except (errors.APIError, OSError) as exc:
            raise _map_error(exc) from exc
        except Exception as exc:  # httpx transport errors etc.
            if type(exc).__module__.startswith("httpx"):
                raise ProviderError("connection", str(exc)) from exc
            raise

    def list_models(self) -> list[str]:
        try:
            result = []
            for m in self.client.models.list():
                actions = getattr(m, "supported_actions", None) or []
                if actions and "generateContent" not in actions:
                    continue
                result.append((m.name or "").removeprefix("models/"))
            return sorted(x for x in result if x)
        except (errors.APIError, OSError) as exc:
            raise _map_error(exc) from exc
