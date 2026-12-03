"""Command-line entry point."""

from pathlib import Path
from typing import Annotated

import typer

from crosscheck import __version__

app = typer.Typer(help="CrossCheck: generate validated Harbor feature-development tasks.", no_args_is_help=True)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"crosscheck {__version__}")
        raise typer.Exit()


@app.command()
def baseline(
    profile: Annotated[Path, typer.Option(help="Repository profile YAML.")] = Path("profiles/click.yaml"),
    runs: Annotated[int, typer.Option(help="How many full-suite runs.")] = 3,
    workdir: Annotated[Path, typer.Option(help="Scratch directory for images and runs.")] = Path(".work"),
    out: Annotated[Path, typer.Option(help="Where to write the report.")] = Path("runs/baseline.json"),
) -> None:
    """S0: run the repository's own suite at the base commit; every test must pass every time."""
    from crosscheck.profile import load_profile
    from crosscheck.sandbox import Sandbox
    from crosscheck.stages.baseline import run_baseline

    report = run_baseline(Sandbox(load_profile(profile), workdir), runs=runs)
    report.save(out)
    typer.echo(
        f"baseline: {len(report.p2p)} stable passing, {len(report.flaky)} flaky, "
        f"{len(report.failures)} failing over {report.runs} runs -> {out}"
    )
    if not report.all_passed:
        raise typer.Exit(code=1)


@app.command()
def generate(
    profile: Annotated[Path, typer.Option(help="Repository profile YAML.")] = Path("profiles/click.yaml"),
    models: Annotated[Path, typer.Option(help="Model settings YAML.")] = Path("profiles/models.yaml"),
    seeds: Annotated[Path, typer.Option(help="Issue snapshot JSON.")] = Path("seeds/click-issues.json"),
    n: Annotated[int, typer.Option("--n", help="Candidates to build.")] = 8,
    ship: Annotated[int, typer.Option(help="Tasks to ship.")] = 5,
    run_id: Annotated[str, typer.Option(help="Run id (resumes if it exists).")] = "clean",
    workers: Annotated[int, typer.Option(help="Candidates processed in parallel.")] = 2,
    llm_seeds: Annotated[int, typer.Option(help="Extra LLM-proposed seeds.")] = 6,
    replay: Annotated[bool, typer.Option(help="Serve every LLM call from the recorded cache; no live calls.")] = False,
    workdir: Annotated[Path, typer.Option(help="Scratch directory.")] = Path(".work"),
    ship_dir: Annotated[Path, typer.Option(help="Where shipped task packages go.")] = Path("tasks"),
    cache: Annotated[Path, typer.Option(help="Recorded LLM responses; an empty directory makes every call live.")]
        = Path("cache/llm"),
) -> None:
    """Run the factory end to end: seeds -> specs -> blind roles -> consensus -> gates -> Harbor -> ship."""
    from crosscheck.factory import LiveFactory, load_models
    from crosscheck.llm.client import make_client
    from crosscheck.pipeline import generate as run_generate
    from crosscheck.profile import load_profile

    repo_profile = load_profile(profile)
    run_dir = Path("runs") / run_id
    llm = make_client(cache_dir=cache, ledger_path=workdir / "llm-ledger.jsonl", replay=replay)
    factory = LiveFactory(
        repo_profile, workdir, run_dir, llm, models=load_models(models), seeds_path=seeds, ship_dir=ship_dir,
        repo_slug=repo_profile.url.removeprefix("https://github.com/"), llm_seeds=llm_seeds,
    )
    summary = run_generate(factory, run_dir, n_candidates=n, n_ship=ship, workers=workers)
    typer.echo(f"status={summary.status} shipped={len(summary.shipped)} {summary.shipped}")
    typer.echo(f"funnel={summary.funnel}")
    typer.echo(f"cost={summary.cost}")
    for candidate, reason in sorted(summary.dropped.items()):
        typer.echo(f"  dropped {candidate}: {reason[:140]}")


@app.command()
def validate(
    tasks_dir: Annotated[Path, typer.Argument(help="Directory of task packages.")] = Path("tasks"),
    profile: Annotated[Path, typer.Option(help="Repository profile YAML.")] = Path("profiles/click.yaml"),
    repeats: Annotated[int, typer.Option(help="Harbor nop/oracle attempts per task.")] = 3,
    out: Annotated[Path, typer.Option(help="Where validation reports go.")] = Path("validation"),
    workdir: Annotated[Path, typer.Option(help="Scratch directory.")] = Path(".work"),
) -> None:
    """Re-check every task package with no LLM calls: nop=0.0 and oracle=1.0 on every attempt,
    mechanical mutation, leakage and harbor lint."""
    from crosscheck.profile import load_profile
    from crosscheck.sandbox import Sandbox
    from crosscheck.validate import validate_task

    repo_profile = load_profile(profile)
    sandbox = Sandbox(repo_profile, workdir / "sandbox")
    tasks = sorted(p.parent for p in Path(tasks_dir).glob("*/task.toml"))
    if not tasks:
        typer.echo(f"no task packages under {tasks_dir}")
        raise typer.Exit(code=1)
    failures = 0
    for task_dir in tasks:
        report = validate_task(task_dir, out, repo_profile, sandbox, workdir / "repos", repeats=repeats)
        gates = " ".join(f"{g.gate}={'ok' if g.passed else 'FAIL'}({g.score})" for g in report.gates)
        typer.echo(f"{'OK  ' if report.ok else 'FAIL'} {task_dir.name}: nop={report.nop} oracle={report.oracle} {gates}")
        failures += not report.ok
    typer.echo(f"{len(tasks) - failures}/{len(tasks)} tasks valid; reports in {out}/")
    if failures:
        raise typer.Exit(code=1)


