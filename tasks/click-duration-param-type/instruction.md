# Add a click.Duration parameter type that parses time spans into timedelta

## Context

Many CLIs accept timeouts, intervals or TTLs such as `--timeout 1h30m` or `--retry-after 45s`. Today every application writes its own `FuncParamType` or callback to parse these, so error messages and help metavars are inconsistent. Click should ship a built-in `click.Duration` parameter type that converts human-friendly time spans into `datetime.timedelta`.

## Requirements

R1. `click.Duration` is a `ParamType` subclass importable from the top-level `click` package and from `click.types`. Its constructor takes no arguments; it is used as `type=click.Duration()`. Its `name` attribute is `"duration"`, so with no explicit `metavar` the help metavar is `DURATION` (e.g. the help line starts with `--timeout DURATION`). `Duration().to_info_dict()` returns exactly `{"param_type": "Duration", "name": "duration"}`.
R2. String grammar. Leading and trailing whitespace is stripped first. The stripped string must be either (a) a bare number, interpreted as seconds, or (b) one or more `<number><unit>` components concatenated with no separators. A number is one or more ASCII digits optionally followed by `.` and one or more digits (so `1.5` is valid; `.5`, `1.`, `+1`, `-1` are not). Units are `d` (days), `h` (hours), `m` (minutes), `s` (seconds) and `ms` (milliseconds), matched case-insensitively; `ms` always means milliseconds (so `250ms` is 250 milliseconds, not 250 minutes plus something). Components may appear in any order and a unit may repeat; the result is the sum of all components, i.e. equal to the `timedelta` built from those amounts (e.g. `1d2h3m4s` == `timedelta(days=1, hours=2, minutes=3, seconds=4)`, `1.5h` == `timedelta(minutes=90)`, `2.5` == `timedelta(seconds=2.5)`, `0s` == `timedelta(0)`).
R3. Non-string inputs: a `datetime.timedelta` instance is returned unchanged (the same object). An `int` or `float` (not `bool`) is interpreted as a number of seconds and converted to the equivalent `timedelta`.
R4. Invalid input fails through the standard `ParamType.fail` / `BadParameter` flow with the message `{value!r} is not a valid duration.`, where `value` is the original value as given (before stripping). Invalid strings include: the empty string, whitespace-only strings, unknown units (`5x`, `5w`), a unit with no number (`h`), a trailing unitless number after a unit component (`1h30`), internal whitespace (`1h 30m`), signs (`-5s`), and any non-numeric text (`abc`). Example: invoking a command with option `--timeout` of type `click.Duration()` as `--timeout abc` exits with code 2 and the output contains `Error: Invalid value for '--timeout': 'abc' is not a valid duration.`
R5. The type integrates with normal parameter processing: values from the command line, environment variables, `default_map`, and `Option.default` are all converted by the same rules. A string default such as `default="1m"` reaches the callback as `timedelta(minutes=1)`; a `timedelta` default is passed through unchanged; an omitted optional option with no default yields `None`. It also works for `click.Argument` and with `multiple=True` (yielding a tuple of `timedelta`).

## Interface

```
New class `click.Duration` (defined in `click.types`, re-exported as `click.Duration`), a subclass of `click.ParamType[datetime.timedelta]`:

- `Duration()` — no constructor parameters.
- `Duration.name: str = "duration"`
- `Duration.convert(value, param, ctx) -> datetime.timedelta` — accepts `str`, `int`/`float` (seconds), or `datetime.timedelta`; raises `click.BadParameter` with message `{value!r} is not a valid duration.` otherwise.
- `Duration.to_info_dict()` returns `{"param_type": "Duration", "name": "duration"}` (inherited behavior is sufficient).
- `get_metavar` is not overridden, so the default metavar is `DURATION`.
```

## Examples (normative)

```
from datetime import timedelta
import click
D = click.Duration()
D.convert("2d", None, None) == timedelta(days=2)
D.convert("1h30m", None, None) == timedelta(hours=1, minutes=30)
D.convert("90s", None, None) == timedelta(seconds=90)
D.convert("250ms", None, None) == timedelta(milliseconds=250)
D.convert("1d2h3m4s", None, None) == timedelta(days=1, hours=2, minutes=3, seconds=4)
D.convert("1.5h", None, None) == timedelta(minutes=90)
D.convert("90", None, None) == timedelta(seconds=90)
D.convert("2.5", None, None) == timedelta(seconds=2.5)
D.convert("  1H30M ", None, None) == timedelta(hours=1, minutes=30)
D.convert("250MS", None, None) == timedelta(milliseconds=250)
D.convert("30m1h", None, None) == timedelta(hours=1, minutes=30)
D.convert(45, None, None) == timedelta(seconds=45)
td = timedelta(minutes=5); D.convert(td, None, None) is td
D.convert("abc", None, None)  -> raises click.BadParameter; str(exc) == "'abc' is not a valid duration."
D.convert("1h 30m", None, None) -> BadParameter "'1h 30m' is not a valid duration."
D.convert("", None, None) -> BadParameter "'' is not a valid duration."
D.to_info_dict() == {"param_type": "Duration", "name": "duration"}

@click.command()
@click.option("--timeout", type=click.Duration(), default="1m")
def cli(timeout):
    click.echo(repr(timeout))

runner.invoke(cli, ["--timeout", "1h30m"]).output == "datetime.timedelta(seconds=5400)\n"
runner.invoke(cli, []).output == "datetime.timedelta(seconds=60)\n"
r = runner.invoke(cli, ["--timeout", "abc"]); r.exit_code == 2
"Error: Invalid value for '--timeout': 'abc' is not a valid duration." in r.output
"--timeout DURATION" in runner.invoke(cli, ["--help"]).output
```

## Out of scope

No range/min/max/clamping options on Duration, no week/month/year units, no negative durations, no ISO 8601 (`PT1H`) or `HH:MM:SS` syntax, no custom formatting of how defaults are displayed with `show_default`, no shell completion, and no automatic type inference from `timedelta` defaults (users must pass `type=click.Duration()` explicitly; `convert_type` is unchanged). Existing param types and their behavior are not modified.
