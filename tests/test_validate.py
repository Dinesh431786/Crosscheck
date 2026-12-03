import pytest

from tests.conftest import GOLDEN_F2P, make_golden_bundle
from crosscheck.models import GateResult
from crosscheck.package import write_task
from crosscheck.validate import ValidationReport, bundle_from_task_dir, parse_instruction


def _report(nop, oracle, gates_ok=True):
    gates = [GateResult("mutation", gates_ok, 0.9, {}), GateResult("leakage", True, 1.0, {}),
             GateResult("harbor_lint", True, None, {})]
    return ValidationReport.build("t", nop, oracle, gates)


def test_ok_requires_all_zero_and_one():
    assert _report([0.0, 0.0, 0.0], [1.0, 1.0, 1.0]).ok
    assert not _report([0.0, 0.25, 0.0], [1.0, 1.0, 1.0]).ok
    assert not _report([0.0, 0.0, 0.0], [1.0, None, 1.0]).ok
    assert not _report([], [1.0]).ok
    assert not _report([0.0], [1.0], gates_ok=False).ok


def test_parse_instruction_sections():
    spec = make_golden_bundle(p2p=[]).spec
    parsed = parse_instruction(spec.render(), slug=spec.slug)
    assert parsed.title == spec.title
    assert [r.rid for r in parsed.requirements] == ["R1", "R2", "R3"]
    assert parsed.interface.strip() == spec.interface.strip()
    assert parsed.render() == spec.render()


def test_bundle_from_task_dir_round_trip(tmp_path, click_profile):
    original = make_golden_bundle(p2p=["tests/test_basic.py::p"])
    task_dir = write_task(original, click_profile, tmp_path)
    rebuilt = bundle_from_task_dir(task_dir)
    assert rebuilt.f2p == GOLDEN_F2P
    assert rebuilt.p2p == ["tests/test_basic.py::p"]
    assert rebuilt.solution_patch == original.solution_patch
    assert rebuilt.test_files == original.test_files
    assert rebuilt.card.category == "param_type"
    assert rebuilt.spec.render() == original.spec.render()


@pytest.mark.harbor
def test_validate_golden(tmp_path, click_profile):
    from crosscheck.sandbox import Sandbox
    from crosscheck.validate import validate_task

    sandbox = Sandbox(click_profile, tmp_path / "sb")
    p2p = sorted(k for k, v in sandbox.run_tests(patch=None, test_files={})[0].items() if v == "passed")
    task_dir = write_task(make_golden_bundle(p2p=p2p), click_profile, tmp_path / "tasks")
    report = validate_task(task_dir, tmp_path / "out", click_profile, sandbox, tmp_path / "repos", repeats=2)
    assert report.nop == [0.0, 0.0] and report.oracle == [1.0, 1.0]
    assert report.ok, report


def test_bundle_feature_files_come_from_the_adapter(tmp_path, click_profile):
    task_dir = write_task(make_golden_bundle(p2p=[]), click_profile, tmp_path)
    (task_dir / "tests" / "tf-x.test.ts").write_text("test('x', () => {});\n", encoding="utf-8")

    class Vitest:
        def is_feature_test(self, path, test_dir):
            return path.startswith(f"{test_dir}/tf-") and path.endswith(".test.ts")

    bundle = bundle_from_task_dir(task_dir, "src/tests", adapter=Vitest())
    assert bundle.test_files == {"src/tests/tf-x.test.ts": "test('x', () => {});\n"}
    assert list(bundle_from_task_dir(task_dir, "tests").test_files) == ["tests/test_tf_intrange_step.py"]


def test_graded_files_section_round_trips():
    from dataclasses import replace

    spec = make_golden_bundle(p2p=[]).spec
    assert "Graded files" not in spec.render()  # click instructions are unchanged
    graded = replace(spec, grading="Only changes under `packages/zod/src` are graded.")
    text = graded.render()
    assert text.endswith("## Graded files\n\nOnly changes under `packages/zod/src` are graded.\n")
    parsed = parse_instruction(text, spec.slug)
    assert parsed.grading == graded.grading and parsed.render() == text
