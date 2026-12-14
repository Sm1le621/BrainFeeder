"""Approximate price of an answer from its token counts.

Built-in prices cover Anthropic models (first-party API list prices, USD per 1M tokens, as of
2026-11). OpenRouter reports the real cost itself, local models are free, and OpenAI / Gemini
prices aren't built in (they change often and Gemini has a free tier we can't detect): for those
the app shows tokens only, unless the user adds prices to %APPDATA%/BrainFeeder/prices.json:

    {"openai": {"gpt-5": {"input": 1.25, "output": 10, "cached_input": 0.125}}}

A model id matches the longest listed prefix ("claude-haiku-4-5" also covers
"claude-haiku-4-5-20251001"). Prices change: treat the result as an estimate.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

from brainfeeder import config
from brainfeeder.providers.base import Usage

log = logging.getLogger("brainfeeder")

PRICES_FILE = "prices.json"
CACHE_READ_FACTOR = 0.1     # default price of cached input relative to plain input
CACHE_WRITE_FACTOR = 1.25   # Anthropic 5-minute cache writes


@dataclass(frozen=True)
class Price:
    input: float                     # USD per 1M input tokens
    output: float                    # USD per 1M output tokens
    cached_input: float | None = None
    cache_write: float | None = None
    # Prompts longer than this many tokens are billed at the *_long prices (Claude Haiku 5.5)
    long_threshold: int | None = None
    input_long: float | None = None
    output_long: float | None = None


BUILTIN: dict[str, dict[str, Price]] = {
    "anthropic": {
        "claude-fable-5-2": Price(8.00, 40.00, cached_input=0.20),
        "claude-mythos-5-2": Price(8.00, 40.00, cached_input=0.20),
        "claude-fable-5-1": Price(10.00, 50.00),
        "claude-mythos-5-1": Price(10.00, 50.00),
        "claude-fable-5": Price(10.00, 50.00),
        "claude-opus-5-5": Price(4.00, 20.00, cached_input=0.20),
        "claude-opus-5": Price(5.00, 25.00),
        "claude-opus-4-8": Price(5.00, 25.00),
        "claude-opus-4-7": Price(5.00, 25.00),
        "claude-opus-4-6": Price(5.00, 25.00),
        "claude-sonnet-5-5": Price(2.00, 10.00, cached_input=0.10),
        "claude-sonnet-5": Price(2.00, 10.00),
        "claude-sonnet-4": Price(3.00, 15.00),
        "claude-haiku-5-5": Price(0.10, 0.50, long_threshold=100_000, input_long=0.50, output_long=2.50),
        "claude-haiku-4-5": Price(1.00, 5.00),
    },
}


def prices_path() -> Path:
    return config.data_dir() / PRICES_FILE


def _parse_price(raw: dict) -> Price:
    return Price(
        input=float(raw["input"]),
        output=float(raw["output"]),
        cached_input=float(raw["cached_input"]) if raw.get("cached_input") is not None else None,
        cache_write=float(raw["cache_write"]) if raw.get("cache_write") is not None else None,
    )


def load_prices() -> dict[str, dict[str, Price]]:
    """Built-in prices with the user's prices.json on top (a broken file is logged and ignored)."""
    table = {provider: dict(models) for provider, models in BUILTIN.items()}
    path = prices_path()
    if not path.is_file():
        return table
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        for provider, models in data.items():
            if provider.startswith("_") or not isinstance(models, dict):
                continue
            for model, raw in models.items():
                if not model.startswith("_"):
                    table.setdefault(provider, {})[model] = _parse_price(raw)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        log.warning("ignoring %s: %s", path, exc)
    return table


def find_price(table: dict[str, dict[str, Price]], provider: str, model: str) -> Price | None:
    models = table.get(provider, {})
    best = ""
    for prefix in models:
        if (model == prefix or model.startswith(prefix + "-")) and len(prefix) > len(best):
            best = prefix
    return models[best] if best else None


def cost_of(price: Price, usage: Usage) -> float:
    input_price, output_price = price.input, price.output
    if price.long_threshold is not None and usage.input_tokens > price.long_threshold:
        input_price = price.input_long if price.input_long is not None else input_price
        output_price = price.output_long if price.output_long is not None else output_price
    cached_price = price.cached_input if price.cached_input is not None else input_price * CACHE_READ_FACTOR
    write_price = price.cache_write if price.cache_write is not None else input_price * CACHE_WRITE_FACTOR
    plain = max(0, usage.input_tokens - usage.cached_tokens - usage.cache_write_tokens)
    total = (
        plain * input_price
        + usage.cached_tokens * cached_price
        + usage.cache_write_tokens * write_price
        + usage.output_tokens * output_price
    )
    return total / 1_000_000


def estimate_cost(provider: str, model: str, usage: Usage | None) -> float | None:
    """USD for one answer, or None when the price is unknown (tokens are still shown)."""
    if usage is None:
        return None
    if usage.cost_usd is not None:  # reported by the provider (OpenRouter)
        return usage.cost_usd
    if provider == "local":
        return 0.0  # runs on the user's computer: no bill
    table = load_prices()
    served = usage.model or model
    price = find_price(table, provider, served)
    if price is None and provider == "openrouter" and "/" in served:
        vendor, _, bare = served.partition("/")  # "anthropic/claude-sonnet-5-5"
        price = find_price(table, vendor, bare)
    return cost_of(price, usage) if price else None


TEMPLATE = {
    "_about": (
        "Your prices in USD per 1M tokens, on top of the built-in Claude prices. "
        "Provider ids: anthropic, openai, gemini, openrouter. A model id matches the longest "
        "listed prefix. cached_input and cache_write are optional."
    ),
    "openai": {"_example-gpt-model": {"input": 1.25, "output": 10.0, "cached_input": 0.125}},
    "gemini": {"_example-gemini-model": {"input": 0.3, "output": 2.5}},
}


def ensure_prices_file() -> Path:
    """Create prices.json from the template if it doesn't exist; return its path."""
    path = prices_path()
    if not path.exists():
        path.write_text(json.dumps(TEMPLATE, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path
