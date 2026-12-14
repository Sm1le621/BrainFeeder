"""Local models through Ollama (http://127.0.0.1:11434) and LM Studio (http://127.0.0.1:1234).

Model ids are namespaced by runtime: "ollama/<name:tag>" and "lmstudio/<model id>".
Ollama is used through its native API so the context window (num_ctx) can follow the prompt
size — its OpenAI-compatible endpoint would silently cut long study materials.
Only the standard library is used for HTTP; LM Studio chat goes through the openai SDK.
"""

from __future__ import annotations

import json
import os
import re
import threading
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator

import openai

from brainfeeder.providers.base import ChatMessage, Provider, ProviderError, Usage, map_openai_style_error
from brainfeeder.providers.openai_provider import openai_usage

OLLAMA_URL = os.environ.get("BRAINFEEDER_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
LMSTUDIO_URL = os.environ.get("BRAINFEEDER_LMSTUDIO_URL", "http://127.0.0.1:1234").rstrip("/")
OLLAMA_PREFIX = "ollama/"
LMSTUDIO_PREFIX = "lmstudio/"

STATUS_TIMEOUT = 1.5    # seconds: "is the runtime running?"
CHAT_TIMEOUT = 600      # seconds per socket read: loading a big model can take a while
MIN_CTX, MAX_CTX = 8192, 32768


# --- HTTP helpers --------------------------------------------------------------------------
def _request(url: str, payload: dict | None = None, method: str | None = None, timeout: float = STATUS_TIMEOUT):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method or ("POST" if data else "GET"))
    if data:
        req.add_header("Content-Type", "application/json")
    return urllib.request.urlopen(req, timeout=timeout)


def _error_text(exc: urllib.error.HTTPError) -> str:
    try:
        body = json.loads(exc.read().decode() or "{}")
        return str(body.get("error") or exc)
    except (ValueError, AttributeError):
        return str(exc)


def _map_http_error(exc: Exception, model: str = "") -> ProviderError:
    if isinstance(exc, urllib.error.HTTPError):
        text = _error_text(exc)
        if exc.code == 404:
            return ProviderError("model_not_found", text or model)
        if exc.code >= 500:
            return ProviderError("server", text)
        return ProviderError("bad_request", text)
    return ProviderError("local_not_running", str(exc))


# --- runtime status / model lists ------------------------------------------------------------
def ollama_models() -> list[dict] | None:
    """[{name, size}] of downloaded Ollama models, or None if Ollama isn't running."""
    try:
        with _request(f"{OLLAMA_URL}/api/tags") as resp:
            data = json.loads(resp.read().decode())
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None
    return [{"name": m.get("name") or m.get("model", ""), "size": int(m.get("size") or 0)} for m in data.get("models", [])]


def lmstudio_models() -> list[str] | None:
    """Model ids downloaded in LM Studio (its local server must be started), or None."""
    try:
        with _request(f"{LMSTUDIO_URL}/v1/models") as resp:
            data = json.loads(resp.read().decode())
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None
    return [m["id"] for m in data.get("data", []) if "embed" not in m.get("id", "").lower()]


def normalize_pull_name(text: str) -> str:
    """Accept Ollama names ("qwen2.5:7b") and Hugging Face links/ids for GGUF repos."""
    name = text.strip()
    name = re.sub(r"^https?://(www\.)?huggingface\.co/", "hf.co/", name)
    name = re.sub(r"^huggingface\.co/", "hf.co/", name)
    return name.rstrip("/")


def ollama_pull(name: str, cancel: threading.Event, on_progress: Callable[[str, int, int], None]) -> None:
    """Download a model with Ollama. on_progress(status, completed_bytes, total_bytes)."""
    try:
        resp = _request(f"{OLLAMA_URL}/api/pull", {"model": name, "stream": True}, timeout=CHAT_TIMEOUT)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise _map_http_error(exc, name) from exc
    with resp:
        for raw in resp:
            if cancel.is_set():
                return
            line = raw.strip()
            if not line:
                continue
            data = json.loads(line)
            if "error" in data:
                text = str(data["error"])
                raise ProviderError("model_not_found" if "not found" in text or "does not exist" in text else "bad_request", text)
            on_progress(str(data.get("status", "")), int(data.get("completed") or 0), int(data.get("total") or 0))
            if data.get("status") == "success":
                return


