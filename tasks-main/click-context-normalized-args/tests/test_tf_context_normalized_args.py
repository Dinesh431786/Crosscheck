import enum

import pytest

import click


class Color(enum.Enum):
    RED = 1
    BLUE = 2


def test_r1_options_first_in_decorator_order_with_callback_values():
    """'Options are emitted first' and 'the values are read after callbacks have run.'"""
    def adjust(ctx, param, value):
        return value + 1

    @click.command()
    @click.argument("first", type=int, callback=adjust)
    @click.option("--zulu", type=int, callback=adjust, hidden=True)
    @click.argument("second")
    @click.option("--alpha", deprecated=True)
    @click.option("--ignored", expose_value=False)
    def cli(**kwargs):
        pass

    argv = ["--alpha", "old", "2", "--ignored", "skip", "--zulu", "4", "tail"]
    with cli.make_context("cli", argv) as ctx:
        assert ctx.params == {"zulu": 5, "alpha": "old", "first": 3, "second": "tail"}
        assert ctx.to_args(include_defaults=True) == ["--zulu", "5", "--alpha", "old", "3", "tail"]


def test_r1_only_declared_parameters_present_in_params():
    """'Parameters not present in ctx.params are skipped.'"""
    @click.command()
    @click.option("--keep")
    @click.option("--removed")
    @click.argument("item")
    def cli(**kwargs):
        pass

    with cli.make_context(
        "cli", ["--keep", "kept", "--removed", "old", "item"]
    ) as ctx:
        del ctx.params["removed"]
        ctx.params["unrelated"] = "not a command parameter"
        assert ctx.to_args(include_defaults=True) == ["--keep", "kept", "item"]


def test_r1_only_own_params_not_parent_params_or_leftover_args():
    """'built only from the context's own command parameters and their values in ctx.params'"""
    @click.group()
    @click.option("--parent-option")
    def group(parent_option):
        pass

    @group.command(context_settings={"allow_extra_args": True})
    @click.option("--child-option")
    @click.argument("item")
    def child(child_option, item):
        pass

    with group.make_context("group", ["--parent-option", "outer", "child"]) as parent:
        with child.make_context(
            "child", ["--child-option", "inner", "item", "leftover"], parent=parent
        ) as ctx:
            assert ctx.args == ["leftover"]
            assert ctx.to_args() == ["--child-option", "inner", "item"]
            assert parent.to_args() == ["--parent-option", "outer"]


def test_r2_longest_option_first_declared_on_tie_and_normalized_values():
    """'An option is always written using the longest string in its opts, with ties going to the first declared.'"""
    @click.command()
    @click.option("-c", "--count", "--amount", "--number", type=int)
    @click.option("-C", "--color", type=click.Choice(Color))
    def cli(**kwargs):
        pass

    with cli.make_context("cli", ["-C", "RED", "-c", "007"]) as ctx:
        assert ctx.to_args() == ["--amount", "7", "--color", "RED"]


@pytest.mark.parametrize(
    ("spelling", "expected"),
    [('-f', '--feature'), ('-F', '--no-zebra')],
)
def test_r2_paired_flag_aliases_use_longest_and_first_on_tie(spelling, expected):
    """'When the false side of a boolean flag is written, the longest string in its secondary_opts is used, with the same tie rule.'"""
    @click.command()
    @click.option("-f/-F", "--feature/--no-zebra", "--enabled/--no-alpha", "feature")
    def cli(feature):
        pass

    with cli.make_context("cli", [spelling]) as ctx:
        assert ctx.to_args() == [expected]


def test_r3_value_shapes_and_multiple_item_order():
    """'With multiple=True, apply the single-value rule once per item, preserving the order of the stored tuple'"""
    @click.command()
    @click.option("--text")
    @click.option("--pair", nargs=2, type=int)
    @click.option("--point", type=(int, int))
    @click.option("--tag", multiple=True)
    @click.option("--range", nargs=2, type=int, multiple=True)
    @click.option("--paint", type=(click.Choice(Color), int), multiple=True)
    def cli(**kwargs):
        pass

    argv = [
        "--tag=b", "--text=a b=c", "--tag=a", "--tag=b",
        "--pair", "01", "02", "--point", "03", "04",
        "--range", "09", "08", "--range", "07", "06",
        "--paint", "BLUE", "05", "--paint", "RED", "04",
    ]
    with cli.make_context("cli", argv) as ctx:
        assert ctx.to_args() == [
            "--text", "a b=c", "--pair", "1", "2", "--point", "3", "4",
            "--tag", "b", "--tag", "a", "--tag", "b",
            "--range", "9", "8", "--range", "7", "6",
            "--paint", "BLUE", "5", "--paint", "RED", "4",
        ]