@app.command()
def report(
    run_id: Annotated[str, typer.Option(help="Run id under runs/.")] = "clean",
    tasks_dir: Annotated[Path, typer.Option("--tasks", help="Shipped task packages.")] = Path("tasks"),
    validation: Annotated[Path, typer.Option(help="Validation reports directory.")] = Path("validation"),
    models: Annotated[Path, typer.Option(help="Model settings YAML.")] = Path("profiles/models.yaml"),
    out: Annotated[Path, typer.Option(help="HTML report path.")] = Path("reports/factory-report.html"),
    workdir: Annotated[Path, typer.Option(help="Scratch directory (cost ledger).")] = Path(".work"),
    readme: Annotated[Path | None, typer.Option(help="Also regenerate a results block in this README.")] = None,
    marker: Annotated[str, typer.Option(help="README block to regenerate: <!-- MARKER:START/END -->.")] = "RESULTS",
    profile: Annotated[Path, typer.Option(help="Repository profile YAML (names the repository).")]
        = Path("profiles/click.yaml"),
) -> None:
    """Write per-task evidence dossiers and the factory report (no LLM calls)."""
    from crosscheck.profile import load_profile
    from crosscheck.report import collect, render_report, update_readme_results, write_dossier

    repo_profile = load_profile(profile)
    data = collect(Path("runs") / run_id, tasks_dir, validation_dir=validation,
                   ledger_path=workdir / "llm-ledger.jsonl", models_path=models,
                   repo_label=f"{repo_profile.name} {repo_profile.tag}")
    data["report"] = Path(out).as_posix()
    for task in data["tasks"]:
        if (tasks_dir / task["task_name"]).exists():
            write_dossier(tasks_dir / task["task_name"], task)
    render_report(data, out)
    typer.echo(f"report: {out} ({len(data['tasks'])} tasks, status {data['status']})")
    if readme is not None:
        updated = update_readme_results(readme, data, marker=marker)
        typer.echo(f"readme: {readme} {'updated' if updated else 'has no RESULTS markers; unchanged'}")


@app.command()
def solve(
    tasks_dir: Annotated[Path, typer.Argument(help="Directory of task packages.")] = Path("tasks"),
    models: Annotated[str, typer.Option(help="Comma-separated LiteLLM model strings.")] =
        "anthropic/claude-sonnet-5-5,anthropic/claude-haiku-5-5",
    out: Annotated[Path, typer.Option(help="Where results and the experiment's own cost ledger go.")] =
        Path("experiments/solvers"),
    profile: Annotated[Path, typer.Option(help="Repository profile YAML of the tasks.")] = Path("profiles/click.yaml"),
) -> None:
    """Experiment: more solver agents attempt every shipped task once (instruction only); each failure is
    judged fair or unfair. Measures difficulty; the tasks are not changed. Spend goes to <out>/llm-ledger.jsonl,
    never into a factory run's ledger."""
    from crosscheck.experiments import solver_experiment
    from crosscheck.factory import track_agent_spend
    from crosscheck.gates.solvers import make_llm_judge
    from crosscheck.llm.client import make_client
    from crosscheck.profile import load_profile
    from crosscheck.stages.authoring import model_settings

    llm = make_client(cache_dir=Path("cache/llm"), ledger_path=Path(out) / "llm-ledger.jsonl")
    names = [m.strip() for m in models.split(",") if m.strip()]
    tasks = sorted(p.parent for p in Path(tasks_dir).glob("*/task.toml"))
    result = solver_experiment(
        tasks, names, out, judge_factory=lambda bundle: make_llm_judge(llm, bundle), settings_fn=model_settings,
        on_trials=lambda model, trials: track_agent_spend(llm, "agent:experiment_solver", model, trials),
        profile=load_profile(profile))
    for model in names:
        rate, mean = result["solve_rate"][model], result["mean_reward"][model]
        if rate is None:
            typer.echo(f"{model}: no trial produced a reward (see the trials' exception.txt)")
        else:
            typer.echo(f"{model}: solved {rate:.0%} of the tasks it attempted, mean reward {mean:.2f}")
    typer.echo(f"results: {out}/solver-experiment.json")


@app.command()
def seeds(
    repo: Annotated[str, typer.Option(help="GitHub repository, owner/name.")],
    out: Annotated[Path, typer.Option(help="Where the issue snapshot (JSON) goes.")],
) -> None:
    """Snapshot a repository's open issues for seeding, each flagged when a pull request references it
    (public GitHub API, no LLM calls). Issues with a linked pull request are not used as seeds."""
    from crosscheck.stages import seeds as seeds_mod

    found = seeds_mod.snapshot_issues(repo, out)
    typer.echo(f"{out}: {len(found)} open issues without a linked pull request")


@app.command()
def reprice(
    ledger: Annotated[Path, typer.Argument(help="Cost ledger (JSON lines).")] = Path(".work/llm-ledger.jsonl"),
) -> None:
    """Recompute every recorded cost with the current price table (no LLM calls); the first recorded
    figure stays in each entry as cost_usd_recorded."""
    from crosscheck.llm.client import reprice_ledger

    before, after = reprice_ledger(ledger)
    typer.echo(f"{ledger}: ${before:.2f} -> ${after:.2f}")


@app.callback()
def main(
    version: Annotated[
        bool, typer.Option("--version", callback=_version_callback, is_eager=True, help="Show version and exit.")
    ] = False,
) -> None:
    """CrossCheck command group."""
