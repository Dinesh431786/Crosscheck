from datetime import timedelta

import pytest

import click
from click import types
from click.testing import CliRunner


def test_r1_public_type_and_metadata():
    """“click.Duration is a ParamType subclass importable from the top-level click package and from click.types.”"""
    assert click.Duration is types.Duration
    assert issubclass(click.Duration, click.ParamType)
    duration = click.Duration()
    assert duration.name == "duration"
    assert duration.to_info_dict() == {"param_type": "Duration", "name": "duration"}


def test_r1_implicit_option_metavar():
    """“with no explicit metavar the help metavar is DURATION”"""
    @click.command()
    @click.option("--timeout", type=click.Duration())
    def cli(timeout):
        pass

    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0, result.output
    assert any(line.lstrip().startswith("--timeout DURATION") for line in result.output.splitlines())


@pytest.mark.parametrize(
    ("value", "seconds"),
    [
        ("2.5", 2.5),
        ("0", 0),
        ("17", 17),
        ("0074", 74),
        ("0008.2500", 8.25),
        ("12.0625", 12.0625),
        ("0.125", 0.125),
        ("0.000001", 0.000001),
        ("5401.875", 5401.875),
        ("005.000", 5),
        ("\t 61.25\r\n", 61.25),
        ("\u20039.625\u00a0", 9.625),
    ],
)
def test_r2_bare_numbers_are_seconds(value, seconds):
    """“The stripped string must be either (a) a bare number, interpreted as seconds, or (b) one or more <number><unit> components concatenated with no separators.”"""
    assert click.Duration().convert(value, None, None) == timedelta(seconds=seconds)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("250ms", timedelta(milliseconds=250)),
        ("0s", timedelta(0)),
        ("3D", timedelta(days=3)),
        ("0.25d", timedelta(hours=6)),
        ("2.125D", timedelta(days=2, hours=3)),
        ("07h", timedelta(hours=7)),
        ("3.25H", timedelta(hours=3, minutes=15)),
        ("0.125h", timedelta(minutes=7, seconds=30)),
        ("073M", timedelta(minutes=73)),
        ("2.75m", timedelta(minutes=2, seconds=45)),
        ("0.025M", timedelta(seconds=1, milliseconds=500)),
        ("013S", timedelta(seconds=13)),
        ("6.125s", timedelta(seconds=6, milliseconds=125)),
        ("0.001S", timedelta(milliseconds=1)),
        ("0035mS", timedelta(milliseconds=35)),
        ("1250Ms", timedelta(seconds=1, milliseconds=250)),
        ("0.125MS", timedelta(microseconds=125)),
        ("  \t002.50mS\n", timedelta(microseconds=2500)),
    ],
)
def test_r2_single_component_units(value, expected):
    """“Units are d (days), h (hours), m (minutes), s (seconds) and ms (milliseconds), matched case-insensitively”"""
    assert click.Duration().convert(value, None, None) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("1d2h3m4s", timedelta(days=1, hours=2, minutes=3, seconds=4)),
        ("7s3m2d4h125ms", timedelta(days=2, hours=4, minutes=3, seconds=7, milliseconds=125)),
        ("13m2H6m", timedelta(hours=2, minutes=19)),
        ("4h2H0.5h", timedelta(hours=6, minutes=30)),
        ("2d8s0.5D", timedelta(days=2, hours=12, seconds=8)),
        ("3s125mS4S375MS", timedelta(seconds=7, milliseconds=500)),
        ("3m4ms5M6Ms", timedelta(minutes=8, milliseconds=10)),
        ("800ms750ms", timedelta(seconds=1, milliseconds=550)),
        ("0.25s1.25m0.5h0.125d2.5ms", timedelta(hours=3, minutes=31, seconds=15, microseconds=252500)),
        ("0d0h0m0s0ms", timedelta(0)),
        ("0003m0004S0005ms", timedelta(minutes=3, seconds=4, milliseconds=5)),
        ("\n\t64S01m2.25MS\u00a0", timedelta(minutes=2, seconds=4, microseconds=2250)),
        ("0.5Ms0.25mS0.125MS", timedelta(microseconds=875)),
        ("95m2s1h", timedelta(hours=2, minutes=35, seconds=2)),
        ("6ms5s4m3h2d1ms", timedelta(days=2, hours=3, minutes=4, seconds=5, milliseconds=7)),
        ("0.000001s0.001MS", timedelta(microseconds=2)),
    ],
)
def test_r2_components_sum_in_any_order_and_may_repeat(value, expected):
    """“Components may appear in any order and a unit may repeat; the result is the sum of all components”"""
    assert click.Duration().convert(value, None, None) == expected


@pytest.mark.parametrize("value", [0, 37, 86405, 0.0, 0.125, 7.875, 1234.625, 0.000001])
def test_r3_numeric_values_are_seconds(value):
    """“An int or float (not bool) is interpreted as a number of seconds and converted to the equivalent timedelta.”"""
    assert click.Duration().convert(value, None, None) == timedelta(seconds=value)


def test_r3_timedelta_preserves_identity():
    """“a datetime.timedelta instance is returned unchanged (the same object)”"""
    value = timedelta(days=1, seconds=73, microseconds=456)
    assert click.Duration().convert(value, None, None) is value


