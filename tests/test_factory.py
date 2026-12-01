from triadforge.factory import ledger_identity


def test_ledger_identity_for_agent_models():
    assert ledger_identity("anthropic/claude-opus-5-5") == ("anthropic", "claude-opus-5-5")
    assert ledger_identity("openai/gpt-6.2-sol") == ("azure", "gpt-6.2-sol")
