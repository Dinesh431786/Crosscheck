import json

import pytest

from crosscheck.llm.client import BudgetExceeded, LLMClient, LLMOutputError, ReplayMiss
from crosscheck.llm.pricing import cost_usd
from crosscheck.llm.providers import ProviderResult


class FakeProvider:
    name = "fake"

    def __init__(self, results):
        self.results = list(results)
        self.calls = 0

    def call(self, **kwargs):
        self.calls += 1
        return self.results.pop(0) if len(self.results) > 1 else self.results[0]


def _client(tmp_path, provider, replay=False, budget=300.0):
    return LLMClient(
        cache_dir=tmp_path / "cache",
        ledger_path=tmp_path / "ledger.jsonl",
        budgets_usd={"anthropic": budget},
        replay=replay,
        providers={"anthropic": provider},
    )


def _ask(client, **overrides):
    args = dict(role="spec_author", provider="anthropic", model="claude-opus-5-5", system="sys", user="hi")
    args.update(overrides)
    return client.complete(**args)


def test_cache_hit_skips_provider(tmp_path):
    provider = FakeProvider([ProviderResult("hello", 10, 5)])
    client = _client(tmp_path, provider)
    first = _ask(client)
    second = _ask(client)
    assert provider.calls == 1
    assert first.from_cache is False and second.from_cache is True
    assert second.text == "hello"


def test_replay_miss_raises(tmp_path):
    client = _client(tmp_path, FakeProvider([ProviderResult("x", 1, 1)]), replay=True)
    with pytest.raises(ReplayMiss):
        _ask(client)


def test_replay_serves_recorded_response(tmp_path):
    _ask(_client(tmp_path, FakeProvider([ProviderResult("recorded", 1, 1)])))
    provider = FakeProvider([ProviderResult("live", 1, 1)])
    assert _ask(_client(tmp_path, provider, replay=True)).text == "recorded"
    assert provider.calls == 0


def test_cost_opus():
    assert cost_usd("anthropic", "claude-opus-5-5", ProviderResult("", 1_000_000, 0)) == pytest.approx(4.0)
    assert cost_usd("anthropic", "claude-opus-5-5", ProviderResult("", 0, 1_000_000)) == pytest.approx(20.0)


def test_cost_gpt_uses_azure_published_rates():
    # Azure (OpenAI) input counts include cached tokens: 800k uncached at $2, 200k cached at $0.10, 100k out at $10
    usage = ProviderResult("", 1_000_000, 100_000, cache_read_tokens=200_000)
    assert cost_usd("azure", "gpt-6.2-sol", usage) == pytest.approx(1.6 + 0.02 + 1.0)


def test_cost_unknown_model_is_an_error_not_zero():
    with pytest.raises(KeyError, match="no price"):
        cost_usd("azure", "some-other-deployment", ProviderResult("", 1, 1))


def test_record_external_azure_charges_cached_tokens(tmp_path):
    client = _client(tmp_path, FakeProvider([]))
    cost = client.record_external(role="agent:test_author", provider="azure", model="gpt-6.2-sol",
                                  input_tokens=1_000_000, output_tokens=100_000, cache_tokens=200_000)
    assert cost == pytest.approx(2.62)


def test_reprice_ledger_applies_current_rates_and_keeps_the_recorded_cost(tmp_path):
    from crosscheck.llm.client import reprice_ledger

    ledger = tmp_path / "ledger.jsonl"
    entries = [
        {"provider": "azure", "model": "gpt-6.2-sol", "role": "semantic_mutants", "cost_usd": 7.0,
         "input_tokens": 1_000_000, "output_tokens": 100_000, "cache_read_tokens": 200_000},
        {"provider": "anthropic", "model": "claude-opus-5-5", "role": "spec_author", "cost_usd": 4.0,
         "input_tokens": 1_000_000, "output_tokens": 0, "cache_read_tokens": 0},
        {"provider": "anthropic", "model": "claude-opus-5-5", "role": "agent:implementer", "cost_usd": 3.8,
         "input_tokens": 1_000_000, "output_tokens": 0, "cache_read_tokens": 1_000_000, "external": True},
    ]
    ledger.write_text("".join(json.dumps(e) + "\n" for e in entries), encoding="utf-8")
    before, after = reprice_ledger(ledger)
    rows = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]
    assert before == pytest.approx(14.8) and after == pytest.approx(2.62 + 4.0 + 0.2)
    assert [r["cost_usd"] for r in rows] == pytest.approx([2.62, 4.0, 0.2])
    assert rows[0]["cost_usd_recorded"] == 7.0  # the original figure is kept next to the corrected one


