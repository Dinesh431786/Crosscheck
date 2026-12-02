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
