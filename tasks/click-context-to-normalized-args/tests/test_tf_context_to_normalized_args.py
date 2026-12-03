from enum import Enum
from pathlib import Path

import click
import pytest
from click.core import ParameterSource
from click.testing import CliRunner


def test_r1_uses_own_command_and_declaration_order():
    """All Option tokens come first, in parameter declaration order; then all Argument tokens, in declaration order."""
    group = click.Group("cli", params=[click.Option(["--parent"])])
    child = click.Command(
        "child",
        params=[
            click.Argument(["first"]),
            click.Option(["--zulu"]),
            click.Argument(["second"]),
            click.Option(["--alpha"]),
        ],
    )
    group.add_command(child)
    child_args = ["--alpha", "A", "one", "--zulu", "Z", "two"]
    with group.make_context("cli", ["--parent", "P", "child", *child_args]) as parent:
        with child.make_context("child", child_args, parent=parent) as ctx:
            assert ctx.to_args() == ["--zulu", "Z", "--alpha", "A", "one", "two"]
            assert parent.to_args() == ["--parent", "P"]


def test_r1_uses_get_params():
    """built from the context's own command parameters (ctx.command.get_params(ctx))"""
    class Command(click.Command):
        def get_params(self, ctx):
            return [click.Option(["--extra"]), *super().get_params(ctx)]

    command = Command("cli", params=[click.Option(["--regular"])])
    with command.make_context("cli", ["--regular", "r", "--extra", "e"]) as ctx:
        assert ctx.to_args() == ["--extra", "e", "--regular", "r"]


def test_r1_skips_missing_and_none_even_with_defaults():
    """A parameter is skipped if its name is not in ctx.params (so `expose_value=False` params such as `--help` and `--version` are never emitted) or its value is `None`."""
    command = click.Command(
        "cli",
        params=[
            click.Option(["--hidden"], expose_value=False),
            click.Option(["--removed"]),
            click.Option(["--unset"]),
            click.Option(["--shown"]),
            click.Argument(["optional"], required=False),
        ],
    )
    args = ["--hidden", "secret", "--removed", "gone", "--shown", "keep"]
    with command.make_context("cli", args) as ctx:
        del ctx.params["removed"]
        assert ctx.to_args(include_defaults=True) == ["--shown", "keep"]


def test_r1_filters_only_default_source(monkeypatch):
    """Values from any other source (COMMANDLINE, ENVIRONMENT, DEFAULT_MAP, PROMPT, or no recorded source) are emitted."""
    monkeypatch.setenv("CLICK_NORMALIZED_TEST_VALUE", "env")
    command = click.Command(
        "cli",
        params=[
            click.Option(["--explicit"], default="same"),
            click.Option(["--environment"], envvar="CLICK_NORMALIZED_TEST_VALUE"),
            click.Option(["--mapped"], default="map"),
            click.Option(["--defaulted"], default="default"),
            click.Argument(["fallback"], required=False, default="arg-default"),
        ],
    )
    with command.make_context(
        "cli", ["--explicit", "same"], default_map={"mapped": "map"}
    ) as ctx:
        non_defaults = ["--explicit", "same", "--environment", "env", "--mapped", "map"]
        assert ctx.to_args() == non_defaults
        assert ctx.to_args(include_defaults=False) == non_defaults
        assert ctx.to_args(include_defaults=True) == [
            *non_defaults, "--defaulted", "default", "arg-default"
        ]


def test_r1_emits_prompt_source():
    """Values from any other source (COMMANDLINE, ENVIRONMENT, DEFAULT_MAP, PROMPT, or no recorded source) are emitted."""
    @click.command()
    @click.option("--label", prompt=True, default="sample")
    @click.pass_context
    def command(ctx, label):
        return ctx

    result = CliRunner().invoke(command, input="\n", standalone_mode=False)
    assert result.exit_code == 0, result.exception
    ctx = result.return_value
    assert ctx.get_parameter_source("label") is ParameterSource.PROMPT
    assert ctx.to_args() == ["--label", "sample"]


def test_r1_emits_values_without_recorded_source():
    """Values from any other source (COMMANDLINE, ENVIRONMENT, DEFAULT_MAP, PROMPT, or no recorded source) are emitted."""
    command = click.Command("cli", params=[click.Option(["--manual"], type=int)])
    with click.Context(command) as ctx:
        ctx.params["manual"] = 0
        assert ctx.get_parameter_source("manual") is None
        assert ctx.to_args() == ["--manual", "0"]