def test_r3_none_and_empty_values_emit_nothing_even_when_included():
    """'a value of None emits nothing' and 'an empty tuple emits nothing.'"""
    @click.command()
    @click.option("--empty", callback=lambda ctx, param, value: None)
    @click.option("--pair", nargs=2)
    @click.option("--many", multiple=True)
    @click.option("--points", type=(int, int), multiple=True)
    def cli(**kwargs):
        pass

    with cli.make_context("cli", ["--empty", "discarded"]) as ctx:
        assert ctx.to_args(include_defaults=True) == []


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        ([], ["--no-shout"]),
        (["--shout", "-q", "-vvv"], ["--shout", "--quiet", "--verbose", "--verbose", "--verbose"]),
        (["--no-shout"], ["--no-shout"]),
    ],
)
def test_r4_boolean_flags_and_counters(argv, expected):
    """'A boolean flag with secondary opts emits its canonical primary name when the value is True' and '0 emits nothing.'"""
    @click.command()
    @click.option("--shout/--no-shout", default=False)
    @click.option("-q", "--quiet", is_flag=True)
    @click.option("-v", "--verbose", count=True)
    def cli(**kwargs):
        pass

    with cli.make_context("cli", list(argv)) as ctx:
        assert ctx.to_args(include_defaults=True) == expected


@pytest.mark.parametrize("choice", ["--upper", "--lower"])
def test_r4_only_matching_feature_switch_is_emitted(choice):
    """'In a feature-switch group sharing one parameter name, only the matching option is emitted.'"""
    @click.command()
    @click.option("--upper", "transform", flag_value="upper")
    @click.option("--lower", "transform", flag_value="lower")
    def cli(transform):
        pass

    with cli.make_context("cli", [choice]) as ctx:
        assert ctx.to_args() == [choice]


def test_r4_explicit_flag_value_must_match_stored_value():
    """'A non-boolean flag (one with an explicit flag_value) emits its canonical name only if the stored value equals its flag_value, and nothing otherwise.'"""
    @click.command()
    @click.option("-s", "--select", flag_value="selected")
    @click.option(
        "--discarded", flag_value="original", callback=lambda ctx, param, value: "changed"
    )
    def cli(**kwargs):
        pass

    with cli.make_context("cli", ["-s", "--discarded"]) as ctx:
        assert ctx.params == {"select": "selected", "discarded": "changed"}
        assert ctx.to_args() == ["--select"]


@pytest.mark.parametrize("include_defaults", [False, True])
def test_r5_option_sources(runner, monkeypatch, include_defaults):
    """'Options sourced from COMMANDLINE, ENVIRONMENT, DEFAULT_MAP, or PROMPT are emitted.'"""
    monkeypatch.setenv("CLICK_TEST_NORMALIZED_VALUE", "same")
    contexts = []

    @click.command()
    @click.option("--untouched", default="same")
    @click.option("--explicit", default="same")
    @click.option("--environ", default="same", envvar="CLICK_TEST_NORMALIZED_VALUE")
    @click.option("--mapped", default="same")
    @click.option("--asked", default="same", prompt=True)
    @click.pass_context
    def cli(ctx, **kwargs):
        assert (
            ctx.get_parameter_source("untouched"),
            ctx.get_parameter_source("explicit"),
            ctx.get_parameter_source("environ"),
            ctx.get_parameter_source("mapped"),
            ctx.get_parameter_source("asked"),
        ) == (
            click.ParameterSource.DEFAULT,
            click.ParameterSource.COMMANDLINE,
            click.ParameterSource.ENVIRONMENT,
            click.ParameterSource.DEFAULT_MAP,
            click.ParameterSource.PROMPT,
        )
        if include_defaults:
            contexts.append(ctx.to_args(include_defaults=True))
        else:
            contexts.append(ctx.to_args())

    result = runner.invoke(
        cli, ["--explicit", "same"], input="same\n",
        default_map={"mapped": "same"}, catch_exceptions=False,
    )
    assert result.exit_code == 0, result.output
    expected = ["--explicit", "same", "--environ", "same", "--mapped", "same", "--asked", "same"]
    if include_defaults:
        expected = ["--untouched", "same", *expected]
    assert contexts == [expected]


@pytest.mark.parametrize("include_defaults", [False, True])
def test_r5_arguments_from_default_and_default_map_are_always_emitted(include_defaults):
    """'Arguments are always emitted regardless of source and of include_defaults, so positional order stays intact.'"""
    @click.command()
    @click.argument("first", default="fallback")
    @click.argument("second", default="overridden")
    def cli(first, second):
        pass

    with cli.make_context("cli", [], default_map={"second": "mapped"}) as ctx:
        assert ctx.get_parameter_source("first") == click.ParameterSource.DEFAULT
        assert ctx.get_parameter_source("second") == click.ParameterSource.DEFAULT_MAP
        assert ctx.to_args(include_defaults=include_defaults) == ["fallback", "mapped"]


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (["--label", "x", "RED", "02", "03", "tail"], ["--label", "x", "RED", "2", "3", "tail"]),
        (["--label", "x", "RED", "02", "03", "tail", "--", "-x", "-y"],
         ["--label", "x", "--", "RED", "2", "3", "tail", "-x", "-y"]),
        (["BLUE", "--", "-02", "03"], ["--", "BLUE", "-2", "3"]),
    ],
)
def test_r6_argument_arity_enum_and_separator(argv, expected):
    """'If at least one emitted argument token starts with -, a single' '--' 'token is inserted immediately before the first argument token.'"""
    @click.command()
    @click.option("--label")
    @click.argument("color", type=click.Choice(Color))
    @click.argument("pair", nargs=2, type=int)
    @click.argument("rest", nargs=-1)
    def cli(**kwargs):
        pass

    with cli.make_context("cli", list(argv)) as ctx:
        assert ctx.to_args() == expected


