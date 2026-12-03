import json

from tests.conftest import make_golden_bundle
from crosscheck.experiments import solver_experiment
from crosscheck.harbor_runner import HarborRun
from crosscheck.package import write_task


def _tasks(tmp_path, profile):
    dirs = []
    for slug in ("alpha-feature", "beta-feature"):
        bundle = make_golden_bundle(p2p=["tests/test_basic.py::p"])
        bundle.slug = bundle.spec.slug = slug
        dirs.append(write_task(bundle, profile, tmp_path / "tasks"))
    return dirs


def test_solver_experiment_measures_each_model_on_each_task(tmp_path, click_profile):
    rewards = {"strong": 1.0, "weak": 0.25}
    judged = []

    def run(task_dir, agent, out_dir, k=1, model=None, env=None, agent_kwargs=None, timeout=0):
        return HarborRun(agent=agent, rewards=[rewards[model]], job_dir=out_dir, trial_dirs=[])

    def judge_for(bundle):
        def judge(model, harbor_run):
            judged.append((bundle.slug, model))
            return {"verdict": "solver_wrong", "explanation": "missed R2"}
        return judge

    result = solver_experiment(_tasks(tmp_path, click_profile), ["strong", "weak"], tmp_path / "out",
                               run_fn=run, judge_factory=judge_for)
    assert result["solve_rate"] == {"strong": 1.0, "weak": 0.0}
    assert result["mean_reward"] == {"strong": 1.0, "weak": 0.25}
    assert sorted(judged) == [("alpha-feature", "weak"), ("beta-feature", "weak")]  # only failures are judged
    task = result["tasks"]["click-alpha-feature"]
    assert task["rewards"] == {"strong": 1.0, "weak": 0.25} and task["difficulty"] == "medium"
    assert task["rulings"][0]["verdict"] == "solver_wrong"
    saved = json.loads((tmp_path / "out" / "solver-experiment.json").read_text(encoding="utf-8"))
    assert saved["solve_rate"] == result["solve_rate"]


def test_missing_reward_counts_as_unsolved(tmp_path, click_profile):
    def run(task_dir, agent, out_dir, k=1, model=None, env=None, agent_kwargs=None, timeout=0):
        return HarborRun(agent=agent, rewards=[], job_dir=out_dir, trial_dirs=[])  # the trial crashed

    result = solver_experiment(_tasks(tmp_path, click_profile)[:1], ["m"], tmp_path / "out", run_fn=run)
    assert result["solve_rate"] == {"m": None} and result["mean_reward"] == {"m": None}  # no result is not 0%


def test_solver_experiment_reads_feature_tests_through_the_profile_adapter(tmp_path, click_profile):
    """On a vitest repository the judge must see the hidden .test.ts file, not an empty test set."""
    from dataclasses import replace

    zod = replace(click_profile, name="zod", adapter="vitest", test_dir="packages/zod/src/v4/classic/tests",
                  test_config=None, test_deps=[])
    bundle = replace(make_golden_bundle(p2p=[]), test_files={f"{zod.test_dir}/tf-intrange-step.test.ts": "x\n"})
    task = write_task(bundle, zod, tmp_path / "tasks")
    seen = []

    def run(task_dir, agent, out_dir, k=1, model=None, env=None, agent_kwargs=None, timeout=0):
        return HarborRun(agent=agent, rewards=[0.5], job_dir=out_dir, trial_dirs=[])

    def judge_for(b):
        seen.append(sorted(b.test_files))
        return lambda model, harbor_run: {"verdict": "solver_wrong", "explanation": "x"}

    solver_experiment([task], ["m"], tmp_path / "out", run_fn=run, judge_factory=judge_for, profile=zod)
    assert seen == [[f"{zod.test_dir}/tf-intrange-step.test.ts"]]
