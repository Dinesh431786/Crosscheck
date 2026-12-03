# Add show_range flag to IntRange and FloatRange to hide the range in option help

## Context

Options typed with click.IntRange or click.FloatRange always append a range description such as `[0<=x<=3]` to their --help text. Some CLIs need the range for validation or clamping but do not want it shown, for example a repeatable `-v` verbosity count clamped to 0..3. Add a `show_range` flag on the numeric range types so authors can hide this description while keeping the validation behaviour unchanged.

## Requirements

R1. `click.IntRange` and `click.FloatRange` accept a new keyword argument `show_range` that defaults to `True` and is stored on the instance as the attribute `show_range`. With the default, all existing behaviour is unchanged. This covers help text, `Option.get_help_extra`, `Option.get_help_record`, `repr()`, and `to_info_dict()` output.
R2. When an Option's type is an IntRange or FloatRange with `show_range=False`, `Option.get_help_extra(ctx)` returns a dict with no `"range"` key. Other keys are computed exactly as before: `"default"`, `"envvars"`, and `"required"`. When `show_range=True`, the `"range"` key is present exactly as today. For example, `IntRange(0, 3)` gives `"0<=x<=3"`, `IntRange(min=1)` gives `"x>=1"`, and `FloatRange(0, 1, max_open=True)` gives `"0<=x<1"`.
R3. With `show_range=False`, the help column of `Option.get_help_record(ctx)` and the --help output omit the range text. Other bracketed extras still appear in their usual order and format: `default: ...`, `env var: ...`, and `required`. If the range was the only extra, no brackets are shown and the help text is printed alone. The option's metavar is unchanged, for example `INTEGER RANGE` or `FLOAT RANGE`.
R4. `show_range` only affects help display. Validation, error messages, and clamping are unchanged. An out-of-range value still fails with the existing message `{value} is not in the range {range}.`, for example `Error: Invalid value for '--level': 5 is not in the range 0<=x<=3.`. With `clamp=True` it is still clamped to the boundary. `FloatRange` still raises `TypeError` for clamp combined with open bounds.
R5. Interaction with `count=True` options. The existing special case still applies: a count option with the implicit `IntRange(min=0)` type shows no range. A count option with an explicit `type=click.IntRange(0, 3, clamp=True)` shows `[0<=x<=3]` by default and shows no range when `show_range=False`. Repeated flags beyond the max are still clamped, so `-vvvvv` yields 3.
R6. `to_info_dict()` on IntRange and FloatRange reflects the setting without changing default output. When `show_range` is `True`, the returned dict is identical to the current output and contains no `show_range` key. Those keys are `param_type`, `name`, `min`, `max`, `min_open`, `max_open`, and `clamp`. When `show_range` is `False`, the dict additionally contains `"show_range": False`. This also appears in the `type` entry of `Option.to_info_dict()` and `Context.to_info_dict()`.

## Interface

```
New keyword argument `show_range: bool = True` on `click.IntRange(min=None, max=None, min_open=False, max_open=False, clamp=False, show_range=True)` and on `click.FloatRange(min=None, max=None, min_open=False, max_open=False, clamp=False, show_range=True)`. It is accepted as a keyword after `clamp` and exposed as the public instance attribute `show_range: bool`. No new parameters on `click.Option` or `click.option`. `to_info_dict()` of both range types gains a `"show_range": False` entry only when the flag is disabled.
```

## Examples (normative)

```
Count option with the range hidden:

@click.command()
@click.option("-v", "--verbose", "log_level", count=True, type=click.IntRange(0, 3, clamp=True, show_range=False), help="Increase log level.")
def cli(log_level):
    click.echo(log_level)

Results:
- `--help` contains the line `  -v, --verbose  Increase log level.` with no `[0<=x<=3]`.
- Invoking with `-vvvvv` prints `3`.
- With `show_range` left at its default, the same line reads `  -v, --verbose  Increase log level.  [0<=x<=3]`.

Non-count option with a default:

@click.option("--level", type=click.IntRange(0, 3, show_range=False), default=1, show_default=True, help="Level.")

Results:
- `get_help_record(ctx)` returns `("--level INTEGER RANGE", "Level.  [default: 1]")`.
- `get_help_extra(ctx)` returns `{"default": "1"}`.
- Invoking with `--level 5` exits with code 2 and prints `Error: Invalid value for '--level': 5 is not in the range 0<=x<=3.`

Info dicts:
- `click.FloatRange(0, 1, show_range=False).to_info_dict()` returns `{"param_type": "FloatRange", "name": "float range", "min": 0, "max": 1, "min_open": False, "max_open": False, "clamp": False, "show_range": False}`.
- `click.IntRange(0, 10, clamp=True).to_info_dict()` returns `{"param_type": "IntRange", "name": "integer range", "min": 0, "max": 10, "min_open": False, "max_open": False, "clamp": True}`, which is unchanged.
- `click.IntRange(0, 3, show_range=False).show_range` is `False`, and `click.IntRange(0, 3).show_range` is `True`.
```

## Out of scope

- No `show_range` parameter is added to `Option`, `click.option`, `Context`, or `Command`.
- Error messages for out-of-range values are not changed.
- `repr()` of range types is not changed.
- Metavars are not changed.
- Prompt text and argument help rows are not changed; arguments never showed ranges.
- Plain `click.INT` and `click.FLOAT` types are not changed.
- Hiding other help extras (default, envvar, required) is not covered.