@pytest.mark.parametrize(
    "value",
    [
        "", " \t\r\n", "5x", "5w", "h", "1h30", "1h 30m", "-5s", "abc",
        " \t7qq\n", "2h15min", "3H2M7q", "2ns", "4MSs", "s3m",
        "14m25", "1ms2.5", "2 h", "5m\t2s", "3h\n4m", "6s,2ms", "1h:3m",
        ".5", "1.", "+1", "-1", ".75h", "8.s", "+7ms", "2h-3m", "2h+3m",
        "3e2", "2e1s", "1_000", "2.3.4s", "1,5s", "８", "٣m", "1.٢s",
        "PT1H", "01:02:03", "4y", "6mo", "\t+x\n",
    ],
)
def test_r4_invalid_strings_report_original_value(value):
    """“Invalid input fails through the standard ParamType.fail / BadParameter flow with the message {value!r} is not a valid duration.”"""
    duration = click.Duration()
    with pytest.raises(click.BadParameter) as exc_info:
        duration.convert(value, None, None)
    assert str(exc_info.value) == f"{value!r} is not a valid duration."


@pytest.mark.parametrize("value", [True, False, None, b"12s", ["2s"], {"s": 2}])
def test_r4_unsupported_types_raise_bad_parameter(value):
    """“raises click.BadParameter with message {value!r} is not a valid duration. otherwise.”"""
    duration = click.Duration()
    with pytest.raises(click.BadParameter) as exc_info:
        duration.convert(value, None, None)
    assert str(exc_info.value) == f"{value!r} is not a valid duration."


@pytest.mark.parametrize("value", ["abc", " 4s3. ", "7h 8m", "2h19"])
def test_r4_cli_reports_invalid_option(value):
    """“invoking a command with option --timeout of type click.Duration() as --timeout abc exits with code 2”"""
    @click.command()
    @click.option("--timeout", type=click.Duration())
    def cli(timeout):
        pass

    result = CliRunner().invoke(cli, ["--timeout", value])
    assert result.exit_code == 2, result.output
    assert f"Error: Invalid value for '--timeout': {value!r} is not a valid duration." in result.output


@pytest.mark.parametrize("source", ["cli", "env", "default_map", "default"])
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("1m", timedelta(minutes=1)),
        (" 2m7.25S12mS2m ", timedelta(minutes=4, seconds=7, milliseconds=262)),
        ("009.375", timedelta(seconds=9, milliseconds=375)),
        ("0.25D7H", timedelta(hours=13)),
        ("7mS15MS", timedelta(milliseconds=22)),
    ],
)
def test_r5_strings_convert_from_each_option_source(source, value, expected):
    """“values from the command line, environment variables, default_map, and Option.default are all converted by the same rules.”"""
    received = []
    envvar = "CLICK_TF_DURATION_TEST_TIMEOUT"

    @click.command()
    @click.option(
        "--timeout", type=click.Duration(), envvar=envvar,
        default=value if source == "default" else None,
    )
    def cli(timeout):
        received.append(timeout)

    result = CliRunner().invoke(
        cli,
        ["--timeout", value] if source == "cli" else [],
        env={envvar: value if source == "env" else None},
        default_map={"timeout": value} if source == "default_map" else None,
    )
    assert result.exit_code == 0, result.output
    assert received == [expected]


@pytest.mark.parametrize("value", [timedelta(seconds=73, microseconds=42), 118, 4.625])
@pytest.mark.parametrize("source", ["default_map", "default"])
def test_r5_non_string_defaults_use_conversion_rules(source, value):
    """“values from the command line, environment variables, default_map, and Option.default are all converted by the same rules.”"""
    received = []

    @click.command()
    @click.option("--timeout", type=click.Duration(), default=value if source == "default" else None)
    def cli(timeout):
        received.append(timeout)

    result = CliRunner().invoke(
        cli, [], default_map={"timeout": value} if source == "default_map" else None
    )
    assert result.exit_code == 0, result.output
    if isinstance(value, timedelta):
        assert len(received) == 1
        assert received[0] is value
    else:
        assert received == [timedelta(seconds=value)]


def test_r5_optional_option_without_default_yields_none():
    """“an omitted optional option with no default yields None.”"""
    received = []

    @click.command()
    @click.option("--timeout", type=click.Duration())
    def cli(timeout):
        received.append(timeout)

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0, result.output
    assert received == [None]


@pytest.mark.parametrize(
    ("value", "expected"),
    [("11s4m", timedelta(minutes=4, seconds=11)), ("5.125MS", timedelta(microseconds=5125))],
)
def test_r5_argument_conversion(value, expected):
    """“It also works for click.Argument”"""
    received = []

    @click.command()
    @click.argument("interval", type=click.Duration())
    def cli(interval):
        received.append(interval)

    result = CliRunner().invoke(cli, [value])
    assert result.exit_code == 0, result.output
    assert received == [expected]


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        (("9.25", "2MS3mS", "10s4m"), (timedelta(seconds=9.25), timedelta(milliseconds=5), timedelta(minutes=4, seconds=10))),
        (("3H", "0.0625m"), (timedelta(hours=3), timedelta(seconds=3.75))),
    ],
)
def test_r5_multiple_option_produces_tuple(values, expected):
    """“with multiple=True (yielding a tuple of timedelta).”"""
    received = []

    @click.command()
    @click.option("--retry-after", type=click.Duration(), multiple=True)
    def cli(retry_after):
        received.append(retry_after)

    args = [part for value in values for part in ("--retry-after", value)]
    result = CliRunner().invoke(cli, args)
    assert result.exit_code == 0, result.output
    assert received == [expected]
