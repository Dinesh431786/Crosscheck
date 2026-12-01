"""USD per million tokens. Claude prices: Anthropic first-party rates (claude-api skill, cached 2026-11-03).
Azure prices come from AZURE_PRICE_IN / AZURE_PRICE_OUT (the deployment's own rates)."""

from __future__ import annotations

import os
import warnings

from crosscheck.llm.providers import ProviderResult

PRICES: dict[str, dict[str, float]] = {
    # input, output, cache read, cache write (1.25x input)
    "claude-opus-5-5": {"in": 4.00, "out": 20.00, "cache_read": 0.20, "cache_write": 5.00},
    "claude-sonnet-5-5": {"in": 2.00, "out": 10.00, "cache_read": 0.10, "cache_write": 2.50},
    "claude-haiku-5-5": {"in": 0.10, "out": 0.50, "cache_read": 0.01, "cache_write": 0.125},
}


def _azure_prices() -> dict[str, float]:
    price_in = float(os.environ.get("AZURE_PRICE_IN", "0") or 0)
    price_out = float(os.environ.get("AZURE_PRICE_OUT", "0") or 0)
    if price_in == 0 and price_out == 0:
        warnings.warn("AZURE_PRICE_IN/OUT not set: Azure spend is recorded as $0", stacklevel=3)
    return {"in": price_in, "out": price_out, "cache_read": price_in, "cache_write": price_in}


def cost_usd(provider: str, model: str, result: ProviderResult) -> float:
    prices = _azure_prices() if provider == "azure" else PRICES[model]
    return (
        result.input_tokens * prices["in"]
        + result.output_tokens * prices["out"]
        + result.cache_read_tokens * prices["cache_read"] * (0 if provider == "azure" else 1)
        + result.cache_write_tokens * prices["cache_write"]
    ) / 1_000_000
