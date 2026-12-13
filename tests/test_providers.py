import threading
from types import SimpleNamespace

import anthropic
import httpx2 as httpx
import openai
import pytest

from brainfeeder.providers import PROVIDERS, ProviderError, make_provider
from brainfeeder.providers.base import map_openai_style_error

MSGS = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}, {"role": "user", "content": "q"}]


class FakeAnthropicStream:
    def __init__(self, chunks, stop_reason="end_turn"):
        self.text_stream = iter(chunks)
        self._final = SimpleNamespace(stop_reason=stop_reason, stop_details=SimpleNamespace(explanation="nope"))

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        return self._final


def _anthropic_with(stream, calls):
    p = make_provider("anthropic", "k")

    def fake_stream(**kwargs):
        calls.append(kwargs)
        return stream

    p.client = SimpleNamespace(
        messages=SimpleNamespace(stream=fake_stream),
        beta=SimpleNamespace(messages=SimpleNamespace(stream=fake_stream)),
    )
    return p


def test_registry_has_all_providers():
    assert set(PROVIDERS) == {"anthropic", "openai", "gemini", "openrouter"}


def test_missing_key_rejected():
    with pytest.raises(ProviderError) as err:
        make_provider("openai", "")
    assert err.value.code == "auth"


def test_anthropic_stream_and_params():
    calls = []
    p = _anthropic_with(FakeAnthropicStream(["Hel", "lo"]), calls)
    assert "".join(p.stream("SYS", MSGS, "claude-opus-5-5", threading.Event())) == "Hello"
    kw = calls[0]
    assert kw["system"] == "SYS" and kw["model"] == "claude-opus-5-5"
    assert kw["fallbacks"] == "default" and kw["betas"]
    assert "temperature" not in kw
    assert kw["output_config"] == {"effort": "medium"}

    calls.clear()
    list(_anthropic_with(FakeAnthropicStream(["x"]), calls).stream("S", MSGS, "claude-haiku-5-5", threading.Event()))
    assert "fallbacks" not in calls[0]


def test_anthropic_refusal():
    p = _anthropic_with(FakeAnthropicStream(["partial"], stop_reason="refusal"), [])
    with pytest.raises(ProviderError) as err:
        list(p.stream("S", MSGS, "claude-opus-5-5", threading.Event()))
    assert err.value.code == "refusal"


def test_stop_event_interrupts():
    stop = threading.Event()
    p = _anthropic_with(FakeAnthropicStream(["a", "b", "c"]), [])
    out = []
    for chunk in p.stream("S", MSGS, "claude-opus-5-5", stop):
        out.append(chunk)
        stop.set()
    assert out == ["a"]


def test_openai_stream_prepends_system():
    p = make_provider("openai", "k")
    seen = {}

    class Resp:
        def __iter__(self):
            for t in ["A", None, "B"]:
                yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=t))])

        def close(self):
            seen["closed"] = True

    def create(**kw):
        seen.update(kw)
        return Resp()

    p.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    assert "".join(p.stream("SYS", MSGS, "gpt-x", threading.Event())) == "AB"
    assert seen["messages"][0] == {"role": "system", "content": "SYS"}
    assert seen["closed"]


def test_gemini_role_mapping():
    p = make_provider("gemini", "k")
    seen = {}

    def gen(model, contents, config):
        seen["contents"] = contents
        seen["system"] = config.system_instruction
        yield SimpleNamespace(text="ok")

    p.client = SimpleNamespace(models=SimpleNamespace(generate_content_stream=gen))
    assert "".join(p.stream("SYS", MSGS, "gemini-x", threading.Event())) == "ok"
    assert [c.role for c in seen["contents"]] == ["user", "model", "user"]
    assert seen["system"] == "SYS"


@pytest.mark.parametrize(
    ("status", "code"), [(401, "auth"), (403, "auth"), (429, "rate_limit"), (404, "model_not_found"), (400, "bad_request"), (500, "server")]
)
def test_error_mapping(status, code):
    req = httpx.Request("POST", "https://example.com")
    resp = httpx.Response(status, request=req)
    for sdk in (anthropic, openai):
        exc_cls = {
            401: sdk.AuthenticationError,
            403: sdk.PermissionDeniedError,
            429: sdk.RateLimitError,
            404: sdk.NotFoundError,
            400: sdk.BadRequestError,
            500: sdk.InternalServerError,
        }[status]
        exc = exc_cls("boom", response=resp, body=None)
        assert map_openai_style_error(sdk, exc).code == code
    conn = openai.APIConnectionError(request=req)
    assert map_openai_style_error(openai, conn).code == "connection"


