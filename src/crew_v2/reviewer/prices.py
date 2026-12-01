"""The service's own price table and the cost recomputed from tokens (0003, 0009).

The SDK reports a cost from its own table, which can drift; the run record keeps
both figures. Rates are USD per million tokens, first-party list prices.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

# Where the numbers come from, and how far they were checked (2026-12-01).
# Base input and output rates: the model table of Anthropic's API reference
# (cached 2026-11-03). Cache multipliers (writes 1.25x for 5 min, 2x for 1 h;
# reads 0.05x on Opus 5.5 and Sonnet 5.5, 0.1x otherwise): a search summary of
# platform.claude.com/docs/en/about-claude/pricing, not the page itself. Haiku
# 5.5's cache rates and its x5 tier above a 100K-token prompt are derived, not
# read. Sonnet 5.5's input and output rates match the bundled CLI's own cost.
# Verify against the pricing page before the first live run.
SOURCE = "see the comment above PRICES; unverified rows: Haiku 5.5 cache and long-prompt"


@dataclass(frozen=True)
class Rates:
    input: float
    output: float
    cache_write_5m: float
    cache_write_1h: float
    cache_read: float


@dataclass(frozen=True)
class ModelPrice:
    base: Rates
    long: Rates | None = None
    long_above: int | None = None  # prompt tokens per request above which "long" applies


PRICES: dict[str, ModelPrice] = {
    "claude-opus-5-5": ModelPrice(Rates(4.00, 20.00, 5.00, 8.00, 0.20)),
    "claude-sonnet-5-5": ModelPrice(Rates(2.00, 10.00, 2.50, 4.00, 0.10)),
    "claude-haiku-5-5": ModelPrice(
        base=Rates(0.10, 0.50, 0.125, 0.20, 0.01),
        long=Rates(0.50, 2.50, 0.625, 1.00, 0.05),
        long_above=100_000,
    ),
}


@dataclass
class Cost:
    usd: float = 0.0
    priced_at_list: bool = True
    notes: list[str] = field(default_factory=lambda: list[str]())
    tokens: dict[str, dict[str, int]] = field(default_factory=lambda: dict[str, dict[str, int]]())


def _count(usage: Mapping[str, Any], key: str) -> int:
    value = usage.get(key)
    return value if isinstance(value, int) else 0


def recompute(
    model_usage: Mapping[str, Mapping[str, Any]], largest_prompt: Mapping[str, int]
) -> Cost:
    """Price each model's tokens separately.

    largest_prompt maps a model to its largest single-request prompt, which
    decides Haiku 5.5's tier. Above the threshold every token of that model is
    priced at the long rate: an upper bound, noted in the record.
    """
    cost = Cost()
    for name, usage in sorted(model_usage.items()):
        model = str(usage.get("canonicalModel") or name)
        write_5m = _count(usage, "cacheCreationEphemeral5mInputTokens")
        write_1h = _count(usage, "cacheCreationEphemeral1hInputTokens")
        unsplit = max(0, _count(usage, "cacheCreationInputTokens") - write_5m - write_1h)
        if unsplit:
            write_1h += unsplit
            cost.notes.append(f"{model}: cache writes without a TTL split priced at the 1 h rate")
        tokens = {
            "input": _count(usage, "inputTokens"),
            "output": _count(usage, "outputTokens"),
            "cache_write_5m": write_5m,
            "cache_write_1h": write_1h,
            "cache_read": _count(usage, "cacheReadInputTokens"),
        }
        cost.tokens[model] = tokens
        price = PRICES.get(model)
        if price is None:
            cost.priced_at_list = False
            cost.notes.append(f"{model}: no price in the service's table; not counted")
            continue
        if usage.get("provider", "firstParty") != "firstParty" or usage.get(
            "costBasis", "list"
        ) not in ("list", None):
            cost.priced_at_list = False
            cost.notes.append(f"{model}: not billed at first-party list price")
        rates = price.base
        largest = max(largest_prompt.get(name, 0), largest_prompt.get(model, 0))
        if price.long and price.long_above and largest > price.long_above:
            rates = price.long
            cost.notes.append(f"{model}: long-prompt rates applied to all its tokens (upper bound)")
        cost.usd += (
            tokens["input"] * rates.input
            + tokens["output"] * rates.output
            + tokens["cache_write_5m"] * rates.cache_write_5m
            + tokens["cache_write_1h"] * rates.cache_write_1h
            + tokens["cache_read"] * rates.cache_read
        ) / 1_000_000
    cost.usd = round(cost.usd, 6)
    return cost
