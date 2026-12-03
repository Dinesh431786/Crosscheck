from datetime import timedelta

import click
import click.types
import pytest
from click.testing import CliRunner


@pytest.mark.parametrize(
    ('unit', 'timedelta_kwarg'),
    [
        ('mS', 'milliseconds'),
        ('S', 'seconds'),
        ('m', 'minutes'),
        ('h', 'hours'),
        ('D', 'days'),
        ('W', 'weeks'),
    ],
)
@pytest.mark.parametrize(
    ('number', 'amount'),
    [('37', 37), ('003', 3), ('0.125', 0.125), ('12.75', 12.75),
     ('0012.50', 12.5), ('2048', 2048), ('0.000', 0)],
)
def test_r1_each_unit_accepts_integers_and_decimals(unit, timedelta_kwarg, number, amount):
    """Check “Each component is a non-negative number immediately followed by a unit.”"""
    result = click.Duration().convert(number + unit, None, None)
    assert isinstance(result, timedelta)
    assert result == timedelta(**{timedelta_kwarg: amount})


@pytest.mark.parametrize(
    ('value', 'expected'),
    [
        ('1h30m', timedelta(hours=1, minutes=30)),
        ('0s', timedelta(0)),
        ('1MS', timedelta(milliseconds=1)),
        ('3s2H7m', timedelta(seconds=3, hours=2, minutes=7)),
        ('7m3s2H', timedelta(seconds=3, hours=2, minutes=7)),
        ('4ms6m9MS2s', timedelta(milliseconds=13, minutes=6, seconds=2)),
        ('0.25w3.5D0.125h', timedelta(weeks=0.25, days=3.5, hours=0.125)),
        ('2.75H0m1.25h', timedelta(hours=4)),
        ('8D2w7d', timedelta(days=15, weeks=2)),
        ('2W0.25s4m3D5mS6H', timedelta(weeks=2, days=3, hours=6, minutes=4,
                                        milliseconds=255)),
    ],
)
def test_r1_components_sum_in_any_order(value, expected):
    """Check “The result is the sum of all components, and a unit may repeat”."""
    result = click.Duration().convert(value, None, None)
    assert isinstance(result, timedelta)
    assert result == expected


@pytest.mark.parametrize(
    ('value', 'seconds'),
    [('90', 90), ('1.5', 1.5), ('0073', 73), ('0.0625', 0.0625), ('\t012.375\n', 12.375)],
)
def test_r2_unitless_strings_mean_seconds(value, seconds):
    """Check “A string consisting only of a number with no unit means that many seconds”."""
    assert click.Duration().convert(value, None, None) == timedelta(seconds=seconds)


@pytest.mark.parametrize(
    ('value', 'expected'),
    [
        ('  2m ', timedelta(minutes=2)),
        ('\t 4m8.25s\n', timedelta(minutes=4, seconds=8.25)),
        ('\n7D25Ms\t', timedelta(days=7, milliseconds=25)),
    ],
)
def test_r2_ignores_only_surrounding_whitespace(value, expected):
    """Check “Leading and trailing whitespace around the whole string is ignored”."""
    assert click.Duration().convert(value, None, None) == expected


@pytest.mark.parametrize('value', ['1h30', '1h 30m', '3ms7.25', '2W15d04', '1\ts', '4m\n8s'])
def test_r2_rejects_unitless_parts_and_internal_whitespace(value):
    """Check “A unit-less number mixed with unit components is invalid” and “Whitespace inside the string is not allowed”."""
    duration = click.Duration()
    with pytest.raises(click.BadParameter) as error:
        duration.convert(value, None, None)
    assert error.value.message == f'{value!r} is not a valid duration.'


def test_r3_preserves_timedelta_identity():
    """Check “A `datetime.timedelta` is returned unchanged; the result is the identical object.”"""
    value = timedelta(days=2, microseconds=17)
    assert click.Duration().convert(value, None, None) is value


@pytest.mark.parametrize('value', [90, 43, 0, 12.375, 0.03125])
def test_r3_numeric_inputs_mean_seconds(value):
    """Check “An `int` or `float` that is not a `bool` is interpreted as seconds”."""
    assert click.Duration().convert(value, None, None) == timedelta(seconds=value)


@pytest.mark.parametrize(
    'value',
    [
        'abc', '5x', '', '   ', 'h', '-5s', '.5h', True,
        ' 7q\t', '\t\n', '2dhrs', '4m-3s', '+6w', '8.s', '.25', '3.',
        '-4', '+9.5', '3e2', '2e3s', '1.2.3s', '1_2m', '٢m', '1.５s',
        '2m,4s', '2m4sm', False, b'17s', None, [8],
    ],
)
def test_r4_invalid_input_preserves_original_repr(value):
    """Check “raising `click.BadParameter` with the message `{value!r} is not a valid duration.`”."""
    duration = click.Duration()
    with pytest.raises(click.BadParameter) as error:
        duration.convert(value, None, None)
    assert error.value.message == f'{value!r} is not a valid duration.'


@pytest.mark.parametrize(
    'value',
    ['9999999999999w', '1000000000d', '800000000d300000000d', '86400000000000',
     86_400_000_000_000, 1e100],
)
def test_r4_overflow_is_a_bad_parameter(value):
    """Check “It also covers any value too large to be represented as a `timedelta`”."""
    duration = click.Duration()
    with pytest.raises(click.BadParameter) as error:
        duration.convert(value, None, None)
    assert error.value.message == f'{value!r} is not a valid duration.'