def test_r1_returns_new_list_without_modifying_context():
    """The method does not modify the context."""
    command = click.Command(
        "cli",
        params=[click.Option(["--tag"], multiple=True), click.Option(["--other"], default="d")],
    )
    with command.make_context("cli", ["--tag", "a", "--tag", "b"]) as ctx:
        params_before = dict(ctx.params)
        sources_before = {name: ctx.get_parameter_source(name) for name in params_before}
        expected = ["--tag", "a", "--tag", "b", "--other", "d"]
        first = ctx.to_args(include_defaults=True)
        second = ctx.to_args(include_defaults=True)
        assert isinstance(first, list)
        assert first == second == expected
        assert first is not second
        first.clear()
        assert second == expected
        assert ctx.params == params_before
        assert {name: ctx.get_parameter_source(name) for name in params_before} == sources_before


def test_r2_first_two_character_prefix_else_first_alias():
    """An option's canonical name is the first entry of `opts`, in declaration order, whose prefix is two characters long (e.g. `--name`)."""
    command = click.Command(
        "cli",
        params=[
            click.Option(["-n", "--zulu-name", "--alpha-name"]),
            click.Option(["-z", "-a"]),
            click.Option(["+x", "++zulu", "--alpha"]),
            click.Option(["-b"], is_flag=True),
            click.Option(["-c"], is_flag=True),
        ],
    )
    args = ["-bc", "--alpha-name=a b", "-a", "x", "--alpha=y"]
    with command.make_context("cli", args) as ctx:
        assert ctx.to_args() == ["--zulu-name", "a b", "-z", "x", "++zulu", "y", "-b", "-c"]


@pytest.mark.parametrize(
    ("alias", "expected"),
    [("--alpha", "--zulu"), ("-N", "--no-zulu")],
)
def test_r2_canonical_boolean_side_aliases(alias, expected):
    """For the negative side of a boolean flag, the same rule is applied to `secondary_opts`."""
    command = click.Command(
        "cli",
        params=[click.Option(["-y/-N", "--zulu/--no-zulu", "--alpha/--no-alpha"])],
    )
    with command.make_context("cli", [alias]) as ctx:
        assert ctx.to_args() == [expected]


def test_r2_secondary_alias_falls_back_to_first_short_name():
    """For the negative side of a boolean flag, the same rule is applied to `secondary_opts`."""
    command = click.Command(
        "cli", params=[click.Option(["--color/-Z", "--colour/-A"])]
    )
    with command.make_context("cli", ["-A"]) as ctx:
        assert ctx.to_args() == ["-Z"]


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        ([], ["--no-color"]),
        (["--color", "--quiet", "-vvv"], ["--color", "--quiet", "--verbose", "--verbose", "--verbose"]),
    ],
)
def test_r3_boolean_flags_and_counts(args, expected):
    """Boolean flag without secondary opts: emit the canonical name if the value is truthy, otherwise nothing."""
    command = click.Command(
        "cli",
        params=[
            click.Option(["--color/--no-color"], default=False),
            click.Option(["--quiet"], is_flag=True),
            click.Option(["-v", "--verbose"], count=True),
        ],
    )
    with command.make_context("cli", args.copy()) as ctx:
        assert ctx.to_args(include_defaults=True) == expected


@pytest.mark.parametrize(
    ("args", "without_defaults", "with_defaults"),
    [([], [], ["--lower"]), (["--upper"], ["--upper"], ["--upper"])],
)
def test_r3_feature_switches_check_each_option(args, without_defaults, with_defaults):
    """each option sharing the name is checked independently."""
    command = click.Command(
        "cli",
        params=[
            click.Option(["--upper", "transform"], flag_value="upper"),
            click.Option(["--lower", "transform"], flag_value="lower", default=True),
        ],
    )
    with command.make_context("cli", args.copy()) as ctx:
        assert ctx.to_args() == without_defaults
        assert ctx.to_args(include_defaults=True) == with_defaults


def test_r3_equal_falsy_flag_values_emit_every_matching_option():
    """each option sharing the name is checked independently."""
    command = click.Command(
        "cli",
        params=[
            click.Option(["--zero", "value"], flag_value=0, type=int),
            click.Option(["--reset", "value"], flag_value=0, type=int),
            click.Option(["--one", "value"], flag_value=1, type=int),
        ],
    )
    with command.make_context("cli", ["--reset"]) as ctx:
        assert ctx.to_args() == ["--zero", "--reset"]


def test_r4_value_groups_and_fixed_and_variadic_arguments():
    """`multiple=True`: one group per item in order, where each group is formatted by the previous two rules"""
    command = click.Command(
        "cli",
        params=[
            click.Option(["--tag"], multiple=True),
            click.Option(["--point"], nargs=2, type=int),
            click.Option(["--item"], type=click.Tuple([str, int]), multiple=True),
            click.Option(["--entry"], type=click.Tuple([str, int])),
            click.Argument(["pair"], nargs=2, type=int),
            click.Argument(["rest"], nargs=-1),
        ],
    )
    with command.make_context(
        "cli",
        [
            "--item", "first", "07", "--tag", "a", "--point", "01", "2",
            "--item", "second", "8", "--tag", "b", "--entry", "key", "09",
            "003", "04", "tail", "end",
        ],
    ) as ctx:
        assert ctx.to_args() == [
            "--tag", "a", "--tag", "b", "--point", "1", "2",
            "--item", "first", "7", "--item", "second", "8", "--entry", "key", "9",
            "3", "4", "tail", "end",
        ]


