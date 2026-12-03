"""Vitest adapter (zod): outcome reporter, tamper-proof verifier script, task config and images."""

from dataclasses import replace

import pytest

from tests.conftest import make_golden_bundle
from crosscheck.adapters import get_adapter
from crosscheck.package import task_config, write_task

ZOD_TESTS = "packages/zod/src/v4/classic/tests"


@pytest.fixture
def zod_like(click_profile):
    return replace(
        click_profile, name="zod", url="https://github.com/colinhacks/zod", tag="v4.5.4",
        commit="e8e206fa33ac5fe7ce20a2beb12d57b1cb3df653", license="MIT", language="typescript",
        base_image="node:24-slim@sha256:f3690d9da7fcdea20facb2f14f08cbd0f6e442164d8b4bae44f11e850597b48f",
        setup_cmds=["npm install -g pnpm@10.12.1"], install_cmds=["pnpm install --frozen-lockfile", "pnpm build"],
        test_dir=ZOD_TESTS, test_config=None, src_roots=["packages/zod/src/v4/core"], adapter="vitest",
        env={"CI": "1"}, test_deps=[], system_packages=["python3", "rsync"], graded_paths=["packages/zod/src"],
        artifact_exclude=["node_modules"], task_memory_mb=6144, install_user="agent",
    )


def _zod_task(zod_like, tmp_path):
    bundle = replace(make_golden_bundle(p2p=[]), test_files={f"{ZOD_TESTS}/tf-intrange-step.test.ts": "test\n"})
    return write_task(bundle, zod_like, tmp_path)


def test_vitest_reporter_rendered_with_ids():
    files = get_adapter("vitest").support_files()
    reporter = files["tf-vitest-reporter.mjs"]
    assert "onTestRunEnd" in reporter and "project.name" in reporter and "typecheck" in reporter
    assert "compute_reward.py" in files


def test_vitest_verifier_script(zod_like, tmp_path):
    script = (_zod_task(zod_like, tmp_path) / "tests" / "test.sh").read_text(encoding="utf-8")
    sync = next(line for line in script.splitlines() if line.startswith("rsync"))
    assert "--delete" in sync and "--exclude '*.test.ts'" in sync and "--exclude 'tests/'" in sync
    assert '"/app/packages/zod/src/" "/opt/pristine/app/packages/zod/src/"' in sync
    assert f'cp /tests/tf-*.test.ts "/opt/pristine/app/{ZOD_TESTS}/"' in script
    assert script.index("cd /opt/pristine/app") < script.index("pnpm vitest run")
    assert "--reporter=/tests/tf-vitest-reporter.mjs" in script
    assert "python3 -I -S /tests/compute_reward.py" in script
    assert (tmp_path / "zod-intrange-step" / "tests" / "tf-intrange-step.test.ts").exists()


def test_zod_task_config(zod_like):
    cfg = task_config(make_golden_bundle(p2p=[]), zod_like)
    assert cfg["artifacts"] == [{"source": "/app", "exclude": ["node_modules"]}]
    assert cfg["environment"]["memory_mb"] == 6144 and cfg["metadata"]["language"] == "typescript"


def test_environment_installs_as_agent(zod_like, tmp_path):
    task = _zod_task(zod_like, tmp_path)
    env = (task / "environment" / "Dockerfile").read_text(encoding="utf-8")
    assert env.index("npm install -g pnpm@10.12.1") < env.index("USER agent") < env.index("pnpm install --frozen")
    assert env.index("useradd -m -u 1000 agent") < env.index("USER agent")
    # base images such as node:*-slim already have a user with UID 1000 ("node"); it must not block the agent
    assert env.index("getent passwd 1000") < env.index("useradd -m -u 1000 agent")
    assert "USER root" in env[env.index("pnpm build"):]
    assert "chown -R agent:agent /app" not in env[env.index("pnpm build"):]  # no copy of node_modules
    verifier = (task / "tests" / "Dockerfile").read_text(encoding="utf-8")
    assert "pip install" not in verifier  # no Python test dependencies for a vitest repository
    assert "cp -a /app /opt/pristine/app" in verifier
    assert "chmod -R a-w /opt/pristine/tests" in verifier and "chmod -R a-w /opt/pristine\n" not in verifier


def test_f2p_filter_drops_typecheck():
    ids = [f"{ZOD_TESTS}/tf-x.test.ts::zod::r1 parses", f"{ZOD_TESTS}/tf-x.test.ts::zod:typecheck::r1 parses",
           f"{ZOD_TESTS}/tf-x.test.ts::compile-mode::r1 parses"]
    assert get_adapter("vitest").f2p_filter(ids) == [ids[0], ids[2]]


def test_vitest_adapter_paths_and_commands(zod_like):
    a = get_adapter("vitest")
    assert (a.language, a.runner) == ("typescript", "vitest") and ".ts" in a.source_suffixes
    assert a.feature_test_path(ZOD_TESTS, "a-b") == f"{ZOD_TESTS}/tf-a-b.test.ts"
    assert a.is_feature_test(f"{ZOD_TESTS}/tf-a-b.test.ts", ZOD_TESTS)
    assert not a.is_feature_test(f"{ZOD_TESTS}/string.test.ts", ZOD_TESTS)
    assert a.agent_test_command(ZOD_TESTS) == f"pnpm vitest run {ZOD_TESTS}"
    script = a.select_script(zod_like, [f"{ZOD_TESTS}/tf-a-b.test.ts"])
    assert "rsync" in script and (f"pnpm vitest run --reporter=default --reporter=/tests/tf-vitest-reporter.mjs "
                                  f"{ZOD_TESTS}/tf-a-b.test.ts") in script
    assert "compute_reward" not in script  # the sandbox reads outcomes itself


def test_full_grading_rebuilds_after_syncing_but_selected_runs_do_not(zod_like, tmp_path):
    """Some zod tests bundle the built package and refuse a build older than src; the grader must rebuild from
    the synced source before the full suite (selected feature-test runs read src directly)."""
    from dataclasses import replace as rep

    build = ["pnpm --dir packages/zod exec zshy --project tsconfig.build.json"]
    profile = rep(zod_like, grade_setup_cmds=build)
    script = (_zod_task(profile, tmp_path) / "tests" / "test.sh").read_text(encoding="utf-8")
    assert script.index("cd /opt/pristine/app") < script.index(build[0]) < script.index("pnpm vitest run")
    selected = get_adapter("vitest").select_script(profile, [f"{ZOD_TESTS}/tf-a.test.ts"])
    assert build[0] not in selected and "rsync" in selected
