"""OpenAI and OpenRouter (OpenAI-compatible API)."""

from __future__ import annotations

import threading
from collections.abc import Iterator

import openai

from brainfeeder.providers.base import ChatMessage, Provider, map_openai_style_error


class OpenAIProvider(Provider):
    id = "openai"
    display_name = "OpenAI"
    default_models: list[str] = []
    key_url = "https://platform.openai.com/api-keys"
    base_url: str | None = None

    def __init__(self, api_key: str) -> None:
        super().__init__(api_key)
        self.client = openai.OpenAI(api_key=api_key, base_url=self.base_url)

    def stream(
        self, system: str, messages: list[ChatMessage], model: str, stop: threading.Event
    ) -> Iterator[str]:
        payload = [{"role": "system", "content": system}] + [
            {"role": m["role"], "content": m["content"]} for m in messages
        ]
        try:
            response = self.client.chat.completions.create(model=model, messages=payload, stream=True)
            try:
                for chunk in response:
                    if stop.is_set():
                        return
                    if chunk.choices and chunk.choices[0].delta.content:
                        yield chunk.choices[0].delta.content
            finally:
                response.close()
        except openai.OpenAIError as exc:
            raise map_openai_style_error(openai, exc) from exc

    def _filter_models(self, ids: list[str]) -> list[str]:
        chat_prefixes = ("gpt-", "o1", "o3", "o4", "o5", "chatgpt-")
        excluded = ("audio", "realtime", "transcribe", "tts", "image", "search", "embedding")
        return [i for i in ids if i.startswith(chat_prefixes) and not any(x in i for x in excluded)]

    def list_models(self) -> list[str]:
        try:
            ids = sorted(m.id for m in self.client.models.list())
        except openai.OpenAIError as exc:
            raise map_openai_style_error(openai, exc) from exc
        return self._filter_models(ids)


class OpenRouterProvider(OpenAIProvider):
    id = "openrouter"
    display_name = "OpenRouter"
    key_url = "https://openrouter.ai/settings/keys"
    base_url = "https://openrouter.ai/api/v1"

    def _filter_models(self, ids: list[str]) -> list[str]:
        return ids

    def test_connection(self) -> int:
        # /models on OpenRouter is public, so it does not prove the key is valid.
        try:
            self.client.get("/key", cast_to=object)
        except openai.OpenAIError as exc:
            raise map_openai_style_error(openai, exc) from exc
        return len(self.list_models())
