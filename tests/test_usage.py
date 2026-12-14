"""Token counts from every provider, price estimates and the per-provider spending summary."""

from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from brainfeeder.providers import make_provider
from brainfeeder.providers.base import Usage
from brainfeeder.services import pricing

MSGS = [{"role": "user", "content": "hi"}]


# --- providers ---------------------------------------------------------------------------------
class _AnthropicStream:
    def __init__(self, usage, model="claude-opus-5-5"):
        self.text_stream = iter(["Hel", "lo"])
        self._final = SimpleNamespace(stop_reason="end_turn", model=model, usage=usage)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def get_final_message(self):
        return self._final


def _anthropic(stream):
    p = make_provider("anthropic", "k")
    fake = lambda **kw: stream  # noqa: E731
    p.client = SimpleNamespace(
        messages=SimpleNamespace(stream=fake), beta=SimpleNamespace(messages=SimpleNamespace(stream=fake))
    )
    return p


def test_anthropic_usage_adds_cached_input_back():
    raw = SimpleNamespace(input_tokens=100, output_tokens=40, cache_read_input_tokens=900, cache_creation_input_tokens=50)
    p = _anthropic(_AnthropicStream(raw, model="claude-opus-5"))
    assert "".join(p.stream("S", MSGS, "claude-opus-5-5", threading.Event())) == "Hello"
    assert p.last_usage == Usage(
        input_tokens=1050, output_tokens=40, cached_tokens=900, cache_write_tokens=50, model="claude-opus-5"
    )


def test_anthropic_usage_is_none_after_stop():
    stop = threading.Event()
    p = _anthropic(_AnthropicStream(SimpleNamespace(input_tokens=1, output_tokens=1)))
    for _ in p.stream("S", MSGS, "claude-opus-5-5", stop):
        stop.set()
    assert p.last_usage is None


def _openai_like(provider_id, chunks, seen):
    p = make_provider(provider_id, "k")

    class Resp:
        def __iter__(self):
            yield from chunks

        def close(self):
            pass

    def create(**kw):
        seen.update(kw)
        return Resp()

    p.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    return p


def _text(t):
    return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=t))], usage=None)


def test_openai_requests_and_reads_usage_chunk():
    seen = {}
    last = SimpleNamespace(
        choices=[], model="gpt-x-2026",
        usage=SimpleNamespace(prompt_tokens=200, completion_tokens=30, prompt_tokens_details=SimpleNamespace(cached_tokens=150)),
    )
    p = _openai_like("openai", [_text("A"), _text("B"), last], seen)
    assert "".join(p.stream("S", MSGS, "gpt-x", threading.Event())) == "AB"
    assert seen["stream_options"] == {"include_usage": True}
    assert p.last_usage == Usage(input_tokens=200, output_tokens=30, cached_tokens=150, model="gpt-x-2026")


def test_openrouter_asks_for_and_reports_cost():
    seen = {}
    last = SimpleNamespace(choices=[], model="x/y", usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, cost=0.0123))
    p = _openai_like("openrouter", [_text("ok"), last], seen)
    list(p.stream("S", MSGS, "x/y", threading.Event(), "deep"))
    assert seen["extra_body"] == {"reasoning": {"effort": "high"}, "usage": {"include": True}}
    assert p.last_usage.cost_usd == pytest.approx(0.0123)


def test_gemini_counts_thinking_as_output():
    p = make_provider("gemini", "k")

    def gen(model, contents, config):
        yield SimpleNamespace(text="o", usage_metadata=None)
        yield SimpleNamespace(text="k", usage_metadata=SimpleNamespace(
            prompt_token_count=80, candidates_token_count=20, thoughts_token_count=100, cached_content_token_count=None,
        ))

    p.client = SimpleNamespace(models=SimpleNamespace(generate_content_stream=gen))
    assert "".join(p.stream("S", MSGS, "gemini-x", threading.Event())) == "ok"
    assert p.last_usage == Usage(input_tokens=80, output_tokens=120, model="gemini-x")


def test_ollama_usage_from_the_last_line(monkeypatch):
    from brainfeeder.providers import local_provider

    lines = [
        json.dumps({"message": {"content": "hi"}, "done": False}).encode(),
        json.dumps({"message": {"content": ""}, "done": True, "prompt_eval_count": 12, "eval_count": 7}).encode(),
    ]

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def __iter__(self):
            return iter(lines)

    monkeypatch.setattr(local_provider, "_request", lambda *a, **kw: Resp())
    p = make_provider("local", "")
    assert "".join(p.stream("S", MSGS, "ollama/qwen:7b", threading.Event())) == "hi"
    assert p.last_usage == Usage(input_tokens=12, output_tokens=7, model="ollama/qwen:7b")


# --- pricing -----------------------------------------------------------------------------------
def test_price_lookup_uses_the_longest_prefix():
    table = pricing.load_prices()
    assert pricing.find_price(table, "anthropic", "claude-opus-5-5").input == 4.00
    assert pricing.find_price(table, "anthropic", "claude-opus-5").input == 5.00
    assert pricing.find_price(table, "anthropic", "claude-haiku-4-5-20251001").input == 1.00
    assert pricing.find_price(table, "anthropic", "claude-sonnet-4-6").output == 15.00
    assert pricing.find_price(table, "anthropic", "claude-opus-55") is None  # not a dash boundary
    assert pricing.find_price(table, "openai", "gpt-5") is None