def test_r4_omits_empty_multiple_and_variadic_values():
    """An empty multiple value emits nothing."""
    command = click.Command(
        "cli",
        params=[
            click.Option(["--tag"], multiple=True),
            click.Option(["--point"], nargs=2, type=int, multiple=True),
            click.Option(["--text"], default=""),
            click.Argument(["rest"], nargs=-1),
        ],
    )
    with command.make_context("cli", []) as ctx:
        assert ctx.to_args(include_defaults=True) == ["--text", ""]


def test_r5_converts_values_with_str_or_enum_name():
    """Each individual value is converted to a string with `str(value)`, except `enum.Enum` instances, which are converted with their `.name`."""
    class Color(Enum):
        RED = 1
        BLUE = 2

    command = click.Command(
        "cli",
        params=[
            click.Option(["--values"], type=click.Tuple([int, float, bool])),
            click.Option(["--path"], type=click.Path(path_type=Path)),
            click.Option(["-c"], type=click.Choice(Color)),
            click.Argument(["colors"], type=click.Choice(Color), nargs=-1),
        ],
    )
    with command.make_context(
        "cli", ["--values", "03", "1.50", "yes", "--path", "a/b", "-c", "RED", "BLUE", "RED"]
    ) as ctx:
        assert ctx.to_args() == [
            "--values", "3", "1.5", "True", "--path", str(Path("a/b")), "-c", "RED", "BLUE", "RED"
        ]


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["--", "plain", "a-b"], ["plain", "a-b"]),
        (["--", "plain", "-x", "--y"], ["--", "plain", "-x", "--y"]),
        (["--", "-"], ["--", "-"]),
    ],
)
def test_r6_delimiter_depends_only_on_emitted_arguments(args, expected):
    """If at least one emitted Argument token starts with `-`, a single `"--"` token is inserted immediately before the first Argument token."""
    command = click.Command(
        "cli",
        params=[
            click.Option(["--name"]),
            click.Argument(["head"]),
            click.Argument(["items"], nargs=-1),
        ],
    )
    with command.make_context("cli", ["--name=-option-value", *args]) as ctx:
        assert ctx.to_args() == ["--name", "-option-value", *expected]


@pytest.fixture
def normalization_command():
    @click.command()
    @click.option("-n", "--count", type=int, default=1)
    @click.option("--name")
    @click.option("-v", "--verbose", count=True)
    @click.option("--color/--no-color", default=False)
    @click.option("--tag", multiple=True)
    @click.option("--point", nargs=2, type=int)
    @click.argument("src")
    @click.argument("rest", nargs=-1)
    def command(**params):
        pass

    return command


def test_r7_equivalent_syntax_has_identical_normalized_tokens(normalization_command):
    """two invocations of the same command that produce the same `ctx.params` and the same parameter sources produce identical `to_args()` lists"""
    command = normalization_command
    first = ["--name=x", "-vv", "a", "-n", "3", "--tag", "t1", "--tag=t2", "b", "c"]
    second = ["a", "b", "c", "--count", "3", "--tag=t1", "-v", "--tag", "t2", "--verbose", "--name", "x"]
    different = ["b", "c", "a", *second[3:]]
    expected = [
        "--count", "3", "--name", "x", "--verbose", "--verbose",
        "--tag", "t1", "--tag", "t2", "a", "b", "c",
    ]
    with command.make_context("cli", first) as ctx:
        assert ctx.to_args() == expected
    with command.make_context("cli", second) as ctx:
        assert ctx.to_args() == expected
    with command.make_context("cli", different) as ctx:
        assert ctx.to_args() != expected


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["a"], ["--count", "1", "--no-color", "a"]),
        (
            ["--point", "1", "2", "--color", "-vv", "--tag=x", "--", "-x", "tail"],
            ["--count", "1", "--verbose", "--verbose", "--color", "--tag", "x", "--point", "1", "2", "--", "-x", "tail"],
        ),
    ],
)
def test_r7_round_trip_including_defaults(normalization_command, args, expected):
    """for a command without callbacks that transform values, `command.make_context(name, ctx.to_args(include_defaults=True)).params` equals `ctx.params`."""
    command = normalization_command
    with command.make_context("cli", args.copy()) as ctx:
        normalized = ctx.to_args(include_defaults=True)
        assert normalized == expected
        with command.make_context("cli", normalized) as reparsed:
            assert reparsed.params == ctx.params
