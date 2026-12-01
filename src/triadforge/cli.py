"""Command-line entry point."""

from pathlib import Path
from typing import Annotated

import typer

from triadforge import __version__

app = typer.Typer(help="TriadForge: generate validated Harbor feature-development tasks.", no_args_is_help=True)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"triadforge {__version__}")
        raise typer.Exit()


@app.command()
def baseline(
    profile: Annotated[Path, typer.Option(help="Repository profile YAML.")] = Path("profiles/click.yaml"),
    runs: Annotated[int, typer.Option(help="How many full-suite runs.")] = 3,
    workdir: Annotated[Path, typer.Option(help="Scratch directory for images and runs.")] = Path(".work"),
    out: Annotated[Path, typer.Option(help="Where to write the report.")] = Path("runs/baseline.json"),
) -> None:
    """S0: run the repository's own suite at the base commit; every test must pass every time."""
    from triadforge.profile import load_profile
    from triadforge.sandbox import Sandbox
    from triadforge.stages.baseline import run_baseline

    report = run_baseline(Sandbox(load_profile(profile), workdir), runs=runs)
    report.save(out)
    typer.echo(
        f"baseline: {len(report.p2p)} stable passing, {len(report.flaky)} flaky, "
        f"{len(report.failures)} failing over {report.runs} runs -> {out}"
    )
    if not report.all_passed:
        raise typer.Exit(code=1)


@app.callback()
def main(
    version: Annotated[
        bool, typer.Option("--version", callback=_version_callback, is_eager=True, help="Show version and exit.")
    ] = False,
) -> None:
    """TriadForge command group."""
