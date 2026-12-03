# Add per-parameter envvar_list_splitter for multi-value environment variables

## Context

For parameters with `multiple=True` or `nargs != 1`, Click splits environment variable values with the parameter type's `envvar_list_splitter`. That is whitespace for most types and `os.pathsep` for `click.Path`/`click.File`. This is awkward for values that are conventionally comma-separated, such as `TAGS=alpha,beta,gamma`, and for string items that contain spaces. Today the only workaround is a custom `ParamType` subclass. CLI authors want to choose the separator per parameter.

## Requirements

R1. `click.Parameter` (and so `click.Option`, `click.Argument`, `@click.option` and `@click.argument`) accepts a new keyword argument `envvar_list_splitter`, defaulting to `None`. The value is stored on the instance as the public attribute `envvar_list_splitter`. When it is `None`, behaviour is identical to Click 8.5.1: the type's `split_envvar_value` / `envvar_list_splitter` is used. This includes whitespace splitting for most types and `os.pathsep` for `Path`/`File`. Passing `envvar_list_splitter=""` (empty string) raises `ValueError` at construction time.
R2. When `envvar_list_splitter` is a non-empty string and the parameter is multi-value (`multiple=True` or `nargs != 1`, including `nargs=-1` arguments), the raw environment value is processed in three steps: (1) it is split on exactly that string, instead of the type's splitter; (2) each item has leading and trailing whitespace stripped; (3) items that are empty after stripping are dropped. Example: `"a, b,,c,"` with splitter `","` yields the items `a`, `b`, `c`. The custom splitter takes precedence over the type's splitter for every type, including `click.Path` and `click.File`. Every resulting item is still converted by the parameter's type, so `type=int` with `"1, 2,3"` gives `(1, 2, 3)`.
R3. The custom splitting applies regardless of how the environment variable name was found. This covers an explicit `envvar=` given as a string or as a list of names (the first non-empty one is used, as today). It also covers a name derived from `Context.auto_envvar_prefix` (`{PREFIX}_{NAME}`) for options.
R4. For an option with `multiple=True` and `nargs > 1`, the split, stripped and filtered items are grouped into tuples of `nargs` items, in order. Example: `nargs=2, multiple=True`, splitter `","`, env `"a,b, c,d"` gives `(('a', 'b'), ('c', 'd'))`. For a non-multiple parameter with a fixed `nargs > 1`, a wrong item count after splitting produces Click's existing count error. Example: an option `--pt` with `nargs=2`, splitter `","` and env `"a,b,c"` exits with code 2, and the output contains `Error: Invalid value for '--pt': Takes 2 values but 3 were given.`
R5. If a custom splitter is set and no items remain after stripping and dropping empties (for example env value `",, ,"`), the environment variable is treated as if it were unset. The value then falls back to `default_map` or to the parameter's default, exactly as for an unset or empty environment variable. `ctx.get_parameter_source(name)` is then not `ParameterSource.ENVIRONMENT`.
R6. `envvar_list_splitter` has no effect in three cases. (a) Single-value parameters (`nargs == 1` and not `multiple`): the env string is passed through unchanged and is not stripped. (b) Values given on the command line: they are never split, so `--tag "a,b"` yields `('a,b',)`. (c) Non-boolean flag options: their environment value keeps the existing boolean/`flag_value` interpretation.

## Interface

```
New keyword argument on `click.Parameter.__init__`: `envvar_list_splitter: str | None = None`. It is forwarded automatically by `click.Option(...)`, `click.Argument(...)`, `@click.option(...)` and `@click.argument(...)`. The value is stored as the public instance attribute `Parameter.envvar_list_splitter`. A non-empty string enables custom splitting of environment values for multi-value parameters. `None` keeps the type-based splitting. `""` raises `ValueError` when the parameter is constructed.
```

## Examples (normative)

```python
@click.command()
@click.option("--tag", multiple=True, envvar="TAGS", envvar_list_splitter=",")
def cli(tag):
    click.echo(repr(tag))
```
- env `TAGS="web, db"`, no args -> prints `('web', 'db')`
- env `TAGS="a, b,,c,"` -> `('a', 'b', 'c')`
- env `TAGS="has space,other"` -> `('has space', 'other')` (without the splitter, whitespace splitting would give `('has', 'space,other')`)
- args `--tag "x,y"` (env set or not) -> `('x,y',)`
- env `TAGS=",,"` with `default=("z",)` -> `('z',)`

Auto prefix: `@click.option("--tag", multiple=True, envvar_list_splitter=";")`, invoked with `auto_envvar_prefix="APP"` and env `APP_TAG="a; b"` -> `('a', 'b')`.

Argument: `@click.argument("files", nargs=-1, envvar="FILES", envvar_list_splitter=",")` with env `FILES="x.txt, y.txt"` -> `files == ('x.txt', 'y.txt')`.

Path override: `type=click.Path(), multiple=True, envvar="P", envvar_list_splitter=","`, env `P="a,b"` -> `('a', 'b')`.

Ints: `type=int, multiple=True, envvar="N", envvar_list_splitter=","`, env `N="1, 2,3"` -> `(1, 2, 3)`.

Pairs: `nargs=2, multiple=True, envvar="PAIRS", envvar_list_splitter=","`, env `PAIRS="a,b, c,d"` -> `(('a', 'b'), ('c', 'd'))`.

Single value: `@click.option("--name", envvar="NAME", envvar_list_splitter=",")` with env `NAME=" a, b "` -> `' a, b '` (unchanged).

## Out of scope

No change to `ParamType.envvar_list_splitter`, `ParamType.split_envvar_value`, or the class-level splitters of `File`/`Path`. No change to how string values from `Context.default_map` are split for multi-value parameters; they keep using the type's splitter. `to_info_dict()` output for parameters is unchanged, and no new key is added. Help text and `show_envvar` output are unchanged. No regex or multi-character-set splitting beyond splitting on the literal string given. No change to boolean or non-boolean flag environment handling, prompting, or shell completion.
