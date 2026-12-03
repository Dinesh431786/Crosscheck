from pathlib import Path

import pytest

from crosscheck.models import Requirement, SpecDoc
from crosscheck.profile import ProfileError, load_profile

ROOT = Path(__file__).resolve().parents[1]
CLICK_COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"


def test_load_click_profile():
    profile = load_profile(ROOT / "profiles" / "click.yaml")
    assert profile.commit == CLICK_COMMIT
    assert profile.tag == "8.5.1"
    assert profile.license == "BSD-3-Clause"
    assert profile.env["COLUMNS"] == "80"
    assert profile.adapter == "pytest"
    assert profile.test_config == "pyproject.toml"
    # every verifier dependency is pinned exactly (a new upstream warning must not break grading)
    assert profile.test_deps and all("==" in dep for dep in profile.test_deps)
    assert {dep.split("==")[0].lower() for dep in profile.test_deps} >= {"pytest", "pluggy", "iniconfig",
                                                                          "packaging", "pygments"}


def test_rejects_short_commit(tmp_path):
    text = (ROOT / "profiles" / "click.yaml").read_text(encoding="utf-8")
    bad = tmp_path / "bad.yaml"
    bad.write_text(text.replace(CLICK_COMMIT, CLICK_COMMIT[:39]), encoding="utf-8")
    with pytest.raises(ProfileError):
        load_profile(bad)


def test_rejects_missing_key(tmp_path):
    lines = (ROOT / "profiles" / "click.yaml").read_text(encoding="utf-8").splitlines()
    bad = tmp_path / "bad.yaml"
    bad.write_text("\n".join(l for l in lines if not l.startswith("license:")), encoding="utf-8")
    with pytest.raises(ProfileError, match="license"):
        load_profile(bad)


def test_specdoc_render_has_numbered_requirements():
    spec = SpecDoc(
        slug="intrange-step",
        title="Step constraint for IntRange",
        context="Users want to accept only multiples of a step.",
        requirements=[Requirement("R1", "Accept a step argument."), Requirement("R2", "Reject off-step values.")],
        interface="click.IntRange(..., step: int | None = None)",
        examples="--n 10 is accepted",
        out_of_scope="FloatRange.",
    )
    text = spec.render()
    assert "R1. Accept a step argument." in text
    assert "R2. Reject off-step values." in text
    assert "## Interface" in text
    assert "normative" in text.lower()


def _spec(interface, examples):
    return SpecDoc(slug="s", title="T", context="c", requirements=[Requirement("R1", "r")], interface=interface,
                   examples=examples, out_of_scope="o")


def test_render_fences_unfenced_code_sections():
    """Unfenced code would render as prose on GitHub, and a '# comment' line would become a heading."""
    text = _spec("def to_args(self) -> list[str]", "# a comment\nctx.to_args() == ['--x']").render()
    assert "## Interface\n\n```\ndef to_args(self) -> list[str]\n```\n" in text
    assert "## Examples (normative)\n\n```\n# a comment\nctx.to_args() == ['--x']\n```\n" in text


def test_render_keeps_already_fenced_sections():
    fenced = "Usage:\n\n```python\nx = 1\n```"
    text = _spec(fenced, fenced).render()
    assert text.count("```") == 4  # two fenced blocks, not re-wrapped


def test_profile_optional_fields_default(click_profile):
    """Fields added for other repositories default to click's current behaviour."""
    p = click_profile
    assert (p.graded_paths, p.src_exclude, p.artifact_exclude) == ([], [], [])
    assert (p.task_cpus, p.task_memory_mb, p.baseline_runs) == (2, 4096, 3)
    assert p.exclude_unstable is False and p.install_user is None


def test_pytest_adapter_hooks(click_profile):
    from crosscheck.adapters import get_adapter

    a = get_adapter("pytest")
    assert (a.language, a.runner, a.source_suffixes) == ("python", "pytest", (".py",))
    assert a.feature_test_path("tests", "a-b") == "tests/test_tf_a_b.py"
    assert a.is_feature_test("tests/test_tf_a_b.py", "tests") is True
    assert a.is_feature_test("tests/test_basic.py", "tests") is False
    assert a.is_feature_test("src/test_tf_x.py", "tests") is False
    assert a.f2p_filter(["b", "a"]) == ["b", "a"]
    assert a.verifier_template == "tests/test.sh.j2"
    script = a.select_script(click_profile, ["tests/test_tf_x.py"])
    assert 'cp /tests/test_tf_*.py "/app/tests/"' in script and '"/app/tests/test_tf_x.py"' in script


def test_load_zod_profile():
    p = load_profile(Path(__file__).resolve().parent.parent / "profiles" / "zod.yaml")
    assert (p.adapter, p.install_user, p.graded_paths, p.artifact_exclude) == ("vitest", "agent", ["packages/zod/src"],
                                                                               ["node_modules"])
    assert p.baseline_runs == 5 and p.exclude_unstable is True and p.test_deps == []
