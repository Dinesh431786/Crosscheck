import enum

import click
import pytest


def test_r1_iterables_remain_static_and_dynamic_construction_is_lazy():
    """Anything iterable keeps the existing static behaviour, including an `enum.Enum` subclass, which is both iterable and callable."""

    class Color(enum.Enum):
        RED = 1
        BLUE = 2

    class IterableCallable:
        def __iter__(self):
            return iter(("first", "second"))

        def __call__(self, ctx):
            pytest.fail("an iterable must be treated as static")

    assert click.Choice(Color).choices == (Color.RED, Color.BLUE)
    assert click.Choice(IterableCallable()).choices == ("first", "second")
    assert click.Choice(iter(("a", "b"))).choices == ("a", "b")

    def resolve(ctx):
        pytest.fail("Constructing the type never calls the callable.")

    assert click.Choice(resolve).choices is resolve


def test_r2_get_choices_passes_explicit_context_and_never_caches():
    """Results are never cached: each resolution calls the callable again and reflects the context at that moment."""
    seen = []

    def resolve(ctx):
        seen.append(ctx)
        return iter((ctx.params["kind"],))

    choice = click.Choice(resolve)
    command = click.Command("pick")
    ctx = click.Context(command)
    ctx.params["kind"] = "fruit"
    with click.Context(command) as active:
        active.params["kind"] = "other"
        assert choice.get_choices(ctx) == ("fruit",)
        assert choice.get_choices(ctx) == ("fruit",)
        ctx.params["kind"] = "veg"
        assert choice.get_choices(ctx) == ("veg",)

    assert seen == [ctx, ctx, ctx]
    static = click.Choice(["fixed"])
    assert static.get_choices(ctx) is static.choices


def test_r2_conversion_resolves_again_after_context_changes():
    """Results are never cached: each resolution calls the callable again and reflects the context at that moment."""
    choice = click.Choice(lambda ctx: (ctx.params["zone"],))
    ctx = click.Context(click.Command("deploy"))
    ctx.params["zone"] = "paris"
    assert choice.convert("paris", None, ctx) == "paris"

    ctx.params["zone"] = "ohio"
    assert choice.convert("ohio", None, ctx) == "ohio"
    with pytest.raises(click.BadParameter):
        choice.convert("paris", None, ctx)


def test_r2_get_choices_uses_active_context_or_none():
    """If `ctx` is `None`, the currently active context (`click.get_current_context(silent=True)`) is passed instead, which may itself be `None`."""
    seen = []

    def resolve(ctx):
        seen.append(ctx)
        return ["standalone" if ctx is None else ctx.info_name]

    choice = click.Choice(resolve)
    assert choice.get_choices(None) == ("standalone",)
    with click.Context(click.Command("pick"), info_name="active") as ctx:
        assert choice.get_choices(None) == ("active",)
    assert seen == [None, ctx]


def test_r2_callable_exception_propagates_during_resolution_and_help(runner):
    """Exceptions raised by the callable are not caught by Click."""
    error = RuntimeError("choice provider failed")

    def resolve(ctx):
        raise error

    choice = click.Choice(resolve)
    with pytest.raises(RuntimeError) as exc:
        choice.get_choices(None)
    assert exc.value is error

    @click.command()
    @click.option("--zone", type=choice)
    def cli(zone):
        pass

    with pytest.raises(RuntimeError) as exc:
        runner.invoke(cli, ["--help"], catch_exceptions=False)
    assert exc.value is error


def test_r3_conversion_normalizes_and_returns_original_objects():
    """This covers matching through `normalize_choice` (including `case_sensitive=False` and `Context.token_normalize_func`) and the returned value, which is the original resolved choice object."""

    class Zone(enum.Enum):
        NORTH_WEST = 1
        SOUTH_EAST = 2

    ctx = click.Context(
        click.Command("deploy"), token_normalize_func=lambda token: token.replace("_", "-")
    )
    ctx.params["zones"] = list(Zone)
    choice = click.Choice(lambda ctx: ctx.params["zones"], case_sensitive=False)
    assert choice.convert("north-west", None, ctx) is Zone.NORTH_WEST

    sensitive = click.Choice(lambda ctx: ctx.params["zones"])
    assert sensitive.convert("NORTH-WEST", None, ctx) is Zone.NORTH_WEST
    with pytest.raises(click.BadParameter):
        sensitive.convert("north-west", None, ctx)


def test_r3_conversion_uses_overridden_normalize_choice():
    """This covers matching through `normalize_choice`."""

    class AliasChoice(click.Choice):
        def normalize_choice(self, choice, ctx):
            return super().normalize_choice(choice, ctx).removeprefix("alias:")

    choice = AliasChoice(lambda ctx: ["alias:paris"])
    assert choice.convert("paris", None, None) == "alias:paris"


