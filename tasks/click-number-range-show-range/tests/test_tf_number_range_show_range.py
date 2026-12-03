import click
import pytest
from click.testing import CliRunner


def _context(option):
    return click.Context(click.Command("cli", params=[option]))


def _assert_help_row(result, label, help_text):
    assert result.exit_code == 0, result.output
    rows = [line.strip() for line in result.output.splitlines()]
    matching = [row for row in rows if row.startswith(label + " ")]
    assert len(matching) == 1, result.output
    assert matching[0][len(label) :].strip() == help_text


@pytest.mark.parametrize(
    ("range_type", "bounds"),
    [
        (click.IntRange, {"min": -13, "max": -5, "max_open": True}),
        (click.IntRange, {"max": 28, "clamp": True}),
        (click.FloatRange, {"min": -8.75, "min_open": True}),
        (click.FloatRange, {"min": 4.125, "max": 9.5, "clamp": True}),
    ],
)
def test_r1_show_range_attribute_and_repr(range_type, bounds):
    """`show_range` defaults to `True` and `repr()` of range types is not changed."""
    default = range_type(**bounds)
    assert default.show_range is True
    shown = range_type(**bounds, show_range=True)
    hidden = range_type(**bounds, show_range=False)
    assert shown.show_range is True
    assert hidden.show_range is False
    assert repr(shown) == repr(hidden) == repr(default)


@pytest.mark.parametrize(
    ("range_type", "bounds", "range_text"),
    [
        (click.IntRange, {"min": -8, "max": 12, "min_open": True}, "-8<x<=12"),
        (click.IntRange, {"max": -4, "max_open": True}, "x<-4"),
        (click.IntRange, {"min": 9}, "x>=9"),
        (
            click.FloatRange,
            {"min": -2.5, "max": 7.25, "min_open": True, "max_open": True},
            "-2.5<x<7.25",
        ),
        (click.FloatRange, {"min": -1.75, "min_open": True}, "x>-1.75"),
        (click.FloatRange, {"max": 2.75}, "x<=2.75"),
    ],
)
def test_r2_help_extra_omits_only_the_range(range_type, bounds, range_text):
    """Other keys are computed exactly as before: `"default"`, `"envvars"`, and `"required"`."""
    kwargs = {
        "default": 11,
        "show_default": True,
        "envvar": "TF_MEASURE",
        "show_envvar": True,
        "required": True,
    }
    other_extras = {"default": "11", "envvars": ("TF_MEASURE",), "required": "required"}
    expected_shown = dict(other_extras, range=range_text)
    for flag in ({}, {"show_range": True}):
        option = click.Option(["--measure"], type=range_type(**bounds, **flag), **kwargs)
        assert option.get_help_extra(_context(option)) == expected_shown

    hidden = click.Option(
        ["--measure"], type=range_type(**bounds, show_range=False), **kwargs
    )
    assert hidden.get_help_extra(_context(hidden)) == other_extras


@pytest.mark.parametrize(
    ("range_type", "bounds", "label", "range_text"),
    [
        (click.IntRange, {"min": -17, "max": 25}, "INTEGER RANGE", "-17<=x<=25"),
        (click.FloatRange, {"max": 8.25, "max_open": True}, "FLOAT RANGE", "x<8.25"),
    ],
)
@pytest.mark.parametrize("with_extras", [False, True], ids=["range-only", "all-extras"])
def test_r3_help_record_and_output(range_type, bounds, label, range_text, with_extras):
    """The help column of `Option.get_help_record(ctx)` and the --help output omit the range text."""
    kwargs = {}
    hidden_help = "Threshold."
    shown_help = f"Threshold.  [{range_text}]"
    if with_extras:
        kwargs = dict(
            default=2,
            show_default=True,
            envvar="TF_THRESHOLD",
            show_envvar=True,
            required=True,
        )
        hidden_help = "Threshold.  [env var: TF_THRESHOLD; default: 2; required]"
        shown_help = (
            f"Threshold.  [env var: TF_THRESHOLD; default: 2; {range_text}; required]"
        )

    for flag, expected in [({}, shown_help), ({"show_range": False}, hidden_help)]:
        option = click.Option(
            ["--threshold"], type=range_type(**bounds, **flag), help="Threshold.", **kwargs
        )
        ctx = _context(option)
        option_label = f"--threshold {label}"
        assert option.get_help_record(ctx) == (option_label, expected)
        result = CliRunner().invoke(ctx.command, ["--help"], terminal_width=100)
        _assert_help_row(result, option_label, expected)


