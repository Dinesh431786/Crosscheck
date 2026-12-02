"""USD per million tokens, by model.

Claude: Anthropic's first-party rates (claude-api skill, cached 2026-11-03).
gpt-6.2-sol: Microsoft's published Azure rates, Global Standard deployment, short-context tier, read from the
Azure Retail Prices API on 2026-12-02 (meters "6.2-sol ShCo Inp/Cd Inp/Cd Wr/Opt Std Gl 1M Tokens"; the same in
every region). Add a row here for any other deployment; an unpriced model is an error, never a silent $0.
"""

from __future__ import annotations

from crosscheck.llm.providers import ProviderResult

PRICES: dict[str, dict[str, float]] = {
    # input (uncached), output, cache read, cache write
    "claude-opus-5-5": {"in": 4.00, "out": 20.00, "cache_read": 0.20, "cache_write": 5.00},
    "claude-sonnet-5-5": {"in": 2.00, "out": 10.00, "cache_read": 0.10, "cache_write": 2.50},
    "claude-haiku-5-5": {"in": 0.10, "out": 0.50, "cache_read": 0.01, "cache_write": 0.125},
    "gpt-6.2-sol": {"in": 2.00, "out": 10.00, "cache_read": 0.10, "cache_write": 2.50},
}

# Usage semantics differ by provider: OpenAI/Azure report input_tokens INCLUDING cached tokens (cached tokens
# are a subset); Anthropic reports them separately. ProviderResult carries each provider's own numbers.
INPUT_INCLUDES_CACHE = {"azure": True, "anthropic": False}


def cost_usd(provider: str, model: str, result: ProviderResult) -> float:
    if model not in PRICES:
        raise KeyError(f"no price for model {model!r}; add its published rates to crosscheck.llm.pricing.PRICES")
    prices = PRICES[model]
    uncached = result.input_tokens - result.cache_read_tokens if INPUT_INCLUDES_CACHE[provider] else result.input_tokens
    return (
        max(uncached, 0) * prices["in"]
        + result.output_tokens * prices["out"]
        + result.cache_read_tokens * prices["cache_read"]
        + result.cache_write_tokens * prices["cache_write"]
    ) / 1_000_000
