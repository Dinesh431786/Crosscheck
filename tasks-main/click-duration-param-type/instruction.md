# Add a click.Duration parameter type that parses time spans into timedelta

## Context

Many CLIs accept timeouts, intervals or retention periods such as `--timeout 30s`, `--retain 2w` or `--interval 1h30m`. Today each project writes its own ParamType for this, and they all behave slightly differently. A built-in `click.Duration` type should convert such human-friendly strings into `datetime.timedelta` consistently. It should also integrate with Click's normal error reporting, help metavars and info-dict introspection.

## Requirements

R1. `click.Duration()` converts a string into a `datetime.timedelta`. The string is one or more concatenated components with no whitespace between them. Each component is a non-negative number immediately followed by a unit. A number is one or more ASCII digits, optionally followed by `.` and one or more digits: `5`, `1.5` and `0.25` are valid numbers, while `.5`, `5.`, `-5` and `+5` are not. The units are `ms` (milliseconds), `s` (seconds), `m` (minutes), `h` (hours), `d` (days) and `w` (weeks). Unit letters are case-insensitive, so `1H`, `1MS` and `1Ms` are accepted. Components may appear in any order. The result is the sum of all components, and a unit may repeat (`1h1h` equals two hours).
R2. A string consisting only of a number with no unit means that many seconds: `"90"` gives `timedelta(seconds=90)` and `"1.5"` gives `timedelta(seconds=1.5)`. A unit-less number mixed with unit components is invalid; for example, `1h30` is rejected. Leading and trailing whitespace around the whole string is ignored, so `"  2m "` gives `timedelta(minutes=2)`. Whitespace inside the string is not allowed, so `"1h 30m"` is invalid.
R3. Non-string inputs are handled as follows. A `datetime.timedelta` is returned unchanged; the result is the identical object. An `int` or `float` that is not a `bool` is interpreted as seconds: `90` gives `timedelta(seconds=90)`. This lets defaults be written as `default=timedelta(minutes=5)`, `default="30s"` or `default=90`.
R4. Every other input fails through the type's normal `fail()` path, raising `click.BadParameter` with the message `{value!r} is not a valid duration.`, where `value` is the original input before whitespace stripping. This covers `"abc"`, `"5x"`, `""`, `"   "`, `"h"`, `"1h 30m"`, `"-5s"`, `".5h"`, `"1h30"` and `True`. It also covers any value too large to be represented as a `timedelta`, such as `"9999999999999w"`. For example, `Duration().convert("abc", None, None)` raises `BadParameter` whose `.message` is exactly `'abc' is not a valid duration.`. When used on an option `--timeout` invoked as `--timeout abc`, the command exits with code 2. Its output then contains `Error: Invalid value for '--timeout': 'abc' is not a valid duration.`
R5. The type's `name` attribute is `"duration"`. The type provides no custom metavar, so an option using it shows the metavar `DURATION` in help output, e.g. `--timeout DURATION`. `Duration().to_info_dict()` returns exactly `{"param_type": "Duration", "name": "duration"}`. `repr(click.Duration())` is `"Duration"`.
R6. The type works for options and arguments in the usual ways: with `multiple=True`, with `nargs`, and with values taken from environment variables or `default_map`. String defaults are converted like command-line input. When no value is given and there is no default, the parameter value is `None`, as for other types.

## Interface

```
New public class `Duration` in `click.types`, re-exported at top level as `click.Duration`. It is a subclass of `click.ParamType` (generic as `ParamType[datetime.timedelta]`). Constructor: `Duration()` takes no arguments. Class attribute `name = "duration"`. It implements `convert(value, param, ctx) -> datetime.timedelta` per the requirements, and `__repr__` returns `"Duration"`. There are no other new public names.
```

## Examples (normative)

```
from datetime import timedelta
import click
from click.testing import CliRunner

d = click.Duration()
d.convert("30s", None, None)    == timedelta(seconds=30)
d.convert("1h30m", None, None)  == timedelta(hours=1, minutes=30)
d.convert("30m1h", None, None)  == timedelta(hours=1, minutes=30)
d.convert("2d12h", None, None)  == timedelta(days=2, hours=12)
d.convert("1.5h", None, None)   == timedelta(hours=1.5)
d.convert("250ms", None, None)  == timedelta(milliseconds=250)
d.convert("2w", None, None)     == timedelta(weeks=2)
d.convert("1H30M", None, None)  == timedelta(hours=1, minutes=30)
d.convert("90", None, None)     == timedelta(seconds=90)
d.convert(" 5m ", None, None)   == timedelta(minutes=5)
d.convert("0s", None, None)     == timedelta(0)
td = timedelta(minutes=5); d.convert(td, None, None) is td
d.convert(90, None, None)       == timedelta(seconds=90)
d.convert("5x", None, None)  -> raises click.BadParameter, message "'5x' is not a valid duration."
d.to_info_dict() == {"param_type": "Duration", "name": "duration"}

@click.command()
@click.option("--timeout", type=click.Duration(), default="30s")
def cli(timeout):
    click.echo(timeout.total_seconds())

CliRunner().invoke(cli, ["--timeout", "1h30m"]).output == "5400.0\n"
CliRunner().invoke(cli, []).output == "30.0\n"
r = CliRunner().invoke(cli, ["--timeout", "abc"])
r.exit_code == 2
"Error: Invalid value for '--timeout': 'abc' is not a valid duration." in r.output
"--timeout DURATION" in CliRunner().invoke(cli, ["--help"]).output
```

## Out of scope

The following are out of scope:
- ISO 8601 durations (`PT1H`).
- Long unit spellings (`1 hour`, `5min`, `2days`).
- Months and years.
- Microsecond or nanosecond units.
- Negative or signed durations.
- Whitespace between components.
- Min/max range limits or clamping.
- Custom unit tables or constructor options.
- Shell completion suggestions.
- Special formatting of `timedelta` defaults in help text, which keep Click's existing `str()` rendering.

No existing type, decorator, or help-formatting behavior changes.
