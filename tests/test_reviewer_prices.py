import pytest

from crew_v2.reviewer.prices import recompute


def usage(**counts: object) -> dict[str, object]:
    base: dict[str, object] = {
        "inputTokens": 0,
        "outputTokens": 0,
        "cacheReadInputTokens": 0,
        "cacheCreationInputTokens": 0,
        "provider": "firstParty",
        "costBasis": "list",
    }
    return {**base, **counts}


def test_sonnet_list_price() -> None:
    cost = recompute(
        {
            "claude-sonnet-5-5": usage(
                inputTokens=1_000_000,
                outputTokens=100_000,
                cacheReadInputTokens=1_000_000,
                cacheCreationInputTokens=300_000,
                cacheCreationEphemeral5mInputTokens=200_000,
                cacheCreationEphemeral1hInputTokens=100_000,
            )
        },
        {},
    )
    # 2.00 + 1.00 + 0.10 + 0.2 * 2.50 + 0.1 * 4.00
    assert cost.usd == pytest.approx(4.0)
    assert cost.priced_at_list
    assert cost.notes == []


def test_unsplit_cache_writes_take_the_higher_rate() -> None:
    cost = recompute({"claude-opus-5-5": usage(cacheCreationInputTokens=1_000_000)}, {})
    assert cost.usd == pytest.approx(8.0)
    assert cost.notes


def test_haiku_long_prompt_tier() -> None:
    tokens = {"claude-haiku-5-5": usage(inputTokens=1_000_000, outputTokens=1_000_000)}
    assert recompute(tokens, {"claude-haiku-5-5": 90_000}).usd == pytest.approx(0.60)
    long = recompute(tokens, {"claude-haiku-5-5": 150_000})
    assert long.usd == pytest.approx(3.00)
    assert any("long-prompt" in note for note in long.notes)


def test_unknown_model_and_other_billing_are_flagged() -> None:
    cost = recompute({"claude-future-9": usage(inputTokens=10)}, {})
    assert not cost.priced_at_list
    assert cost.usd == 0
    other = recompute({"claude-sonnet-5-5": usage(inputTokens=10, provider="bedrock")}, {})
    assert not other.priced_at_list


def test_canonical_model_names_the_price() -> None:
    cost = recompute(
        {"sonnet-alias": usage(inputTokens=1_000_000, canonicalModel="claude-sonnet-5-5")}, {}
    )
    assert cost.usd == pytest.approx(2.0)
    assert "claude-sonnet-5-5" in cost.tokens