@pytest.mark.parametrize('value', ['abc', ' 6sXYZ ', '3m 5s'])
def test_r4_cli_error_reports_the_option(value):
    """Check “the command exits with code 2” and “Error: Invalid value for '--timeout'”."""
    @click.command()
    @click.option('--timeout', type=click.Duration())
    def cli(timeout):
        pytest.fail('The command callback should not run for an invalid timeout.')

    result = CliRunner().invoke(cli, ['--timeout', value])
    assert result.exit_code == 2, result.output
    assert f"Error: Invalid value for '--timeout': {value!r} is not a valid duration." in result.output


def test_r5_public_class_metadata():
    """Check “The type's `name` attribute is `"duration"`”, its info dict, and its repr."""
    duration = click.Duration()
    assert click.types.Duration is click.Duration
    assert isinstance(duration, click.ParamType)
    assert click.Duration.name == 'duration'
    assert duration.name == 'duration'
    assert duration.to_info_dict() == {'param_type': 'Duration', 'name': 'duration'}
    assert repr(duration) == 'Duration'


def test_r5_help_shows_duration_metavar():
    """Check “an option using it shows the metavar `DURATION` in help output”."""
    @click.command()
    @click.option('--timeout', type=click.Duration())
    def cli(timeout):
        pass

    result = CliRunner().invoke(cli, ['--help'])
    assert result.exit_code == 0, result.output
    assert '--timeout DURATION' in result.output


@pytest.mark.parametrize(
    ('default', 'expected_seconds'),
    [('4m125MS', 240.125), (' 9.75 ', 9.75), (timedelta(minutes=8, seconds=7), 487.0),
     (137, 137.0), (2.625, 2.625)],
)
def test_r3_r6_converts_option_defaults(default, expected_seconds):
    """Check “This lets defaults be written” and “String defaults are converted like command-line input.”"""
    @click.command()
    @click.option('--timeout', type=click.Duration(), default=default)
    def cli(timeout):
        click.echo(timeout.total_seconds())

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0, result.output
    assert result.output == f'{expected_seconds}\n'


def test_r6_multiple_option_converts_every_occurrence():
    """Check “The type works for options and arguments in the usual ways: with `multiple=True`”."""
    @click.command()
    @click.option('--retain', type=click.Duration(), multiple=True)
    def cli(retain):
        for interval in retain:
            click.echo(interval.total_seconds())

    result = CliRunner().invoke(cli, ['--retain', '11m7s', '--retain', '2.125', '--retain', '500Ms'])
    assert result.exit_code == 0, result.output
    assert result.output == '667.0\n2.125\n0.5\n'


def test_r6_nargs_argument_converts_every_value():
    """Check “The type works for options and arguments in the usual ways” with `nargs`."""
    @click.command()
    @click.argument('intervals', type=click.Duration(), nargs=3)
    def cli(intervals):
        for interval in intervals:
            click.echo(interval.total_seconds())

    result = CliRunner().invoke(cli, ['5m2.5s', '7.125', '2H3h'])
    assert result.exit_code == 0, result.output
    assert result.output == '302.5\n7.125\n18000.0\n'


def test_r6_envvar_value_is_converted():
    """Check “with values taken from environment variables or `default_map`”."""
    @click.command()
    @click.option('--interval', type=click.Duration(), envvar='CLICK_TEST_DURATION_INTERVAL')
    def cli(interval):
        click.echo(interval.total_seconds())

    result = CliRunner().invoke(cli, [], env={'CLICK_TEST_DURATION_INTERVAL': ' 3M750mS '})
    assert result.exit_code == 0, result.output
    assert result.output == '180.75\n'


def test_r6_default_map_value_is_converted():
    """Check “with values taken from environment variables or `default_map`”."""
    @click.command()
    @click.option('--interval', type=click.Duration())
    def cli(interval):
        click.echo(interval.total_seconds())

    result = CliRunner().invoke(cli, [], default_map={'interval': '9s2m9s'})
    assert result.exit_code == 0, result.output
    assert result.output == '138.0\n'


def test_r6_absent_option_and_optional_argument_are_none():
    """Check “When no value is given and there is no default, the parameter value is `None`”."""
    @click.command()
    @click.option('--timeout', type=click.Duration())
    @click.argument('interval', type=click.Duration(), required=False)
    def cli(timeout, interval):
        assert timeout is None
        assert interval is None
        click.echo('called')

    result = CliRunner().invoke(cli, [])
    assert result.exit_code == 0, result.output
    assert result.output == 'called\n'


@pytest.mark.parametrize(
    ('value', 'expected_seconds'),
    [('30s', 30.0), (' 8m3.25S500ms ', 483.75)],
)
def test_r6_cli_option_converts_explicit_value(value, expected_seconds):
    """Check “The type works for options and arguments in the usual ways”."""
    @click.command()
    @click.option('--timeout', type=click.Duration())
    def cli(timeout):
        assert isinstance(timeout, timedelta)
        click.echo(timeout.total_seconds())

    result = CliRunner().invoke(cli, ['--timeout', value])
    assert result.exit_code == 0, result.output
    assert result.output == f'{expected_seconds}\n'
