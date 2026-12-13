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
    assert set(PROVIDERS) == {"anthropic", "openai", "gemini", "openrouter", "local"}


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


# ---------------- local models (Ollama / LM Studio) ----------------
import json as _json
import threading as _threading
from http.server import BaseHTTPRequestHandler, HTTPServer


class _FakeOllama(BaseHTTPRequestHandler):
    seen: dict = {}

    def log_message(self, *a):
        pass

    def _json(self, code, obj):
        body = _json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/tags":
            self._json(200, {"models": [{"name": "qwen2.5:7b", "size": 4_700_000_000}]})
        else:
            self._json(404, {"error": "not found"})

    def _body(self):
        return _json.loads(self.rfile.read(int(self.headers["Content-Length"])))

    def do_POST(self):
        body = self._body()
        _FakeOllama.seen[self.path] = body
        if self.path == "/api/chat":
            if body["model"] == "missing":
                return self._json(404, {"error": "model 'missing' not found"})
            lines = [{"message": {"content": "При"}}, {"message": {"content": "вет"}}, {"done": True}]
        elif self.path == "/api/pull":
            lines = [{"status": "pulling manifest"}, {"status": "pulling abc", "total": 100, "completed": 50},
                     {"status": "pulling abc", "total": 100, "completed": 100}, {"status": "success"}]
        else:
            return self._json(404, {"error": "?"})
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        for line in lines:
            self.wfile.write((_json.dumps(line) + "\n").encode())

    def do_DELETE(self):
        _FakeOllama.seen["delete"] = self._body()
        self._json(200, {})


@pytest.fixture
def fake_ollama(monkeypatch):
    from brainfeeder.providers import local_provider

    server = HTTPServer(("127.0.0.1", 0), _FakeOllama)
    _threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(local_provider, "OLLAMA_URL", f"http://127.0.0.1:{server.server_address[1]}")
    monkeypatch.setattr(local_provider, "LMSTUDIO_URL", "http://127.0.0.1:9")  # nothing listens there
    _FakeOllama.seen = {}
    yield local_provider
    server.shutdown()


def test_local_lists_models_and_streams(fake_ollama):
    p = make_provider("local", "")
    assert p.list_models() == ["ollama/qwen2.5:7b"]
    out = "".join(p.stream("SYS", MSGS, "ollama/qwen2.5:7b", threading.Event()))
    assert out == "Привет"
    sent = _FakeOllama.seen["/api/chat"]
    assert sent["messages"][0] == {"role": "system", "content": "SYS"}
    assert sent["options"]["num_ctx"] >= 8192
    with pytest.raises(ProviderError) as err:
        list(p.stream("S", MSGS, "ollama/missing", threading.Event()))
    assert err.value.code == "model_not_found"


def test_local_not_running(monkeypatch):
    from brainfeeder.providers import local_provider

    monkeypatch.setattr(local_provider, "OLLAMA_URL", "http://127.0.0.1:9")
    monkeypatch.setattr(local_provider, "LMSTUDIO_URL", "http://127.0.0.1:9")
    with pytest.raises(ProviderError) as err:
        make_provider("local", "").list_models()
    assert err.value.code == "local_not_running"
    with pytest.raises(ProviderError) as err:
        list(make_provider("local", "").stream("S", MSGS, "ollama/x", threading.Event()))
    assert err.value.code == "local_not_running"


def test_local_pull_and_delete(fake_ollama):
    progress = []
    fake_ollama.ollama_pull("hf.co/a/b-GGUF:Q4_K_M", threading.Event(), lambda s, c, t: progress.append((s, c, t)))
    assert _FakeOllama.seen["/api/pull"]["model"] == "hf.co/a/b-GGUF:Q4_K_M"
    assert progress[-1][0] == "success" and ("pulling abc", 50, 100) in progress
    fake_ollama.ollama_delete("qwen2.5:7b")
    assert _FakeOllama.seen["delete"] == {"model": "qwen2.5:7b"}


def test_pull_name_normalization_and_context():
    from brainfeeder.providers.local_provider import context_size, normalize_pull_name

    assert normalize_pull_name("https://huggingface.co/bartowski/Qwen2.5-7B-Instruct-GGUF/") == "hf.co/bartowski/Qwen2.5-7B-Instruct-GGUF"
    assert normalize_pull_name("  llama3.2 ") == "llama3.2"
    assert context_size("s", [{"role": "user", "content": "hi"}]) == 8192
    assert context_size("x" * 60_000, []) == 32768
    assert context_size("x" * 1_000_000, []) == 32768  # capped


def test_local_bridge_refresh_and_pull(fake_ollama, qt_app):
    import time as _time

    from brainfeeder.api_client import ApiClient
    from brainfeeder.bridge.agent_bridge import AgentBridge
    from brainfeeder.bridge.app_bridge import AppBridge
    from brainfeeder.bridge.auth_bridge import AuthBridge
    from brainfeeder.bridge.local_bridge import LocalBridge

    agent = AgentBridge(AuthBridge(AppBridge(ApiClient("http://127.0.0.1:9"), load_saved=False)))
    bridge = LocalBridge(agent)

    def wait(cond, timeout=5):
        end = _time.time() + timeout
        while _time.time() < end and not cond():
            qt_app.processEvents()
            _time.sleep(0.01)
        return cond()

    bridge.refresh()
    assert wait(lambda: bridge.checked)
    assert bridge.ollamaRunning and not bridge.lmstudioRunning
    assert agent.modelsFor("local") == ["ollama/qwen2.5:7b"]  # visible in the model picker
    assert agent.hasKey("local") is False  # no user signed in
    pulled = []
    bridge.pulled.connect(pulled.append)
    bridge.pull("https://huggingface.co/a/b-GGUF")
    assert wait(lambda: pulled)
    assert pulled == ["hf.co/a/b-GGUF"] and not bridge.pulling