def test_anthropic_effort_follows_speed_and_model():
    calls = []
    list(_anthropic_with(FakeAnthropicStream(["x"]), calls).stream("S", MSGS, "claude-sonnet-5-5", threading.Event(), "fast"))
    assert calls[0]["output_config"] == {"effort": "low"}
    calls.clear()
    list(_anthropic_with(FakeAnthropicStream(["x"]), calls).stream("S", MSGS, "claude-haiku-4-5", threading.Event(), "deep"))
    assert "output_config" not in calls[0]  # older model: no effort parameter


def test_gemini_thinking_config():
    from google.genai import types

    from brainfeeder.providers.gemini_provider import thinking_config

    assert thinking_config("gemini-3.5-flash", "fast").thinking_level == types.ThinkingLevel.LOW
    assert thinking_config("gemini-3.5-flash", "deep").thinking_level == types.ThinkingLevel.HIGH
    assert thinking_config("gemini-3.5-flash", "balanced") is None
    assert thinking_config("gemini-2.5-flash", "fast").thinking_budget == 0
    assert thinking_config("gemini-2.5-pro", "fast").thinking_budget == 128


def test_gemini_retries_without_thinking_when_rejected():
    p = make_provider("gemini", "k")
    configs = []

    def gen(model, contents, config):
        configs.append(config.thinking_config)
        if config.thinking_config is not None:
            from google.genai import errors
            raise errors.ClientError(400, {"error": {"message": "thinking_level is not supported"}})
        yield SimpleNamespace(text="ok")

    p.client = SimpleNamespace(models=SimpleNamespace(generate_content_stream=gen))
    assert "".join(p.stream("S", MSGS, "gemini-3.5-flash", threading.Event(), "fast")) == "ok"
    assert configs[0] is not None and configs[1] is None


def test_gemini_transport_error_is_connection():
    p = make_provider("gemini", "k")

    class RemoteProtocolError(Exception):
        __module__ = "httpx2._exceptions"

    def gen(model, contents, config):
        raise RemoteProtocolError("Server disconnected without sending a response.")
        yield  # pragma: no cover

    p.client = SimpleNamespace(models=SimpleNamespace(generate_content_stream=gen))
    with pytest.raises(ProviderError) as err:
        list(p.stream("S", MSGS, "gemini-3.5-flash", threading.Event()))
    assert err.value.code == "connection" and "RemoteProtocolError" in err.value.detail


def test_openai_reasoning_effort_only_for_reasoning_models():
    from brainfeeder.providers.openai_provider import OpenAIProvider, OpenRouterProvider

    o = OpenAIProvider("k")
    assert o._speed_params("gpt-5", "fast") == {"reasoning_effort": "low"}
    assert o._speed_params("gpt-4o", "fast") == {}
    assert OpenRouterProvider("k")._speed_params("x/y", "deep") == {"extra_body": {"reasoning": {"effort": "high"}}}



def test_no_credits_is_detected_and_not_retryable():
    from brainfeeder.providers.base import RETRYABLE_CODES

    req = httpx.Request("POST", "https://example.com")
    low = anthropic.BadRequestError(
        "Your credit balance is too low to access the Anthropic API.",
        response=httpx.Response(400, request=req), body=None,
    )
    assert map_openai_style_error(anthropic, low).code == "no_credits"
    quota = openai.RateLimitError(
        "You exceeded your current quota", response=httpx.Response(429, request=req),
        body={"code": "insufficient_quota"},
    )
    assert map_openai_style_error(openai, quota).code == "no_credits"
    payment = openai.APIStatusError("Insufficient credits", response=httpx.Response(402, request=req), body=None)
    assert map_openai_style_error(openai, payment).code == "no_credits"
    assert "no_credits" not in RETRYABLE_CODES