@pytest.mark.parametrize(
    ("choices", "value", "message"),
    [
        (["only"], "x", "'x' is not 'only'."),
        (["paris", "berlin"], "ohio", "'ohio' is not one of 'paris', 'berlin'."),
        ([], "x", None),
    ],
)
def test_r3_invalid_choice_message_matches_static_choice(choices, value, message):
    """An invalid value fails with the same message a static Choice of the resolved choices would produce, singular or plural by the number of resolved choices."""
    choice = click.Choice(lambda ctx: iter(choices))
    static = click.Choice(choices)
    expected = static.get_invalid_choice_message(value, None)
    if message is not None:
        assert expected == message
    assert choice.get_invalid_choice_message(value, None) == expected
    with pytest.raises(click.BadParameter) as exc:
        choice.convert(value, None, None)
    assert exc.value.message == expected


def test_r4_help_and_usage_show_normalized_metavars(runner):
    """Help and usage use the resolved choices of the context being rendered."""

    default_choices = ("A_ONE", "B_TWO", "C_THREE")

    def resolve(ctx):
        return ctx.params.get("choices", default_choices)

    choice = click.Choice(resolve, case_sensitive=False)

    @click.command(context_settings={"token_normalize_func": lambda s: s.replace("_", "-")})
    @click.option("--choices", multiple=True, default=default_choices)
    @click.option("--zone", type=choice)
    @click.argument("destination", type=choice, required=True)
    def cli(choices, zone, destination):
        pass

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0, result.output
    usage = next(line for line in result.output.splitlines() if line.startswith("Usage:"))
    assert "{a-one|b-two|c-three}" in usage
    assert "--zone [a-one|b-two|c-three]" in result.output


def test_r4_hidden_choices_metavar_deduplicates_resolved_type_names(runner):
    """With `show_choices=False` on the option, the metavar lists the deduplicated type names of the resolved choices, e.g. `[TEXT]`."""
    choice = click.Choice(lambda ctx: ctx.obj)

    @click.command()
    @click.option("--zone", type=choice, show_choices=False)
    def cli(zone):
        pass

    text = runner.invoke(cli, ["--help"], obj=("north", "south"))
    assert text.exit_code == 0, text.output
    assert "--zone [TEXT]" in text.output

    mixed = runner.invoke(cli, ["--help"], obj=("north", "south", 1, 2))
    assert mixed.exit_code == 0, mixed.output
    assert "--zone [TEXT|INTEGER]" in mixed.output


def test_r4_missing_required_argument_lists_resolved_choices(runner):
    """The missing-value message for a required dynamic-choice argument lists the resolved choices, as the static one does."""
    zones = ("north", "south")
    dynamic = click.Choice(lambda ctx: ctx.obj)
    static = click.Choice(zones)

    def command(choice):
        @click.command()
        @click.argument("zone", type=choice, required=True)
        def deploy(zone):
            pass

        return deploy

    result = runner.invoke(command(dynamic), [], obj=zones)
    expected = runner.invoke(command(static), [])
    assert result.exit_code == expected.exit_code == 2
    assert static.get_missing_message(click.Argument(["zone"]), None) in expected.output
    assert static.get_missing_message(click.Argument(["zone"]), None) in result.output


@pytest.mark.parametrize("case_sensitive", [True, False])
def test_r5_shell_completion_uses_context_and_static_prefix_rules(case_sensitive):
    """`Choice.shell_complete(ctx, param, incomplete)` completes from the resolved choices of `ctx`, with the same prefix and case-sensitivity rules as a static Choice."""
    choice = click.Choice(lambda ctx: ctx.obj, case_sensitive=case_sensitive)
    param = click.Option(["--zone"], type=choice)
    command = click.Command("deploy", params=[param])
    for zones in [("Oregon", "ohio", "paris"), ("Oslo", "oxford", "rome")]:
        ctx = click.Context(command, obj=zones)
        static = click.Choice(zones, case_sensitive=case_sensitive)
        static_param = click.Option(["--zone"], type=static)
        for prefix in ("o", "O", "p", ""):
            actual = choice.shell_complete(ctx, param, prefix)
            expected = static.shell_complete(ctx, static_param, prefix)
            assert [item.value for item in actual] == [item.value for item in expected]


def test_r5_prompt_lists_choices_and_validates_input(runner):
    """Prompt input is validated against the resolved choices."""
    choice = click.Choice(lambda ctx: ctx.obj)

    @click.command()
    @click.option("--zone", type=choice, prompt="Text", show_choices=True)
    def cli(zone):
        click.echo(f"selected: {zone}")

    result = runner.invoke(cli, [], obj=("a", "b"), input="x\nb\n")
    assert result.exit_code == 0, result.output
    assert "Text (a, b):" in result.output
    assert "'x' is not one of 'a', 'b'." in result.output
    assert "selected: b" in result.output
    assert "selected: x" not in result.output