def test_r6_option_value_starting_with_dash_needs_no_separator():
    """'Otherwise no' '--' 'is emitted.'"""
    @click.command()
    @click.option("--label")
    @click.argument("item")
    def cli(label, item):
        pass

    with cli.make_context("cli", ["--label=-x", "item"]) as ctx:
        assert ctx.to_args() == ["--label", "-x", "item"]


@pytest.mark.parametrize(
    ("nargs", "argv", "discard"),
    [(1, [], False), (2, [], False), (-1, [], False),
     (1, ["x"], True), (2, ["x", "y"], True), (-1, ["x"], True)],
)
def test_r6_absent_or_callback_cleared_arguments(nargs, argv, discard):
    """'a value of None emits nothing' and 'an empty tuple or None emits nothing.'"""
    def convert(ctx, param, value):
        return None if discard else value

    @click.command()
    @click.argument("items", nargs=nargs, required=False, callback=convert)
    def cli(items):
        pass

    with cli.make_context("cli", list(argv)) as ctx:
        assert ctx.to_args() == []


def test_r7_equivalent_contexts_normalize_identically():
    """'Two contexts for the same command with equal params and equal sources therefore produce identical lists'"""
    @click.command()
    @click.option("-n", "--name")
    @click.option("-v", "--verbose", count=True)
    @click.option("-i", "--integer", type=int)
    def cli(**kwargs):
        pass

    with cli.make_context("first", ["-vv", "-n", "x", "-i", "007"]) as first:
        actual = first.to_args()
    with cli.make_context("second", ["--name=x", "--verbose", "-v", "--integer=7"]) as second:
        assert second.to_args() == actual == ["--name", "x", "--verbose", "--verbose", "--integer", "7"]


@pytest.mark.parametrize("include_defaults", [False, True])
def test_r7_round_trip_supported_values_with_same_environment_and_map(monkeypatch, include_defaults):
    """'Calling make_context on the result for the same command (with the same environment and default map) yields equal ctx.params'"""
    monkeypatch.setenv("CLICK_TEST_NORMALIZED_LABEL", "from environment")

    @click.command()
    @click.option("-n", "--name", envvar="CLICK_TEST_NORMALIZED_LABEL")
    @click.option("--size", type=int)
    @click.option("--ratio", type=float, default=0.5)
    @click.option("--active", type=bool)
    @click.option("--color", type=click.Choice(Color))
    @click.option("--point", type=(int, float), multiple=True)
    @click.option("-v", "--verbose", count=True)
    @click.option("--shout/--no-shout", default=True)
    @click.option("--fast", flag_value="fast")
    @click.argument("items", nargs=-1)
    def cli(**kwargs):
        pass

    default_map = {"size": 8}
    argv = [
        "--active", "false", "--color", "BLUE", "--point", "002", "3.50",
        "--point", "004", "1.25", "-vv", "--no-shout", "--fast", "--", "text", "-x",
    ]
    with cli.make_context("cli", argv, default_map=default_map) as ctx:
        original = ctx.params.copy()
        normalized = ctx.to_args(include_defaults=include_defaults)
    expected = ["--name", "from environment", "--size", "8"]
    if include_defaults:
        expected.extend(["--ratio", "0.5"])
    expected.extend([
        "--active", "False", "--color", "BLUE", "--point", "2", "3.5",
        "--point", "4", "1.25", "--verbose", "--verbose", "--no-shout",
        "--fast", "--", "text", "-x",
    ])
    assert normalized == expected
    with cli.make_context("cli", normalized, default_map=default_map) as reparsed:
        assert reparsed.params == original


def test_r7_each_call_returns_a_fresh_list_and_preserves_context():
    """'It returns a freshly built list of strings on each call' and 'does not modify the context, its params, or its parameter sources.'"""
    @click.command(context_settings={"allow_extra_args": True})
    @click.option("--name", default="default")
    @click.option("--other", default="other")
    @click.argument("item")
    def cli(**kwargs):
        pass

    with cli.make_context("cli", ["--name", "given", "item", "extra"]) as ctx:
        params = ctx.params.copy()
        sources = {name: ctx.get_parameter_source(name) for name in params}
        extra = ctx.args.copy()
        first = ctx.to_args()
        second = ctx.to_args()
        assert isinstance(first, list)
        assert isinstance(second, list)
        assert first is not second
        assert first == second == ["--name", "given", "item"]
        first[:] = ["changed"]
        assert second == ctx.to_args() == ["--name", "given", "item"]
        assert ctx.params == params
        assert {name: ctx.get_parameter_source(name) for name in params} == sources
        assert ctx.args == extra
