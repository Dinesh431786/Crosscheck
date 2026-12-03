import json
import tomllib
from pathlib import Path

import pytest

from crosscheck.models import FeatureCard, Requirement, SpecDoc, TaskBundle
from crosscheck.package import write_task
from crosscheck.profile import load_profile

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def profile():
    return load_profile(ROOT / "profiles" / "click.yaml")


@pytest.fixture
def bundle():
    card = FeatureCard(
        card_id="c1", seed_id="s1", title="IntRange step", summary="step constraint",
        category="param_type", modules=frozenset({"click.types"}), interacts_with=frozenset(), size="S",
    )
    spec = SpecDoc(
        slug="intrange-step", title="Step constraint for IntRange", context="ctx",
        requirements=[Requirement("R1", "Accept step.")], interface="IntRange(step=...)",
        examples="ex", out_of_scope="none",
    )
    return TaskBundle(
        slug="intrange-step", card=card, spec=spec,
        solution_patch="diff --git a/src/click/types.py b/src/click/types.py\n",
        test_files={"tests/test_tf_intrange_step.py": "def test_r1_step():\n    assert True\n"},
        f2p=["tests/test_tf_intrange_step.py::test_r1_step"],
        p2p=["tests/test_basic.py::test_basic_functionality"],
        metadata={"seed_issue": "https://github.com/pallets/click/issues/1"},
    )


@pytest.fixture
def task_dir(tmp_path, bundle, profile):
    return write_task(bundle, profile, tmp_path)


def test_task_dir_name(task_dir):
    assert task_dir.name == "click-intrange-step"


def test_task_toml_fields(task_dir):
    cfg = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))
    assert cfg["schema_version"] == "1.4"
    # "The full 40-character commit hash must be recorded in task.toml under base_commit": Harbor 0.25 has no
    # top-level field for it and `harbor lint` rejects one (unknown-config-field), so it lives in [metadata]
    assert "base_commit" not in cfg
    assert cfg["metadata"]["base_commit"] == "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
    assert cfg["metadata"]["base_tag"] == "8.5.1"
    assert cfg["metadata"]["license"] == "BSD-3-Clause"
    assert cfg["metadata"]["repo"] == "https://github.com/pallets/click"
    assert cfg["verifier"]["environment_mode"] == "separate"
    assert cfg["artifacts"] == ["/app"]
    assert cfg["agent"]["user"] == "agent"


def test_validates_with_harbor_model(task_dir):
    from harbor.models.task.config import TaskConfig

    TaskConfig.model_validate(tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8")))


def test_harbor_lint_clean(task_dir):
    from harbor.lint.task import lint_task

    assert [f"{f.rule}: {f.message}" for f in lint_task(task_dir)] == []


def test_scripts_have_no_crlf(task_dir):
    for path in task_dir.rglob("*"):
        if path.is_file() and path.suffix in {".sh", ""} | {".py", ".json", ".toml", ".md"}:
            assert b"\r" not in path.read_bytes(), path


def test_solve_checks_patch_first(task_dir):
    solve = (task_dir / "solution" / "solve.sh").read_text(encoding="utf-8")
    assert "set -euo pipefail" in solve
    assert solve.index("git apply --check") < solve.index("git apply /solution/solution.patch")
    assert (task_dir / "solution" / "solution.patch").read_text(encoding="utf-8").startswith("diff --git")


def test_f2p_p2p_json(task_dir, bundle):
    assert json.loads((task_dir / "tests" / "fail_to_pass.json").read_text()) == bundle.f2p
    assert json.loads((task_dir / "tests" / "pass_to_pass.json").read_text()) == bundle.p2p


def test_feature_tests_and_grader_in_tests_dir(task_dir):
    tests = task_dir / "tests"
    for name in ["test_tf_intrange_step.py", "test.sh", "compute_reward.py", "tf_reportlog.py", "Dockerfile"]:
        assert (tests / name).is_file(), name


def test_tests_and_solution_not_in_agent_image(task_dir):
    dockerfile = (task_dir / "environment" / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY" not in dockerfile
    assert "pytest" not in dockerfile


def test_repo_starts_at_the_real_base_commit(task_dir, profile):
    """HEAD is the real upstream commit (shallow: no history after or before it), checked at build time."""
    dockerfile = (task_dir / "environment" / "Dockerfile").read_text(encoding="utf-8")
    assert f"git fetch -q --depth 1 {profile.url} {profile.commit}" in dockerfile
    assert f'test "$(git rev-parse HEAD)" = "{profile.commit}"' in dockerfile
    assert "rm -rf .git" not in dockerfile
    assert dockerfile.startswith(f"FROM {profile.base_image}")


def test_system_packages_installed_in_both_images(task_dir):
    for dockerfile in (task_dir / "environment" / "Dockerfile", task_dir / "tests" / "Dockerfile"):
        assert " less" in dockerfile.read_text(encoding="utf-8")


def test_verifier_image_has_pinned_pytest_and_pristine_tests(task_dir):
    dockerfile = (task_dir / "tests" / "Dockerfile").read_text(encoding="utf-8")
    assert "pytest==9.0.2" in dockerfile
    assert "/opt/pristine" in dockerfile
    assert "cp /app/pyproject.toml /opt/pristine/pyproject.toml" in dockerfile  # pinned pytest config
    # empty site hooks shadow any sitecustomize/usercustomize planted on sys.path (e.g. via /app/src)
    assert "sitecustomize.py" in dockerfile and "usercustomize.py" in dockerfile


def test_test_sh_restores_pristine_tests(task_dir):
    test_sh = (task_dir / "tests" / "test.sh").read_text(encoding="utf-8")
    assert test_sh.index("/opt/pristine/tests") < test_sh.index("python -P -m pytest")
    assert "python -I -S /tests/compute_reward.py" in test_sh  # the reward script loads no site hooks
    assert "/logs/verifier" in test_sh


def test_rewrite_replaces_old_task(tmp_path, bundle, profile):
    first = write_task(bundle, profile, tmp_path)
    (first / "stale.txt").write_text("x")
    second = write_task(bundle, profile, tmp_path)
    assert not (second / "stale.txt").exists()


def test_metadata_with_nested_none_values_serializes(tmp_path, bundle, profile):
    bundle.metadata["gates"] = {"mutation": {"passed": True, "score": None}, "leakage": {"passed": True, "score": 2.0}}
    task_dir = write_task(bundle, profile, tmp_path)
    cfg = tomllib.loads((task_dir / "task.toml").read_text(encoding="utf-8"))
    assert cfg["metadata"]["gates"]["mutation"] == {"passed": True}
    assert cfg["metadata"]["gates"]["leakage"]["score"] == 2.0


def test_artifact_excludes_and_limits_come_from_the_profile(click_profile):
    from dataclasses import replace

    from crosscheck.package import task_config
    from tests.conftest import make_golden_bundle

    bundle = make_golden_bundle(p2p=[])
    assert task_config(bundle, click_profile)["artifacts"] == ["/app"]
    other = replace(click_profile, artifact_exclude=["node_modules"], task_cpus=4, task_memory_mb=6144)
    cfg = task_config(bundle, other)
    assert cfg["artifacts"] == [{"source": "/app", "exclude": ["node_modules"]}]
    assert (cfg["environment"]["cpus"], cfg["environment"]["memory_mb"]) == (4, 6144)
