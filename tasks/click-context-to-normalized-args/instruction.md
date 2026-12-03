# Serialize a Context's parsed parameters into a normalized argument list

## Context

Tools like pip-tools want to record the command line a CLI was invoked with (e.g. in a generated file header), but only care about the effective parameter values, not the syntax used. Today there is no way to turn a parsed `Context` back into arguments, so `-n 3 --name=x` and `--name x --count 3` cannot be recognized as equivalent. This feature adds a method that rebuilds a canonical list of argument strings from `Context.params`, so equivalent invocations produce identical lists.

## Requirements

R1. `Context.to_args()` returns a new `list[str]` built from the context's own command parameters (`ctx.command.get_params(ctx)`), never the parent's or a subcommand's. All Option tokens come first, in parameter declaration order; then all Argument tokens, in declaration order. A parameter is skipped if its name is not in `ctx.params` (so `expose_value=False` params such as `--help` and `--version` are never emitted) or its value is `None`. If `include_defaults` is `False` (the default), a parameter is also skipped when `ctx.get_parameter_source(name)` is `ParameterSource.DEFAULT`. Values from any other source (COMMANDLINE, ENVIRONMENT, DEFAULT_MAP, PROMPT, or no recorded source) are emitted. The method does not modify the context.
R2. Canonical option name: an option's canonical name is the first entry of `opts`, in declaration order, whose prefix is two characters long (e.g. `--name`). If there is none, it is the first entry of `opts` (e.g. `-x`). For the negative side of a boolean flag, the same rule is applied to `secondary_opts`. A value is always emitted as a separate token after the name (`["--name", "x"]`), never as `--name=x`, and short options are never clustered.
R3. Flags and counts. Boolean flag with secondary opts (`--color/--no-color`): emit the canonical primary name if the value is truthy, otherwise the canonical secondary name. Boolean flag without secondary opts: emit the canonical name if the value is truthy, otherwise nothing. Non-boolean flag (has an explicit `flag_value`, including feature-switch options that share one parameter name): emit the canonical name only if `ctx.params[name]` equals that option's flag value, otherwise nothing; each option sharing the name is checked independently. Count option: emit the canonical name repeated `value` times, so a value of 0 emits nothing.
R4. Value options. `nargs == 1`, not multiple: `[name, v]`. `nargs > 1`, including `Tuple` types: `[name, v1, v2, ...]`. `multiple=True`: one group per item in order, where each group is formatted by the previous two rules (e.g. `["--tag", "a", "--tag", "b"]`). An empty multiple value emits nothing. Arguments emit their bare value for `nargs == 1`, or each item in order for `nargs > 1` or `nargs == -1`. An empty tuple emits nothing.
R5. Each individual value is converted to a string with `str(value)`, except `enum.Enum` instances, which are converted with their `.name`. For example, `3` becomes `"3"`, `1.5` becomes `"1.5"`, `True` becomes `"True"`, `pathlib.Path("a/b")` becomes `"a/b"`, and `Color.RED` becomes `"RED"`.
R6. If at least one emitted Argument token starts with `-`, a single `"--"` token is inserted immediately before the first Argument token. Otherwise no `"--"` is emitted.
R7. Normalization: two invocations of the same command that produce the same `ctx.params` and the same parameter sources produce identical `to_args()` lists, regardless of option order, short vs long names, `--opt=val` vs `--opt val`, or interspersed positionals. Round trip: for a command without callbacks that transform values, `command.make_context(name, ctx.to_args(include_defaults=True)).params` equals `ctx.params`.

## Interface

```
New method on `click.Context`: `def to_args(self, include_defaults: bool = False) -> list[str]`. It needs no new exports. It reads `Context.params`, `Context.get_parameter_source`, and the context command's parameters (`Option.opts`, `Option.secondary_opts`, `Option.is_flag`, `Option.flag_value`, `Option.count`, `Option.multiple`, `Parameter.nargs`).
```

## Examples (normative)

```
@click.command()
@click.option("-n", "--count", type=int, default=1)
@click.option("--name")
@click.option("-v", "--verbose", count=True)
@click.option("--color/--no-color", default=False)
@click.option("--tag", multiple=True)
@click.option("--point", nargs=2, type=int)
@click.argument("src")
@click.argument("rest", nargs=-1)
def cli(**kw): pass

ctx = cli.make_context("cli", ["--name=x", "-vv", "a", "-n", "3", "--tag", "t1", "--tag=t2", "b", "c"])
ctx.to_args() == ["--count", "3", "--name", "x", "--verbose", "--verbose", "--tag", "t1", "--tag", "t2", "a", "b", "c"]

cli.make_context("cli", ["b", "c", "--count", "3", "--tag=t1", "-v", "--tag", "t2", "--verbose", "--name", "x"]) yields a context whose to_args() is not equal to the one above, because src is "b" here. With the positionals reordered to put "a" first, the list is identical.

ctx = cli.make_context("cli", ["a"])
ctx.to_args() == ["a"]
ctx.to_args(include_defaults=True) == ["--count", "1", "--no-color", "a"]

cli.make_context("cli", ["--point", "1", "2", "--color", "--", "-x"]).to_args() == ["--color", "--point", "1", "2", "--", "-x"]

@click.command()
@click.option("--upper", "transform", flag_value="upper")
@click.option("--lower", "transform", flag_value="lower", default=True)
def fmt(transform): pass

fmt.make_context("fmt", []).to_args() == []
fmt.make_context("fmt", []).to_args(include_defaults=True) == ["--lower"]
fmt.make_context("fmt", ["--upper"]).to_args() == ["--upper"]

class Color(enum.Enum):
    RED = 1
    BLUE = 2

@click.command()
@click.option("-c", type=click.Choice(Color))
def paint(c): pass

paint.make_context("paint", ["-c", "RED"]).to_args() == ["-c", "RED"]
```

## Out of scope

No change to `Context.to_info_dict`, parsing, or help output. The method does not serialize subcommand contexts or the group's `ctx.args`/protected args. It does not quote for a shell; the result is a plain list of strings. It does not re-serialize values transformed by callbacks or custom types beyond `str()`/Enum `.name`; opened `File` objects are not specially handled. Flags combined with `multiple=True`, and non-flag parameters sharing a name, need no special handling.
