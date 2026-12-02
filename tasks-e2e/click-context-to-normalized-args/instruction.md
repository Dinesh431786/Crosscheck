# Serialize a Context back into a normalized argument list

## Context

Tools like pip-tools want to record the arguments a command was invoked with (for example in a generated file header). Recording raw argv makes the output change whenever the user writes the same thing differently: `-n bob -v` versus `--verbose --name=bob`. Click should be able to turn a parsed Context back into a canonical list of argument strings, so that semantically equivalent invocations produce identical lists that can be re-parsed to the same parameter values.

## Requirements

R1. `Context.to_args()` returns a new `list[str]` built only from the context's own command parameters and `ctx.params`, without mutating the context. Options are emitted first, in the order they appear in `ctx.command.params`. Arguments follow, also in declaration order. The automatic help option is never emitted. A parameter whose name is not a key of `ctx.params` is skipped, which includes `expose_value=False` parameters. A parameter whose value is `None` or an empty tuple is also skipped, as is a flag or count that renders to nothing under R3.
R2. Name selection: each option is written using its primary name. The primary name is the first name in `opts`, in declaration order, whose prefix is two characters long (for example `--verbose` for `('-v', '--verbose')`). If no such name exists, it is the first name in `opts`. For a boolean flag with secondary names (e.g. `--color/--no-color`), a `True` value uses the primary name chosen from `opts`. A `False` value uses the name chosen by the same rule from `secondary_opts`. Forms like `--name=value` are never produced: a name and each of its values are always separate list items.
R3. Rendering by option kind:
- Boolean flag without secondary names: emits `[name]` when the value is `True` and nothing when it is `False`.
- Non-boolean flag (one with a `flag_value`): emits `[name]` only when the value equals that option's activation value (`flag_value`); otherwise it emits nothing. For feature-switch groups, where several options share one parameter name, each option is checked on its own, so only the option whose `flag_value` matches is emitted.
- `count=True` option with integer value N: emits the name N times, and nothing for 0.
- Value option with `nargs == 1`: emits `[name, v]`.
- Value option with `nargs > 1` or a `Tuple` type: emits the name followed by each item, e.g. `['--point', '1', '2']`.
- `multiple=True` option: the rendering above is repeated once per element, in order. For multiple flags, the name is repeated once per element equal to the activation value.
R4. Each individual value is converted to a string as follows:
- an `enum.Enum` member becomes its `.name`;
- a `bool` becomes `'true'` or `'false'` (this applies to non-flag boolean-typed values);
- an `os.PathLike` becomes `os.fspath(value)`;
- `bytes` are decoded as UTF-8 with `errors='replace'`;
- anything else becomes `str(value)`.
For example, `2` becomes `'2'` and `2.5` becomes `'2.5'`.
R5. Arguments render without a name. With `nargs == 1` an argument emits `[v]`. With `nargs > 1` or `nargs == -1` it emits each item in order. If any emitted argument token starts with `-` and is not exactly `-`, a single `'--'` token is inserted immediately before the first argument token. Otherwise no `'--'` is emitted.
R6. Default handling uses `include_defaults: bool = False`. When it is `False`, any parameter for which `ctx.get_parameter_source(name)` is `ParameterSource.DEFAULT` is omitted entirely. Values from `COMMANDLINE`, `ENVIRONMENT`, `DEFAULT_MAP` and `PROMPT` are always emitted, subject to R1 and R3. When `include_defaults=True`, parameters from `DEFAULT` are rendered like any other value, still following R1 and R3. For example, a count of 0 or a `False` boolean flag without secondary names still emits nothing. Re-parsing the result of `to_args()` with the same command (`cmd.make_context(name, ctx.to_args())`) yields the same `params` for options and arguments of the kinds covered above.
R7. For a `Group` context, chained or not, `to_args()` serializes only the group's own parameters. It never includes subcommand names or subcommand parameters. A subcommand's context serializes only that subcommand's parameters.

## Interface

New public method on `click.Context`: `def to_args(self, include_defaults: bool = False) -> list[str]`. It is intended to be called on a context that has already been parsed, for example one returned by `Command.make_context(...)` or the context passed to a callback via `@click.pass_context`.

## Examples (normative)

@click.command()
@click.option("-v", "--verbose", count=True)
@click.option("--color/--no-color", default=True)
@click.option("-n", "--name", default="world")
@click.option("--tag", multiple=True)
@click.option("--point", nargs=2, type=int)
@click.argument("src", nargs=-1)
def cli(verbose, color, name, tag, point, src): ...

ctx = cli.make_context("cli", ["a", "-vv", "--tag", "x", "-n", "bob", "--tag=y", "--no-color", "b"])
ctx.to_args() == ["--verbose", "--verbose", "--no-color", "--name", "bob", "--tag", "x", "--tag", "y", "a", "b"]

# Equivalent invocations normalize identically
cli.make_context("cli", ["-n", "bob", "-v"]).to_args() == ["--verbose", "--name", "bob"]
cli.make_context("cli", ["--verbose", "--name=bob"]).to_args() == ["--verbose", "--name", "bob"]

# Defaults
cli.make_context("cli", []).to_args() == []
cli.make_context("cli", []).to_args(include_defaults=True) == ["--color", "--name", "world"]
# Explicitly given values equal to the default are still emitted (source is COMMANDLINE)
cli.make_context("cli", ["--name", "world"]).to_args() == ["--name", "world"]

# nargs / tuple values
cli.make_context("cli", ["--point", "1", "2"]).to_args() == ["--point", "1", "2"]

# Argument starting with '-' gets a '--' separator
cli.make_context("cli", ["--", "-x", "y"]).to_args() == ["--", "-x", "y"]
cli.make_context("cli", ["-"]).to_args() == ["-"]

# Feature switch
@click.command()
@click.option("--upper", "case", flag_value="upper")
@click.option("--lower", "case", flag_value="lower", default=True)
def sw(case): ...
sw.make_context("sw", ["--upper"]).to_args() == ["--upper"]
sw.make_context("sw", []).to_args() == []
sw.make_context("sw", []).to_args(include_defaults=True) == ["--lower"]

# Enum choice and bool-typed value option
# Choice(Color) with value Color.RED  -> ["--col", "RED"]
# option --debug with type=bool, value True -> ["--debug", "true"]

## Out of scope

- Reconstructing the program name, the command path, or subcommand names and arguments for groups and chains.
- Faithful serialization of `click.File` values, or of custom types whose values do not round-trip through `str()`.
- Values for options that accept an omitted value (`prompt_required=False` style) when that value starts with `-`.
- Normalizing values that equal the default but were given explicitly: omission is based solely on `ParameterSource.DEFAULT`.
- Honoring `token_normalize_func` when choosing option names.
- Changing existing parsing, help output, or any other existing behaviour.
