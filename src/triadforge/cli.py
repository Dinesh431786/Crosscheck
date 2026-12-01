"""Command-line entry point."""

from typing import Annotated

import typer

from triadforge import __version__

app = typer.Typer(help="TriadForge: generate validated Harbor feature-development tasks.", no_args_is_help=True)


def _version_callback(value: bool) -> None:
    if value:
        typer.echo(f"triadforge {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool, typer.Option("--version", callback=_version_callback, is_eager=True, help="Show version and exit.")
    ] = False,
) -> None:
    """TriadForge command group."""
