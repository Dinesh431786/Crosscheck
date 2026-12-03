# Allow click.Choice to compute its choices from the current Context

## Context

CLI authors often need the set of valid values for an option or argument to depend on something already parsed, such as a parent group's `--region` or a sibling `--kind` option. Today `click.Choice` only accepts a static iterable, so authors fall back to callbacks and hand-written validation, losing Choice's error messages, help metavars and shell completion. `click.Choice` should also accept a callable that receives the current `Context` and returns the choices. The choices are then resolved lazily whenever they are needed.

## Requirements

R1. `click.Choice(choices, case_sensitive=True)` treats `choices` as dynamic when it is callable and is NOT an iterable, i.e. not an instance of `collections.abc.Iterable`. Anything iterable keeps the existing static behaviour, including an `enum.Enum` subclass, which is both iterable and callable. For a dynamic Choice, the `choices` attribute holds the callable exactly as passed. Constructing the type never calls the callable. For a static Choice, `choices` is still the tuple of the given values, exactly as before.
R2. New public method `Choice.get_choices(ctx)` returns the effective choices as a tuple. For a static Choice it returns `self.choices`. For a dynamic Choice it calls the callable with `ctx` and returns `tuple(result)`. If `ctx` is `None`, the currently active context (`click.get_current_context(silent=True)`) is passed instead, which may itself be `None`. Results are never cached: each resolution calls the callable again and reflects the context at that moment. The callable may be called several times during one invocation. Exceptions raised by the callable are not caught by Click.
R3. Conversion of a dynamic Choice behaves exactly like conversion of a static Choice built from the resolved choices, using the converting context. This covers matching through `normalize_choice` (including `case_sensitive=False` and `Context.token_normalize_func`) and the returned value, which is the original resolved choice object. An invalid value fails with the same message a static Choice of the resolved choices would produce, singular or plural by the number of resolved choices. Examples: `'x' is not 'only'.` for one choice, and `'ohio' is not one of 'paris', 'berlin'.` for several. Shown through a command, this becomes for example `Error: Invalid value for '--zone': 'ohio' is not one of 'paris', 'berlin'.` with exit code 2.
R4. Help and usage use the resolved choices of the context being rendered. An option's metavar is `[a|b|c]`, built from the normalized resolved choices. With `show_choices=False` on the option, the metavar lists the deduplicated type names of the resolved choices, e.g. `[TEXT]`. A required argument's metavar is `{a|b|c}`. The missing-value message for a required dynamic-choice argument lists the resolved choices, as the static one does. While `--help` is processed, `ctx.params` may not yet contain values of non-eager parameters, so callables should tolerate missing keys.
R5. `Choice.shell_complete(ctx, param, incomplete)` completes from the resolved choices of `ctx`, with the same prefix and case-sensitivity rules as a static Choice. When an option with `prompt` uses a dynamic Choice and `show_choices` is true, the prompt text lists the resolved choices in the form `Text (a, b):`. Prompt input is validated against the resolved choices.
R6. `Choice.to_info_dict()` on a dynamic Choice returns `choices` set to the callable itself, with `case_sensitive`, `param_type` ('Choice') and `name` ('choice') as before. It does not call the callable, so `Context.to_info_dict()` works even if the callable would fail. `repr()` of a dynamic Choice also must not call the callable.
R7. Parameters are processed in their normal order: invocation order with eager parameters first, then declaration order for parameters not given on the command line. A callable that reads a sibling via `ctx.params` therefore sees that sibling's value only if it was processed first. Marking the sibling `is_eager=True` guarantees this. Values from parent groups, read via `ctx.parent.params`, are always available in a subcommand. All existing behaviour of static Choice stays unchanged.

## Interface

```
`click.Choice(choices: collections.abc.Iterable[T] | collections.abc.Callable[[click.Context | None], collections.abc.Iterable[T]], case_sensitive: bool = True)`. The first argument may now be a non-iterable callable that receives the current context and returns an iterable of choices.

New public method `click.Choice.get_choices(self, ctx: click.Context | None) -> tuple[T, ...]`. It returns the effective choices: the static tuple, or the callable's result converted to a tuple. When `ctx` is None, the callable receives the current context, or None if no context is active.

Existing methods `convert`, `get_metavar`, `get_missing_message`, `get_invalid_choice_message`, `shell_complete` and `to_info_dict` keep their signatures.
```

## Examples (normative)

```
ZONES = {"eu": ["paris", "berlin"], "us": ["ohio", "oregon"]}

@click.group()
@click.option("--region", default="eu")
def cli(region): pass

@cli.command()
@click.option("--zone", type=click.Choice(lambda ctx: ZONES[ctx.parent.params["region"]]))
def deploy(zone): click.echo(zone)

- `cli --region us deploy --zone ohio` prints `ohio` (exit 0).
- `cli deploy --zone ohio` exits with code 2 and prints `Error: Invalid value for '--zone': 'ohio' is not one of 'paris', 'berlin'.`
- `cli --region us deploy --help` contains `--zone [ohio|oregon]`.
- Shell completion of `cli --region us deploy --zone o` yields `ohio` and `oregon`.

ITEMS = {"fruit": ["apple", "pear"], "veg": ["leek"]}

@click.command()
@click.option("--kind", type=click.Choice(["fruit", "veg"]), default="fruit", is_eager=True)
@click.option("--item", type=click.Choice(lambda ctx: ITEMS[ctx.params.get("kind", "fruit")], case_sensitive=False))
def pick(kind, item): click.echo(item)

- `pick --item LEEK --kind veg` prints `leek`.
- `pick --item apple` prints `apple`.
- `pick --item leek` exits 2 with `Error: Invalid value for '--item': 'leek' is not one of 'apple', 'pear'.`

Other behaviour:

- `click.Choice(lambda ctx: ["only"]).convert("x", None, None)` raises BadParameter with message `'x' is not 'only'.`
- `c = click.Choice(f)`, where `f` raises if called: `c.choices is f`, and `c.to_info_dict()["choices"] is f`. Neither call invokes `f`.
- For `class Color(enum.Enum)`, `click.Choice(Color)` is still static: `.choices == (Color.RED, ...)`.
```

## Out of scope

Passing a callable as `type=` to produce whole parameter types remains unchanged: it still creates a FuncParamType. Click does not cache resolved choices and does not catch or translate exceptions raised by the user callable, for example during help rendering. It does not change parameter processing order. It adds no special message for an empty set of resolved choices. Static Choice behaviour, `nargs` handling, and other param types are not changed.