def test_r3_level_example_keeps_default_help():
    """`get_help_record(ctx)` returns `("--level INTEGER RANGE", "Level.  [default: 1]")`."""
    option = click.Option(
        ["--level"],
        type=click.IntRange(0, 3, show_range=False),
        default=1,
        show_default=True,
        help="Level.",
    )
    ctx = _context(option)
    assert option.get_help_record(ctx) == ("--level INTEGER RANGE", "Level.  [default: 1]")
    assert option.get_help_extra(ctx) == {"default": "1"}


def _reading_command(range_type):
    @click.command()
    @click.option("--reading", type=range_type, required=True, help="Reading.")
    def cli(reading):
        click.echo(reading)

    metavar = "INTEGER RANGE" if isinstance(range_type, click.IntRange) else "FLOAT RANGE"
    _assert_help_row(
        CliRunner().invoke(cli, ["--help"], terminal_width=100),
        f"--reading {metavar}",
        "Reading.  [required]",
    )
    return cli


@pytest.mark.parametrize(
    ("range_type", "bounds", "invalid", "valid", "range_text"),
    [
        (click.IntRange, {"min": -9, "max": -2}, "-10", "-9", "-9<=x<=-2"),
        (click.IntRange, {"min": 14, "min_open": True}, "14", "15", "x>14"),
        (click.FloatRange, {"max": 6.125}, "6.25", "6.125", "x<=6.125"),
        (
            click.FloatRange,
            {"min": -3.25, "max": 3.75, "max_open": True},
            "3.75",
            "-3.25",
            "-3.25<=x<3.75",
        ),
    ],
)
def test_r4_hidden_range_still_validates(range_type, bounds, invalid, valid, range_text):
    """An out-of-range value still fails with the existing message `{value} is not in the range {range}.`."""
    cli = _reading_command(range_type(**bounds, show_range=False))
    runner = CliRunner()
    rejected = runner.invoke(cli, ["--reading", invalid])
    assert rejected.exit_code == 2
    error = f"Error: Invalid value for '--reading': {invalid} is not in the range {range_text}."
    assert error in rejected.output.splitlines()
    accepted = runner.invoke(cli, ["--reading", valid])
    assert accepted.exit_code == 0, accepted.output
    assert accepted.output.strip() == valid


@pytest.mark.parametrize(
    ("range_type", "bounds", "supplied", "expected"),
    [
        (click.IntRange, {"min": -16, "max": -7}, "-20", "-16"),
        (click.IntRange, {"max": 19}, "23", "19"),
        (click.FloatRange, {"min": 1.625}, "1.5", "1.625"),
        (click.FloatRange, {"min": -11.5, "max": -3.375}, "-2.25", "-3.375"),
    ],
)
def test_r4_hidden_range_still_clamps(range_type, bounds, supplied, expected):
    """With `clamp=True` it is still clamped to the boundary."""
    cli = _reading_command(range_type(**bounds, clamp=True, show_range=False))
    result = CliRunner().invoke(cli, ["--reading", supplied])
    assert result.exit_code == 0, result.output
    assert result.output.strip() == expected


