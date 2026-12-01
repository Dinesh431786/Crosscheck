import json
from pathlib import Path

import pytest

from crosscheck.llm.client import LLMResponse
from crosscheck.models import Seed
from crosscheck.repo import ensure_checkout
from crosscheck.stages.novelty import check_novelty
from crosscheck.stages.seeds import load_seeds
from crosscheck.stages.surface import build_surface_map

ROOT = Path(__file__).resolve().parents[1]
CLICK = ROOT / "research" / "repos" / "click"

needs_click = pytest.mark.skipif(not (CLICK / "src" / "click" / "types.py").exists(), reason="local click clone missing")


class FakeLLM:
    def __init__(self, data):
        self.data = data
        self.calls = []

    def complete(self, **kwargs):
        self.calls.append(kwargs)
        return LLMResponse(json.dumps(self.data), self.data, 1, 1, 0.0, False)


@pytest.fixture(scope="module")
def click_surface():
    return build_surface_map(CLICK, ["src/click"])


@needs_click
def test_surface_has_intrange(click_surface):
    entries = {(e.module, e.qualname, e.kind) for e in click_surface.entries}
    assert ("click.types", "IntRange", "class") in entries


@needs_click
def test_surface_option_params(click_surface):
    init = next(e for e in click_surface.entries if e.qualname == "Option.__init__")
    assert "multiple" in init.params


@needs_click
def test_has_symbol_follows_bases(click_surface):
    assert click_surface.has_symbol("IntRange.clamp")  # inherited from _NumberRangeBase.__init__
    assert not click_surface.has_symbol("IntRange.step")


def test_seeds_offline(tmp_path):
    snapshot = tmp_path / "issues.json"
    snapshot.write_text(json.dumps([
        {"number": 3022, "title": "Support NO_COLOR", "body": "please", "url": "u", "labels": [], "has_pr": False},
    ]))
    seeds = load_seeds(snapshot)
    assert seeds == [Seed("issue-3022", "issue", "Support NO_COLOR", "please", "u", 3022)]


def test_issue_with_pr_dropped(tmp_path):
    snapshot = tmp_path / "issues.json"
    snapshot.write_text(json.dumps([
        {"number": 1, "title": "a", "body": "", "url": "u", "labels": [], "has_pr": True},
        {"number": 2, "title": "b", "body": "", "url": "u", "labels": [], "has_pr": False},
    ]))
    assert [s.issue_number for s in load_seeds(snapshot)] == [2]


def _verdict(**overrides):
    data = {"kind": "feature", "scope_ok": True, "already_exists": False, "evidence": "", "proposed_names": []}
    data.update(overrides)
    return FakeLLM(data)


SEED = Seed("issue-9", "issue", "Range step", "Allow step on IntRange", None, 9)


@needs_click
def test_novelty_rejects_existing_symbol(click_surface):
    verdict = check_novelty(SEED, click_surface, click_surface, _verdict(proposed_names=["IntRange.clamp"]))
    assert verdict.novel is False
    assert any("IntRange.clamp" in r for r in verdict.reasons)


@needs_click
def test_novelty_accepts_new_symbol(click_surface):
    verdict = check_novelty(SEED, click_surface, click_surface, _verdict(proposed_names=["IntRange.step"]))
    assert verdict.novel is True


@needs_click
def test_rejects_out_of_scope_seed(click_surface):
    assert check_novelty(SEED, click_surface, click_surface, _verdict(scope_ok=False)).novel is False


@needs_click
def test_rejects_bug_reports(click_surface):
    assert check_novelty(SEED, click_surface, click_surface, _verdict(kind="bug")).novel is False


@needs_click
def test_ensure_checkout_from_local_clone(tmp_path, click_profile):
    from dataclasses import replace

    profile = replace(click_profile, url=str(CLICK))
    checkout = ensure_checkout(profile, tmp_path)
    assert (checkout / "src" / "click" / "types.py").exists()
    assert ensure_checkout(profile, tmp_path) == checkout  # idempotent