def ollama_delete(name: str) -> None:
    try:
        _request(f"{OLLAMA_URL}/api/delete", {"model": name}, method="DELETE").close()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise _map_http_error(exc, name) from exc


def context_size(system: str, messages: list[ChatMessage]) -> int:
    """num_ctx for Ollama: prompt estimate + room for the answer, rounded up to a power of two."""
    tokens = (len(system) + sum(len(m["content"]) for m in messages)) // 3 + 4096
    ctx = MIN_CTX
    while ctx < tokens and ctx < MAX_CTX:
        ctx *= 2
    return ctx


class LocalProvider(Provider):
    id = "local"
    display_name = "Ollama / LM Studio"
    needs_key = False
    key_url = "https://ollama.com/download"

    def __init__(self, api_key: str = "") -> None:  # no key needed
        self.api_key = api_key or "local"

    def list_models(self) -> list[str]:
        ollama, lmstudio = ollama_models(), lmstudio_models()
        if ollama is None and lmstudio is None:
            raise ProviderError("local_not_running")
        return [OLLAMA_PREFIX + m["name"] for m in ollama or []] + [LMSTUDIO_PREFIX + m for m in lmstudio or []]

    def stream(
        self,
        system: str,
        messages: list[ChatMessage],
        model: str,
        stop: threading.Event,
        speed: str = "balanced",
    ) -> Iterator[str]:
        self.last_usage = None
        if model.startswith(OLLAMA_PREFIX):
            yield from self._ollama_chat(system, messages, model.removeprefix(OLLAMA_PREFIX), stop)
        elif model.startswith(LMSTUDIO_PREFIX):
            yield from self._lmstudio_chat(system, messages, model.removeprefix(LMSTUDIO_PREFIX), stop)
        else:
            raise ProviderError("model_not_found", model)

    def _ollama_chat(self, system, messages, name, stop) -> Iterator[str]:
        payload = {
            "model": name,
            "messages": [{"role": "system", "content": system}] + [dict(m) for m in messages],
            "stream": True,
            "options": {"num_ctx": context_size(system, messages)},
        }
        try:
            resp = _request(f"{OLLAMA_URL}/api/chat", payload, timeout=CHAT_TIMEOUT)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise _map_http_error(exc, name) from exc
        with resp:
            try:
                for raw in resp:
                    if stop.is_set():
                        return
                    line = raw.strip()
                    if not line:
                        continue
                    data = json.loads(line)
                    if "error" in data:
                        raise ProviderError("bad_request", str(data["error"]))
                    text = (data.get("message") or {}).get("content") or ""
                    if text:
                        yield text
                    if data.get("done"):  # the last line carries the token counts
                        self.last_usage = Usage(
                            input_tokens=int(data.get("prompt_eval_count") or 0),
                            output_tokens=int(data.get("eval_count") or 0),
                            model=OLLAMA_PREFIX + name,
                        )
                        return
            except (TimeoutError, OSError) as exc:
                raise ProviderError("connection", f"{type(exc).__name__}: {exc}") from exc

    def _lmstudio_chat(self, system, messages, name, stop) -> Iterator[str]:
        client = openai.OpenAI(api_key="lm-studio", base_url=f"{LMSTUDIO_URL}/v1", timeout=CHAT_TIMEOUT)
        payload = [{"role": "system", "content": system}] + [dict(m) for m in messages]
        usage = None
        try:
            response = client.chat.completions.create(
                model=name, messages=payload, stream=True, stream_options={"include_usage": True}
            )
            try:
                for chunk in response:
                    if stop.is_set():
                        return
                    if chunk.choices and chunk.choices[0].delta.content:
                        yield chunk.choices[0].delta.content
                    usage = getattr(chunk, "usage", None) or usage
            finally:
                response.close()
        except openai.APIConnectionError as exc:
            raise ProviderError("local_not_running", str(exc)) from exc
        except openai.OpenAIError as exc:
            raise map_openai_style_error(openai, exc) from exc
        self.last_usage = openai_usage(usage, LMSTUDIO_PREFIX + name)