def test_cost_counts_cache_reads_writes_and_output():
    usage = Usage(input_tokens=1_000_000, output_tokens=100_000, cached_tokens=600_000, cache_write_tokens=100_000)
    # Opus 5.5: 300k plain × $4 + 600k cached × $0.20 + 100k written × $5 + 100k out × $20
    expected = (300_000 * 4 + 600_000 * 0.20 + 100_000 * 5 + 100_000 * 20) / 1e6
    assert pricing.estimate_cost("anthropic", "claude-opus-5-5", usage) == pytest.approx(expected)


def test_haiku_long_prompts_cost_more():
    short = pricing.estimate_cost("anthropic", "claude-haiku-5-5", Usage(input_tokens=100_000, output_tokens=0))
    long = pricing.estimate_cost("anthropic", "claude-haiku-5-5", Usage(input_tokens=100_001, output_tokens=0))
    assert short == pytest.approx(0.01)
    assert long == pytest.approx(100_001 * 0.50 / 1e6)


def test_fallback_model_is_priced_by_the_model_that_answered():
    usage = Usage(input_tokens=1_000_000, model="claude-opus-5")
    assert pricing.estimate_cost("anthropic", "claude-fable-5-2", usage) == pytest.approx(5.00)


def test_reported_local_unknown_and_openrouter_prices():
    assert pricing.estimate_cost("openrouter", "x/y", Usage(cost_usd=0.5)) == 0.5
    assert pricing.estimate_cost("openrouter", "anthropic/claude-sonnet-5-5", Usage(input_tokens=1_000_000)) == pytest.approx(2.0)
    assert pricing.estimate_cost("local", "ollama/x", Usage(input_tokens=10)) == 0.0
    assert pricing.estimate_cost("openai", "gpt-5", Usage(input_tokens=10)) is None
    assert pricing.estimate_cost("anthropic", "claude-opus-5-5", None) is None


def test_user_prices_file_adds_and_overrides(tmp_data_dir):
    (tmp_data_dir / "prices.json").write_text(json.dumps({
        "_about": "ignored",
        "openai": {"gpt-5": {"input": 1.0, "output": 10.0, "cached_input": 0.1}, "_example": {"input": "x"}},
        "anthropic": {"claude-opus-5-5": {"input": 1.0, "output": 1.0}},
    }), encoding="utf-8")
    assert pricing.estimate_cost("openai", "gpt-5-mini", Usage(input_tokens=1_000_000, cached_tokens=1_000_000)) == pytest.approx(0.1)
    assert pricing.estimate_cost("anthropic", "claude-opus-5-5", Usage(input_tokens=1_000_000)) == pytest.approx(1.0)


def test_broken_prices_file_is_ignored(tmp_data_dir):
    (tmp_data_dir / "prices.json").write_text("{not json", encoding="utf-8")
    assert pricing.estimate_cost("anthropic", "claude-opus-5-5", Usage(input_tokens=1_000_000)) == pytest.approx(4.0)


def test_prices_template_is_valid_and_changes_nothing(tmp_data_dir):
    path = pricing.ensure_prices_file()
    assert path == tmp_data_dir / "prices.json"
    json.loads(path.read_text(encoding="utf-8"))
    assert pricing.load_prices() == pricing.BUILTIN  # only "_"-keys in the template


# --- storage and summary ----------------------------------------------------------------------
def test_usage_is_saved_and_summarised(db):
    from brainfeeder.services import auth, chat

    me = auth.register("usage_user", "usage@example.com", "password123")
    c = chat.create_chat(me.id)
    chat.add_message(me.id, c.id, "user", "q")
    saved = chat.add_message(me.id, c.id, "assistant", "a", "anthropic", "claude-opus-5-5", 900, 1200, 300, 0.0108)
    chat.add_message(me.id, c.id, "assistant", "b", "anthropic", "claude-opus-5-5", 500, 100, 50, None)
    chat.add_message(me.id, c.id, "assistant", "c", "local", "ollama/x", 500, 10, 5, None)
    assert (saved.input_tokens, saved.output_tokens, saved.cost_usd) == (1200, 300, pytest.approx(0.0108))
    assert chat.get_messages(me.id, c.id)[1].cost_usd == pytest.approx(0.0108)

    summary = chat.usage_summary(me.id, datetime.now(timezone.utc) - timedelta(days=1))
    assert [(u.provider, u.answers, u.input_tokens, u.output_tokens, u.unpriced) for u in summary] == [
        ("anthropic", 2, 1300, 350, 1),
        ("local", 1, 10, 5, 1),
    ]
    assert summary[0].cost_usd == pytest.approx(0.0108)
    assert chat.usage_summary(me.id, datetime.now(timezone.utc) + timedelta(days=1)) == []


def test_guest_usage_summary(tmp_path):
    from brainfeeder.local_backend import LocalApi

    api = LocalApi(tmp_path / "guest.db")
    c = api.create_chat()
    api.add_message(c.id, "assistant", "a", "gemini", "gemini-x", 100, 40, 10, None)
    api.add_message(c.id, "assistant", "b", "anthropic", "claude-opus-5-5", 100, 1000, 100, 0.006)
    summary = api.usage_summary(datetime.now().astimezone().replace(day=1, hour=0, minute=0, second=0, microsecond=0))
    assert [(u.provider, u.answers) for u in summary] == [("anthropic", 1), ("gemini", 1)]
    assert api.get_messages(c.id)[1].cost_usd == pytest.approx(0.006)