def test_reprice_keeps_entries_it_cannot_recompute(tmp_path):
    """An old direct Anthropic entry without cache-write counts was priced with them at call time; keep it."""
    from crosscheck.llm.client import reprice_ledger

    ledger = tmp_path / "ledger.jsonl"
    entry = {"provider": "anthropic", "model": "claude-opus-5-5", "role": "spec_author", "cost_usd": 1.25,
             "input_tokens": 10, "output_tokens": 0, "cache_read_tokens": 0}
    ledger.write_text(json.dumps(entry) + "\n", encoding="utf-8")
    assert reprice_ledger(ledger) == (pytest.approx(1.25), pytest.approx(1.25))


def test_ledger_records_cache_writes(tmp_path):
    client = _client(tmp_path, FakeProvider([ProviderResult("x", 10, 1, cache_write_tokens=200_000)]))
    _ask(client)
    entry = json.loads((tmp_path / "ledger.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert entry["cache_write_tokens"] == 200_000 and entry["cost_usd"] == pytest.approx(1.00006)


def test_budget_blocks_before_call(tmp_path):
    (tmp_path / "ledger.jsonl").write_text(json.dumps({"provider": "anthropic", "cost_usd": 300.0}) + "\n")
    provider = FakeProvider([ProviderResult("x", 1, 1)])
    with pytest.raises(BudgetExceeded):
        _ask(_client(tmp_path, provider))
    assert provider.calls == 0


def test_spend_is_recorded_in_ledger(tmp_path):
    client = _client(tmp_path, FakeProvider([ProviderResult("x", 1_000_000, 0)]))
    _ask(client)
    assert client.spent("anthropic") == pytest.approx(4.0)


def test_schema_response_parsed(tmp_path):
    client = _client(tmp_path, FakeProvider([ProviderResult('{"a": 1}', 1, 1)]))
    assert _ask(client, schema={"type": "object"}).data == {"a": 1}


def test_malformed_json_retries_then_raises(tmp_path):
    provider = FakeProvider([ProviderResult("not json", 1, 1)])
    with pytest.raises(LLMOutputError):
        _ask(_client(tmp_path, provider), schema={"type": "object"})
    assert provider.calls == 2


def test_refusal_raises_output_error(tmp_path):
    provider = FakeProvider([ProviderResult("", 1, 1, stop_reason="refusal")])
    with pytest.raises(LLMOutputError, match="refus"):
        _ask(_client(tmp_path, provider))
    assert provider.calls == 1


@pytest.mark.llm
@pytest.mark.parametrize("provider", ["anthropic", "azure"])
def test_live_smoke(tmp_path, provider):
    from crosscheck.llm.client import make_client, default_model

    client = make_client(cache_dir=tmp_path / "cache", ledger_path=tmp_path / "ledger.jsonl")
    schema = {
        "type": "object",
        "properties": {"capital": {"type": "string"}},
        "required": ["capital"],
        "additionalProperties": False,
    }
    response = client.complete(
        role="smoke", provider=provider, model=default_model(provider), system="Answer in JSON.",
        user="What is the capital of France?", schema=schema, effort="low", max_tokens=2000,
    )
    assert "paris" in response.data["capital"].lower()


def test_record_external_usage(tmp_path):
    client = _client(tmp_path, FakeProvider([ProviderResult("x", 1, 1)]))
    cost = client.record_external(role="agent:implementer", provider="anthropic", model="claude-opus-5-5",
                                  input_tokens=1_000_000, output_tokens=0, cache_tokens=0)
    assert cost == pytest.approx(4.0)
    assert client.spent("anthropic") == pytest.approx(4.0)


def test_concurrent_ledger_writes_stay_whole(tmp_path):
    """Two pipeline workers record agent spend at the same time; every ledger line must stay intact."""
    import threading

    client = LLMClient(cache_dir=tmp_path / "c", ledger_path=tmp_path / "ledger.jsonl", budgets_usd={})

    def spend():
        for _ in range(200):
            client.record_external(role="agent:solver", provider="anthropic", model="claude-opus-5-5",
                                   input_tokens=1000, output_tokens=100)

    workers = [threading.Thread(target=spend) for _ in range(8)]
    for w in workers:
        w.start()
    for w in workers:
        w.join()
    lines = (tmp_path / "ledger.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1600 and all(json.loads(line)["role"] == "agent:solver" for line in lines)
