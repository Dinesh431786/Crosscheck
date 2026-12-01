import difflib
from pathlib import Path

import pytest

from tests.conftest import GOLDEN, make_golden_bundle
from crosscheck.diversity import changed_functions, measure
from crosscheck.models import FeatureCard
from crosscheck.stages.planner import select_diverse

CLICK = Path(__file__).resolve().parents[1] / "research" / "repos" / "click"
needs_click = pytest.mark.skipif(not (CLICK / "src" / "click" / "types.py").exists(), reason="local click clone missing")


def _card(cid, category, modules, interacts=()):
    return FeatureCard(cid, cid, cid, cid, category, frozenset(modules), frozenset(interacts), "S")


def test_select_prefers_different_category():
    a = _card("A", "help_output", {"click.formatting"})
    b = _card("B", "help_output", {"click.formatting"})
    c = _card("C", "param_type", {"click.types"})
    assert [x.card_id for x in select_diverse([b, c, a], 2)] == ["A", "C"]


def test_select_returns_all_when_n_large():
    cards = [_card("A", "help_output", {"m"}), _card("B", "param_type", {"n"})]
    assert len(select_diverse(cards, 5)) == 2


def test_select_extends_existing_selection_away_from_chosen():
    a = _card("A", "help_output", {"click.formatting"})
    b = _card("B", "help_output", {"click.formatting"})
    c = _card("C", "param_type", {"click.types"})
    d = _card("D", "param_type", {"click.types"})
    # with A and C already chosen, B and D are equally far; the extension returns only new cards
    assert [x.card_id for x in select_diverse([a, b, c, d], 1, already=[a, c])] == ["B"]
    assert [x.card_id for x in select_diverse([b, d], 2, already=[a])] == ["D", "B"]


@needs_click
def test_changed_functions_golden():
    patch = (GOLDEN / "solution.patch").read_text(encoding="utf-8")
    funcs = changed_functions(CLICK, patch)
    assert {"click.types.IntRange.__init__", "click.types.IntRange.convert"} <= funcs


def _repo(tmp_path):
    src = tmp_path / "src" / "pkg"
    src.mkdir(parents=True)
    (src / "a.py").write_text("def f(x):\n    return x\n\n\ndef g(y):\n    return y\n")
    return tmp_path


def _patch(repo, old_line, new_line):
    old = (repo / "src" / "pkg" / "a.py").read_text().splitlines(keepends=True)
    new = [new_line if line == old_line else line for line in old]
    return "".join(difflib.unified_diff(old, new, "a/src/pkg/a.py", "b/src/pkg/a.py"))


def _bundle(slug, category, patch):
    bundle = make_golden_bundle(p2p=[], patch=patch)
    bundle.slug = slug
    bundle.card = _card(slug, category, {"pkg.a"})
    return bundle


def test_too_similar_flagged(tmp_path):
    repo = _repo(tmp_path)
    one = _bundle("one", "param_type", _patch(repo, "    return x\n", "    return x + 1\n"))
    two = _bundle("two", "param_type", _patch(repo, "    return x\n", "    return x * 2\n"))
    matrix = measure([one, two], repo)
    assert matrix.too_similar == [("one", "two")]
    assert matrix.pairs[("one", "two")]["function_jaccard"] == 1.0


def test_distinct_not_flagged(tmp_path):
    repo = _repo(tmp_path)
    one = _bundle("one", "param_type", _patch(repo, "    return x\n", "    return x + 1\n"))
    two = _bundle("two", "help_output", _patch(repo, "    return y\n", "    return y * 2\n"))
    matrix = measure([one, two], repo)
    assert matrix.too_similar == []
    assert matrix.pairs[("one", "two")]["function_jaccard"] == 0.0
