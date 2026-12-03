# Add Context.to_args() to serialize parsed parameters into a normalized argument list

## Context

Tools like pip-tools want to record how a command was invoked, for example in a generated file header. They want syntactic differences ignored: `-v -v` vs `-vv`, `-n x` vs `--name=x`, `007` vs `7`. Click already parses argv into `Context.params`. This feature goes the other way. It rebuilds a canonical list of argument strings from those parsed values, so two invocations that produce equivalent params serialize to the same list.

## Requirements

R1. `Context.to_args()` returns a new `list[str]` built only from the context's own command parameters and their values in `ctx.params`; the values are read after callbacks have run. Options are emitted first, in the order they appear in `ctx.command.params`; for decorators this is top-to-bottom source order. Arguments follow, also in `Command.params` order. Parameters not present in `ctx.params` are skipped. This covers `expose_value=False` parameters and the automatic help option. Hidden and deprecated options are treated like any other option.
R2. Option names are canonical. An option is always written using the longest string in its `opts`, with ties going to the first declared. When the false side of a boolean flag is written, the longest string in its `secondary_opts` is used, with the same tie rule. Each value item is written as `str(item)`, except that an `enum.Enum` member is written as its `.name`. For example, `-c 007` with `type=int` serializes as `['--count', '7']`, and a `Choice` over an enum serializes `RED` as `'RED'`. Values are never joined with `=`; the option name and each value item are separate list elements.
R3. Value-taking options (not flags, not counts): a value of `None` emits nothing. With `nargs == 1`, emit `[name, value]`. With `nargs > 1`, including tuple types such as `type=(int, int)`, emit the name followed by each element. With `multiple=True`, apply the single-value rule once per item, preserving the order of the stored tuple; an empty tuple emits nothing.
R4. Flags and counters. A boolean flag with secondary opts emits its canonical primary name when the value is `True`, and its canonical secondary name when the value is `False`. A boolean flag without secondary opts emits its canonical name when the value is `True`, and nothing when it is `False`. A non-boolean flag (one with an explicit `flag_value`) emits its canonical name only if the stored value equals its `flag_value`, and nothing otherwise. In a feature-switch group sharing one parameter name, only the matching option is emitted. A `count=True` option emits its canonical name repeated `value` times, so `0` emits nothing.
R5. Default handling (`include_defaults`). By default (`include_defaults=False`), an option whose source in `ctx.get_parameter_source(name)` is `ParameterSource.DEFAULT` is omitted entirely. Options sourced from `COMMANDLINE`, `ENVIRONMENT`, `DEFAULT_MAP`, or `PROMPT` are emitted. With `include_defaults=True`, options are emitted regardless of source, still following R3 and R4; for example, a default `False` bool flag without secondary opts still emits nothing. Arguments are always emitted regardless of source and of `include_defaults`, so positional order stays intact.
R6. Arguments emit no option name. With `nargs == 1`, emit `str(value)`, applying the Enum rule from R2; a value of `None` emits nothing. With `nargs > 1` or `nargs == -1`, emit each element in order; an empty tuple or `None` emits nothing. If at least one emitted argument token starts with `-`, a single `'--'` token is inserted immediately before the first argument token. Otherwise no `'--'` is emitted.
R7. Normalization and round-trip. The result depends only on the command definition, `ctx.params`, the parameter sources, and `include_defaults`. Two contexts for the same command with equal params and equal sources therefore produce identical lists; for example, `['-vv', '-n', 'x']` and `['--name=x', '--verbose', '-v']` give the same output. Calling `make_context` on the result for the same command (with the same environment and default map) yields equal `ctx.params` for the supported types: str, int, float, bool, enum choices, tuples, counts, and flags.

## Interface

```
New public method on `click.Context`:

    def to_args(self, include_defaults: bool = False) -> list[str]

It returns a freshly built list of strings on each call. It does not modify the context, its params, or its parameter sources.
```

## Examples (normative)

```
import enum, click

class Color(enum.Enum):
    RED = 1
    BLUE = 2

@click.command()
@click.option("-n", "--name", default="world")
@click.option("-c", "--count", type=int)
@click.option("-v", "--verbose", count=True)
@click.option("--shout/--no-shout", default=False)
@click.option("-t", "--tag", multiple=True)
@click.option("--point", type=(int, int))
@click.option("--color", type=click.Choice(Color))
@click.argument("src", nargs=-1)
def cli(**kw): pass

ctx = cli.make_context("cli", ["-c", "007", "-vv", "--no-shout", "-t", "b", "-t", "a", "--point", "1", "2", "--color", "RED", "x", "y"])
ctx.to_args() == ["--count", "7", "--verbose", "--verbose", "--no-shout", "--tag", "b", "--tag", "a", "--point", "1", "2", "--color", "RED", "x", "y"]

cli.make_context("cli", []).to_args() == []
cli.make_context("cli", []).to_args(include_defaults=True) == ["--name", "world", "--verbose"*0 or "--no-shout"][:0] + ["--name", "world", "--no-shout"]  # i.e. == ["--name", "world", "--no-shout"]
# count default 0 emits nothing; --count has value None so it emits nothing; tag () emits nothing.

cli.make_context("cli", ["--name", "world"]).to_args() == ["--name", "world"]   # explicitly given, so emitted
cli.make_context("cli", ["--shout"]).to_args() == ["--shout"]
cli.make_context("cli", ["--", "-x", "y"]).to_args() == ["--", "-x", "y"]

@click.command()
@click.option("--upper", "transform", flag_value="upper")
@click.option("--lower", "transform", flag_value="lower")
def sw(transform): pass
sw.make_context("sw", ["--lower"]).to_args() == ["--lower"]

@click.command()
@click.option("-q", "--quiet", is_flag=True)
def q(quiet): pass
q.make_context("q", ["-q"]).to_args() == ["--quiet"]
q.make_context("q", []).to_args(include_defaults=True) == []
```

## Out of scope

Parent or child contexts are not serialized: no group parameters and no subcommand names or arguments. Leftover `ctx.args` from `allow_extra_args` are not included. Values that are open file objects, or custom types whose `str()` does not re-parse, carry no round-trip guarantee. Flag options combined with `multiple=True` are not covered. Shell quoting or joining into a single string is not provided. Multiple values are not sorted or deduplicated. Parsing, help output, and all existing Context and Parameter behavior are unchanged.
