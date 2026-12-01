import json

import pytest

from tests.test_seeds import FakeLLM
from crosscheck.llm.client import LLMOutputError, LLMResponse
from crosscheck.models import FeatureCard, Seed
from crosscheck.stages.spec import revise_spec, write_spec
from crosscheck.stages.surface import SurfaceMap

CARD = FeatureCard("card-x", "issue-2679", "Hide range bounds in help", "Allow hiding range text.",
                   "help_output", frozenset({"click.core"}), frozenset({"IntRange"}), "S")
SEED = Seed("issue-2679", "issue", "Allow Hiding of Range Values", "body text", "u", 2679)


def _spec_data(**overrides):
    data = {
        "slug": "Hide Range Bounds!",
        "title": "Hide range bounds in help",
        "context": "Users want cleaner help.",
        "requirements": [{"rid": "R1", "text": "Add show_range."}, {"rid": "R2", "text": "Default True."}],
        "interface": "click.Option(..., show_range: bool = True)",
        "examples": "With show_range=False the help line has no range.",
        "out_of_scope": "Arguments.",
    }
    data.update(overrides)
    return data


def test_spec_parsed_and_grounded():
    llm = FakeLLM(_spec_data())
    spec = write_spec(CARD, SEED, SurfaceMap([]), "SOURCE-TEXT-MARKER", llm)
    assert [r.rid for r in spec.requirements] == ["R1", "R2"]
    assert spec.slug == "hide-range-bounds"
    assert "click.Option(..., show_range" in spec.render()
    call = llm.calls[0]
    assert "SOURCE-TEXT-MARKER" in call["system"]
    assert "Hide range bounds in help" in call["user"]
    assert call["provider"] == "anthropic"


def test_rejects_noncontiguous_ids():
    data = _spec_data(requirements=[{"rid": "R1", "text": "a"}, {"rid": "R3", "text": "b"}])
    with pytest.raises(LLMOutputError, match="R1..R2"):
        write_spec(CARD, SEED, SurfaceMap([]), "src", FakeLLM(data))


def test_rejects_implementation_code():
    leaked = "```python\ndef show(self):\n    a = 1\n    b = 2\n    c = 3\n    return a + b + c\n```"
    with pytest.raises(LLMOutputError, match="implementation"):
        write_spec(CARD, SEED, SurfaceMap([]), "src", FakeLLM(_spec_data(examples=leaked)))


class SeqLLM:
    """Returns each payload in turn (the last one repeats)."""

    def __init__(self, *payloads):
        self.payloads, self.calls = list(payloads), []

    def complete(self, **kwargs):
        self.calls.append(kwargs)
        data = self.payloads[min(len(self.calls), len(self.payloads)) - 1]
        return LLMResponse(json.dumps(data), data, 1, 1, 0.0, False)


def test_rejection_after_one_retry():
    leaked = "```python\ndef show(self):\n    a = 1\n    b = 2\n    c = 3\n    return a + b + c\n```"
    llm = SeqLLM(_spec_data(examples=leaked))
    with pytest.raises(LLMOutputError, match="implementation"):
        write_spec(CARD, SEED, SurfaceMap([]), "src", llm)
    assert len(llm.calls) == 2


def test_spec_retries_once_with_feedback():
    leaked = "```python\ndef show(self):\n    a = 1\n    b = 2\n    c = 3\n    return a + b + c\n```"
    llm = SeqLLM(_spec_data(examples=leaked), _spec_data())
    spec = write_spec(CARD, SEED, SurfaceMap([]), "src", llm)
    assert spec.slug == "hide-range-bounds"
    assert len(llm.calls) == 2
    assert "implementation code" in llm.calls[1]["user"]


def test_decorated_command_example_allowed():
    usage = ("```python\n@click.command()\nasync def cli():\n    await setup()\n    await run()\n"
             "    await teardown()\n    click.echo('done')\n```")
    spec = write_spec(CARD, SEED, SurfaceMap([]), "src", FakeLLM(_spec_data(examples=usage)))
    assert "async def cli" in spec.examples


def test_short_usage_snippet_allowed():
    usage = "```python\n@click.option('--n', type=click.IntRange(0, 9), show_range=False)\ndef cli(n): ...\n```"
    spec = write_spec(CARD, SEED, SurfaceMap([]), "src", FakeLLM(_spec_data(examples=usage)))
    assert "show_range=False" in spec.examples


def test_revise_spec_keeps_slug_and_mentions_ruling():
    first = write_spec(CARD, SEED, SurfaceMap([]), "src", FakeLLM(_spec_data()))
    llm = FakeLLM(_spec_data(title="Hide range bounds in help (clarified)", slug="something-else"))
    revised = revise_spec(first, "R2 is ambiguous about Arguments", llm, src_text="src")
    assert revised.slug == first.slug
    assert revised.title.endswith("(clarified)")
    assert "R2 is ambiguous about Arguments" in llm.calls[0]["user"]
