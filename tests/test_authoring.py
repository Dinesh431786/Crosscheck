import pytest

from tests.conftest import make_golden_bundle
from crosscheck.stages.authoring import split_patch, write_draft_task

SRC_CHANGE = """diff --git a/src/click/types.py b/src/click/types.py
index 1111111..2222222 100644
--- a/src/click/types.py
+++ b/src/click/types.py
@@ -1,2 +1,3 @@
 a = 1
+b = 2
 c = 3
"""
NEW_TEST = """diff --git a/tests/test_tf_step.py b/tests/test_tf_step.py
new file mode 100644
index 0000000..3333333
--- /dev/null
+++ b/tests/test_tf_step.py
@@ -0,0 +1,3 @@
+import click
+
+def test_r1(): assert click
"""
EDIT_EXISTING_TEST = """diff --git a/tests/test_basic.py b/tests/test_basic.py
index 4444444..5555555 100644
--- a/tests/test_basic.py
+++ b/tests/test_basic.py
@@ -1,1 +1,2 @@
 x = 1
+import pytest; pytest.skip(allow_module_level=True)
"""
JUNK = """diff --git a/src/click/__pycache__/types.cpython-312.pyc b/src/click/__pycache__/types.cpython-312.pyc
new file mode 100644
index 0000000..6666666
Binary files /dev/null and b/src/click/__pycache__/types.cpython-312.pyc differ
"""


def test_split_patch_separates_tests():
    src, tests = split_patch(SRC_CHANGE + NEW_TEST, "tests")
    assert src == SRC_CHANGE
    assert tests == {"tests/test_tf_step.py": "import click\n\ndef test_r1(): assert click\n"}


def test_split_patch_ignores_edits_to_existing_tests():
    src, tests = split_patch(SRC_CHANGE + EDIT_EXISTING_TEST, "tests")
    assert src == SRC_CHANGE
    assert tests == {}


def test_split_patch_drops_build_junk():
    src, tests = split_patch(SRC_CHANGE + JUNK, "tests")
    assert src == SRC_CHANGE


@pytest.fixture
def spec():
    return make_golden_bundle(p2p=[]).spec


def test_implementer_draft_has_no_tests_or_solution(tmp_path, spec, click_profile):
    draft = write_draft_task("implementer", spec, click_profile, tmp_path)
    assert not list(draft.rglob("test_tf_*"))
    assert not (draft / "solution").exists()
    instruction = (draft / "instruction.md").read_text(encoding="utf-8")
    assert spec.title in instruction and "Do not write" in instruction
    assert "git diff --cached base" in (draft / "tests" / "test.sh").read_text(encoding="utf-8")


def test_test_author_draft_has_no_implementation(tmp_path, spec, click_profile):
    draft = write_draft_task("test_author", spec, click_profile, tmp_path)
    instruction = (draft / "instruction.md").read_text(encoding="utf-8")
    assert "tests/test_tf_intrange_step.py" in instruction
    assert not (draft / "solution").exists()
    assert "pytest==9.0.2" in (draft / "environment" / "Dockerfile").read_text(encoding="utf-8")


def test_draft_scripts_have_no_crlf(tmp_path, spec, click_profile):
    draft = write_draft_task("implementer", spec, click_profile, tmp_path)
    for path in draft.rglob("*"):
        if path.is_file():
            assert b"\r" not in path.read_bytes(), path


def test_feedback_is_appended_to_instruction(tmp_path, spec, click_profile):
    draft = write_draft_task("test_author", spec, click_profile, tmp_path, feedback="R2 message must be exact")
    instruction = (draft / "instruction.md").read_text(encoding="utf-8")
    assert "Feedback on your previous attempt" in instruction
    assert "R2 message must be exact" in instruction


def test_split_patch_vitest_feature_file():
    from crosscheck.stages.authoring import split_patch

    test_dir = "packages/zod/src/v4/classic/tests"

    def is_feature(path, d):
        return path.startswith(f"{d}/tf-") and path.endswith(".test.ts")

    def chunk(path, new=False):
        mode = "new file mode 100644\n--- /dev/null\n" if new else f"--- a/{path}\n"
        return f"diff --git a/{path} b/{path}\n{mode}+++ b/{path}\n@@ -0,0 +1 @@\n+x\n"

    diff = (chunk(f"{test_dir}/tf-x.test.ts", new=True) + chunk(f"{test_dir}/string.test.ts")
            + chunk("packages/zod/src/v4/mini/tests/other.test.ts", new=True)
            + chunk("packages/zod/src/v4/core/schemas.ts") + chunk("node_modules/.pnpm/x/index.js", new=True))
    source, tests = split_patch(diff, test_dir, is_feature)
    assert list(tests) == [f"{test_dir}/tf-x.test.ts"]
    assert "core/schemas.ts" in source and "string.test.ts" not in source and "other.test.ts" not in source
    assert "node_modules" not in source


def test_prompts_name_language_and_runner(click_profile):
    from pathlib import Path

    from crosscheck.adapters import get_adapter
    from crosscheck.stages.authoring import role_prompt

    spec = make_golden_bundle(p2p=[]).spec
    pytest_adapter = get_adapter("pytest")
    snapshots = Path(__file__).parent / "fixtures" / "snapshots" / "prompts"
    for role in ("implementer", "test_author"):
        text = role_prompt(role, spec, click_profile, "pallets/click", pytest_adapter)
        # click's rendering is byte-identical to the prompts before the adapter hooks (rendered at a9fa1a9)
        assert text == (snapshots / f"click-{role}.md").read_bytes().decode("utf-8")
        assert "pytest" in text

    class Vitest:
        runner = "vitest"

        def feature_test_path(self, test_dir, slug):
            return f"{test_dir}/tf-{slug}.test.ts"

        def agent_test_command(self, target):
            return f"pnpm vitest run {target}"

    from dataclasses import replace

    zod = replace(click_profile, test_dir="packages/zod/src/v4/classic/tests", api_hint="")
    for role in ("implementer", "test_author"):
        text = role_prompt(role, spec, zod, "colinhacks/zod", Vitest())
        rules = text.split("\n---\n")[0]  # the instructions before the specification
        assert "vitest" in rules and "pytest" not in rules and "click" not in rules
    assert "packages/zod/src/v4/classic/tests/tf-intrange-step.test.ts" in role_prompt(
        "test_author", spec, zod, "colinhacks/zod", Vitest())