@pytest.mark.parametrize("case_sensitive", [True, False])
def test_r6_introspection_and_repr_do_not_resolve_choices(case_sensitive):
    """It does not call the callable, so `Context.to_info_dict()` works even if the callable would fail."""

    def resolve(ctx):
        pytest.fail("introspection must not resolve choices")

    choice = click.Choice(resolve, case_sensitive=case_sensitive)
    info = choice.to_info_dict()
    assert info["choices"] is resolve
    assert info["case_sensitive"] is case_sensitive
    assert info["param_type"] == "Choice"
    assert info["name"] == "choice"

    option = click.Option(["--zone"], type=choice)
    with click.Context(click.Command("deploy", params=[option])) as ctx:
        params = ctx.to_info_dict()["command"]["params"]
        zone = next(param for param in params if param["name"] == "zone")
    assert zone["type"]["choices"] is resolve
    repr(choice)


@pytest.mark.parametrize(
    ("eager", "args", "status", "output"),
    [
        (False, ["--kind", "veg", "--item", "leek"], 0, "leek"),
        (False, ["--item", "leek", "--kind", "veg"], 2, "'leek' is not one of 'apple', 'pear'."),
        (True, ["--item", "LEEK", "--kind", "veg"], 0, "leek"),
        (True, ["--item", "apple"], 0, "apple"),
        (True, ["--item", "leek"], 2, "'leek' is not one of 'apple', 'pear'."),
    ],
)
def test_r7_invocation_order_and_eager_siblings(runner, eager, args, status, output):
    """A callable that reads a sibling via `ctx.params` therefore sees that sibling's value only if it was processed first."""
    items = {"fruit": ["apple", "pear"], "veg": ["leek"]}
    choice = click.Choice(lambda ctx: items[ctx.params.get("kind", "fruit")], case_sensitive=False)

    @click.command()
    @click.option("--kind", type=click.Choice(["fruit", "veg"]), default="fruit", is_eager=eager)
    @click.option("--item", type=choice)
    def pick(kind, item):
        click.echo(item)

    result = runner.invoke(pick, args)
    assert result.exit_code == status, result.output
    if status == 0:
        assert result.stdout.strip() == output
    else:
        assert f"Error: Invalid value for '--item': {output}" in result.output


@pytest.mark.parametrize("kind_declared_first", [True, False])
def test_r7_omitted_parameters_follow_declaration_order(runner, kind_declared_first):
    """Parameters are processed in their normal order: invocation order with eager parameters first, then declaration order for parameters not given on the command line."""
    choice = click.Choice(lambda ctx: ["leek"] if "kind" in ctx.params else ["apple"])
    kind = click.Option(["--kind"], default="veg")
    item = click.Option(["--item"], type=choice, default="leek" if kind_declared_first else "apple")
    params = [kind, item] if kind_declared_first else [item, kind]
    command = click.Command("pick", params=params, callback=lambda kind, item: click.echo(item))

    result = runner.invoke(command, [])
    assert result.exit_code == 0, result.output
    assert result.stdout.strip() == ("leek" if kind_declared_first else "apple")


def test_r7_parent_values_are_available_in_subcommand(runner):
    """Values from parent groups, read via `ctx.parent.params`, are always available in a subcommand."""
    zones = {"eu": ["paris", "berlin"], "us": ["ohio", "oregon"]}

    @click.group()
    @click.option("--region", default="eu")
    def cli(region):
        pass

    @cli.command()
    @click.option("--zone", type=click.Choice(lambda ctx: zones[ctx.parent.params["region"]]))
    def deploy(zone):
        click.echo(zone)

    valid = runner.invoke(cli, ["--region", "us", "deploy", "--zone", "ohio"])
    assert valid.exit_code == 0, valid.output
    assert valid.stdout.strip() == "ohio"

    invalid = runner.invoke(cli, ["deploy", "--zone", "ohio"])
    assert invalid.exit_code == 2, invalid.output
    assert "Error: Invalid value for '--zone': 'ohio' is not one of 'paris', 'berlin'." in invalid.output

    help_result = runner.invoke(cli, ["--region", "us", "deploy", "--help"])
    assert help_result.exit_code == 0, help_result.output
    assert "--zone [ohio|oregon]" in help_result.output

    completion = runner.invoke(
        cli,
        [],
        prog_name="cli",
        env={
            "_CLI_COMPLETE": "bash_complete",
            "COMP_WORDS": "cli --region us deploy --zone o",
            "COMP_CWORD": "5",
        },
    )
    assert completion.exit_code == 0, completion.output
    assert completion.stdout.splitlines() == ["plain,ohio", "plain,oregon"]
