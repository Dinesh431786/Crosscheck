"""Feature tests for IntRange(step=...) — TriadForge golden fixture (hand-written)."""

import click
import pytest
from click.testing import CliRunner


def _cli(**range_kwargs):
    @click.command()
    @click.option("--n", type=click.IntRange(**range_kwargs))
    def cli(n):
        click.echo(f"n={n}")

    return cli


def test_r1_accepts_values_on_step_from_min():
    """R1: a value that is a whole number of steps from min is accepted."""
    result = CliRunner().invoke(_cli(min=1, max=20, step=3), ["--n", "7"])
    assert result.exit_code == 0
    assert "n=7" in result.output


def test_r2_rejects_off_step_value_with_message():
    """R2: an off-step value fails with the exact message."""
    result = CliRunner().invoke(_cli(min=1, max=20, step=3), ["--n", "8"])
    assert result.exit_code == 2
    assert "8 is not a multiple of 3 from 1." in result.output


def test_r2_base_is_zero_without_min():
    """R2: without min, steps are counted from 0."""
    range_type = click.IntRange(step=5)
    assert range_type.convert("15", None, None) == 15
    with pytest.raises(click.BadParameter, match="7 is not a multiple of 5 from 0."):
        range_type.convert("7", None, None)


def test_r3_non_positive_step_rejected():
    """R3: step must be a positive integer."""
    with pytest.raises(ValueError):
        click.IntRange(step=0)