@pytest.mark.parametrize("open_bounds", [{"min_open": True}, {"max_open": True}])
@pytest.mark.parametrize("show_range", [False, True])
def test_r4_float_range_rejects_open_clamp(open_bounds, show_range):
    """`FloatRange` still raises `TypeError` for clamp combined with open bounds."""
    # Establish that the new keyword itself is accepted before expecting a TypeError.
    click.FloatRange(-6.5, 2.25, clamp=True, show_range=show_range)
    click.FloatRange(-6.5, 2.25, show_range=show_range, **open_bounds)
    with pytest.raises(TypeError):
        click.FloatRange(-6.5, 2.25, clamp=True, show_range=show_range, **open_bounds)


def _count_command(**kwargs):
    @click.command()
    @click.option("-v", "--verbose", count=True, help="Increase log level.", **kwargs)
    def cli(verbose):
        click.echo(verbose)

    return cli


def test_r5_implicit_count_range_is_still_hidden():
    """A count option with the implicit `IntRange(min=0)` type shows no range."""
    cli = _count_command()
    (option,) = cli.params
    ctx = click.Context(cli)
    assert "range" not in option.get_help_extra(ctx)
    assert option.get_help_record(ctx) == ("-v, --verbose", "Increase log level.")
    result = CliRunner().invoke(cli, ["--help"])
    _assert_help_row(result, "-v, --verbose", "Increase log level.")
    assert option.type.show_range is True


@pytest.mark.parametrize(("upper", "flags"), [(3, "-vvvvv"), (2, "-vvvvvv"), (6, "-vvvvvvvv")])
def test_r5_explicit_count_range_help_and_clamping(upper, flags):
    """Repeated flags beyond the max are still clamped, so `-vvvvv` yields 3."""
    runner = CliRunner()
    for setting, display in [({}, True), ({"show_range": False}, False)]:
        cli = _count_command(type=click.IntRange(0, upper, clamp=True, **setting))
        expected_help = "Increase log level."
        range_text = f"0<=x<={upper}"
        if display:
            expected_help += f"  [{range_text}]"
        (option,) = cli.params
        ctx = click.Context(cli)
        assert option.get_help_extra(ctx) == ({"range": range_text} if display else {})
        assert option.get_help_record(ctx) == ("-v, --verbose", expected_help)
        _assert_help_row(runner.invoke(cli, ["--help"]), "-v, --verbose", expected_help)
        result = runner.invoke(cli, [flags])
        assert result.exit_code == 0, result.output
        assert result.output.strip() == str(upper)


@pytest.mark.parametrize(
    ("range_type", "name", "minimum", "maximum", "min_open", "max_open", "clamp"),
    [
        (click.IntRange, "integer range", -31, -12, False, False, True),
        (click.IntRange, "integer range", None, 32, False, True, False),
        (click.FloatRange, "float range", -4.625, None, True, False, False),
        (click.FloatRange, "float range", 2.125, 3.875, False, False, True),
    ],
)
@pytest.mark.parametrize("setting", [{}, {"show_range": True}, {"show_range": False}])
def test_r6_type_option_and_context_info_dict(
    range_type, name, minimum, maximum, min_open, max_open, clamp, setting
):
    """This also appears in the `type` entry of `Option.to_info_dict()` and `Context.to_info_dict()`."""
    numeric = range_type(
        minimum, maximum, min_open=min_open, max_open=max_open, clamp=clamp, **setting
    )
    expected = {
        "param_type": range_type.__name__,
        "name": name,
        "min": minimum,
        "max": maximum,
        "min_open": min_open,
        "max_open": max_open,
        "clamp": clamp,
    }
    if setting.get("show_range") is False:
        expected["show_range"] = False

    option = click.Option(["--limit"], type=numeric)
    assert numeric.to_info_dict() == expected
    assert option.to_info_dict()["type"] == expected
    params = _context(option).to_info_dict()["command"]["params"]
    (option_info,) = [param for param in params if param["name"] == "limit"]
    assert option_info["type"] == expected
    assert numeric.show_range is setting.get("show_range", True)
