"""OpenAI and OpenRouter (OpenAI-compatible API)."""

from __future__ import annotations

import threading
from collections.abc import Iterator

import openai

from brainfeeder.providers.base import ChatMessage, Provider, Usage, map_openai_style_error


TRANSCRIBE_MODEL = "gpt-transcribe"   # $0.0045 a minute; the older models shut down on 2027-02-26
_REASONING = {"fast": "low", "balanced": "medium", "deep": "high"}


def openai_usage(usage, model: str = "") -> Usage | None:
    """Usage from an OpenAI-style `usage` object (OpenAI, OpenRouter, LM Studio)."""
    if usage is None:
        return None
    details = getattr(usage, "prompt_tokens_details", None)
    cost = getattr(usage, "cost", None)  # OpenRouter reports the price in credits = USD
    return Usage(
        input_tokens=getattr(usage, "prompt_tokens", None) or 0,
        output_tokens=getattr(usage, "completion_tokens", None) or 0,
        cached_tokens=(getattr(details, "cached_tokens", None) or 0) if details is not None else 0,
        cost_usd=float(cost) if isinstance(cost, (int, float)) else None,
        model=model,
    )


class OpenAIProvider(Provider):
    id = "openai"
    display_name = "OpenAI"
    default_models: list[str] = []
    key_url = "https://platform.openai.com/api-keys"
    can_transcribe = True
    base_url: str | None = None

    def __init__(self, api_key: str) -> None:
        super().__init__(api_key)
        self.client = openai.OpenAI(api_key=api_key, base_url=self.base_url)

    def stream(
        self,
        system: str,
        messages: list[ChatMessage],
        model: str,
        stop: threading.Event,
        speed: str = "balanced",
    ) -> Iterator[str]:
        payload = [{"role": "system", "content": system}] + [
            {"role": m["role"], "content": m["content"]} for m in messages
        ]
        self.last_usage = None
        usage, served = None, ""
        try:
            response = self.client.chat.completions.create(
                model=model, messages=payload, stream=True, **self._usage_params(self._speed_params(model, speed))
            )
            try:
                for chunk in response:
                    if stop.is_set():
                        return
                    if chunk.choices and chunk.choices[0].delta.content:
                        yield chunk.choices[0].delta.content
                    if getattr(chunk, "usage", None) is not None:  # the last chunk, choices empty
                        usage, served = chunk.usage, getattr(chunk, "model", "") or ""
            finally:
                response.close()
        except openai.OpenAIError as exc:
            raise map_openai_style_error(openai, exc) from exc
        self.last_usage = openai_usage(usage, served)

    def _usage_params(self, params: dict) -> dict:
        """Ask for token counts in the last stream chunk."""
        return {**params, "stream_options": {"include_usage": True}}

    def _speed_params(self, model: str, speed: str) -> dict:
        # Only reasoning models accept reasoning_effort; others reject it.
        if model.startswith(("o1", "o3", "o4", "o5", "gpt-5", "gpt-6")):
            return {"reasoning_effort": _REASONING.get(speed, "medium")}
        return {}

    def transcribe(self, wav: bytes) -> str:
        try:
            return self.client.audio.transcriptions.create(
                model=TRANSCRIBE_MODEL, file=("speech.wav", wav, "audio/wav"), timeout=120
            ).text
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
    can_transcribe = False   # its API has no /audio/transcriptions
    recommended = [
        ("anthropic/claude-sonnet-5-5", "balanced"),
        ("google/gemini-3.5-flash", "balanced"),
    ]
    recommend_only_if_listed = True
    base_url = "https://openrouter.ai/api/v1"

    def _filter_models(self, ids: list[str]) -> list[str]:
        return ids

    def _speed_params(self, model: str, speed: str) -> dict:
        # OpenRouter's unified reasoning parameter; models without reasoning ignore it.
        return {"extra_body": {"reasoning": {"effort": _REASONING.get(speed, "medium")}}}

    def _usage_params(self, params: dict) -> dict:
        # usage.include adds the request's cost to the usage chunk
        params = super()._usage_params(params)
        params["extra_body"] = {**params.get("extra_body", {}), "usage": {"include": True}}
        return params

    def test_connection(self) -> int:
        # /models on OpenRouter is public, so it does not prove the key is valid.
        try:
            self.client.get("/key", cast_to=object)
        except openai.OpenAIError as exc:
            raise map_openai_style_error(openai, exc) from exc
        return len(self.list_models())
