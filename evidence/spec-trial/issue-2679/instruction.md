# Add a show_range flag to IntRange and FloatRange to hide range bounds in option help

## Context

Options typed with `click.IntRange` or `click.FloatRange` always get their bounds appended to the `--help` text, such as `[0<=x<=3]`. Some CLIs don't want that. A common case is a repeatable `-v/--verbose` count option that is silently clamped to a maximum. Authors need a way to suppress the range description in help output while keeping validation and clamping exactly as they are today.

## Requirements

R1. `click.IntRange` and `click.FloatRange` accept a new keyword argument `show_range`, which defaults to `True`. The value is stored on the instance as the public attribute `show_range`. When it is omitted, every existing behaviour is unchanged, including help output, `repr`, error messages and `to_info_dict()`.
R2. When an option's type is a range type with `show_range=False`, `Option.get_help_extra(ctx)` returns a dict with no `"range"` key. The other keys (`"default"`, `"envvars"`, `"required"`) are computed exactly as before. With `show_range=True`, the `"range"` entry is produced exactly as before.
R3. `Option.get_help_record(ctx)` and the rendered `--help` text omit the range description when `show_range=False`. If no other extra item remains (default, env var, required), no bracketed `[...]` suffix is appended at all and the help column is just the option's help text. If other items remain, they are rendered unchanged, for example `[default: 1]` or `[required]`, without the range.
R4. `show_range` affects only help display. Value validation, open/closed bounds and clamping behave identically regardless of its value. Out-of-range input is still rejected, and the error message still includes the range description, e.g. `Invalid value for '--n': 5 is not in the range 0<=x<=3.`. With `clamp=True`, out-of-range values are still clamped. `FloatRange` with an open bound and `clamp=True` still raises `TypeError`.
R5. Works with `count=True` options. A count option with an explicit `type=click.IntRange(0, 3, clamp=True)` currently shows `[0<=x<=3]` in help. With `show_range=False` it shows no range. Repeated `-vvvvv` still yields a clamped value of 3. A count option with the implicit default type keeps showing no range, as before.
R6. `to_info_dict()` of a range type is unchanged when `show_range` is `True`: no new key is added, so existing introspection output stays identical. When `show_range` is `False`, the returned dict additionally contains the key `"show_range"` with value `False`. The existing keys `min`, `max`, `min_open`, `max_open`, `clamp`, `param_type` and `name` are present in both cases.

## Interface

New keyword argument `show_range: bool = True` on `click.IntRange` (signature: `IntRange(min=None, max=None, min_open=False, max_open=False, clamp=False, show_range=True)`) and on `click.FloatRange` (signature: `FloatRange(min=None, max=None, min_open=False, max_open=False, clamp=False, show_range=True)`). Instances expose a public attribute `show_range: bool`. No changes to the public signatures of `click.Option`, `click.option`, `Option.get_help_extra` or `Option.get_help_record`.

## Examples (normative)

```python
@click.command()
@click.option("-v", "--verbose", "log_level", count=True,
              type=click.IntRange(0, 3, clamp=True, show_range=False),
              help="Increase verbosity.")
def cli(log_level):
    click.echo(log_level)
```
- `--help` contains the line `  -v, --verbose  Increase verbosity.` with no `[0<=x<=3]`.
- Invoking with `-vvvvv` prints `3`.
- The same option with `show_range=True` (or omitted) shows `  -v, --verbose  Increase verbosity.  [0<=x<=3]`.

```python
opt = click.Option(["--n"], type=click.IntRange(0, 3, show_range=False), default=1, show_default=True)
ctx = click.Context(click.Command("c", params=[opt]))
opt.get_help_extra(ctx)   # {"default": "1"}  (no "range" key)
opt.get_help_record(ctx)  # ("--n INTEGER RANGE", "[default: 1]")
```

```python
opt = click.Option(["--n"], type=click.IntRange(0, 3, show_range=False))
# get_help_record(ctx) -> ("--n INTEGER RANGE", "")
# invoking with --n 5 fails with exit code 2 and the message:
# Error: Invalid value for '--n': 5 is not in the range 0<=x<=3.
```

```python
click.FloatRange(0.0, 1.0, show_range=False).show_range  # False
click.IntRange(0, 10).to_info_dict()
# {"param_type": "IntRange", "name": "integer range", "min": 0, "max": 10,
#  "min_open": False, "max_open": False, "clamp": False}
click.IntRange(0, 10, show_range=False).to_info_dict()["show_range"]  # False
```

## Out of scope

No new `show_range` argument on `click.Option` or the `click.option` decorator. No change to the range description format (`_describe_range` output), the metavar (`INTEGER RANGE` / `FLOAT RANGE`), the `repr` of range types, the out-of-range error messages, prompts, or shell completion. No change to how plain `INT`/`FLOAT` types or the implicit count type are displayed.
