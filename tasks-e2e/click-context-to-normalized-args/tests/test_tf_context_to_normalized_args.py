from enum import Enum

import pytest

import click
from click.core import ParameterSource
from click.testing import CliRunner


def test_r1_uses_only_present_command_parameters_in_declaration_order():
    """Options are emitted first, in the order they appear in `ctx.command.params`."""
    @click.command()
    @click.argument("zeta_arg")
    @click.option("--zeta")
    @click.argument("alpha_arg")
    @click.option("--alpha")
    @click.option("--hidden", expose_value=False)
    @click.option("--removed")
    @click.option("--unset")
    @click.option("--empty", multiple=True)
    def cli(**params):
        pass

    with cli.make_context(
        "cli", ["one", "--alpha=A", "two", "--zeta=Z", "--hidden=H", "--removed=R"]
    ) as ctx:
        del ctx.params["removed"]
        ctx.params.update(help=True, unrelated="not a parameter")
        assert ctx.to_args(include_defaults=True) == [
            "--zeta", "Z", "--alpha", "A", "one", "two"
        ]


def test_r1_returns_new_list_without_mutating_context():
    """`Context.to_args()` returns a new `list[str]` built only from the context's own command parameters and `ctx.params`, without mutating the context."""
    @click.command()
    @click.option("--tag", multiple=True)
    @click.argument("target")
    def cli(tag, target):
        pass

    with cli.make_context("cli", ["dest", "--tag=a", "--tag=b"]) as ctx:
        params = ctx.params.copy()
        sources = {name: ctx.get_parameter_source(name) for name in params}
        first = ctx.to_args()
        second = ctx.to_args()
        assert isinstance(first, list)
        assert first == second == ["--tag", "a", "--tag", "b", "dest"]
        assert first is not second
        first.clear()
        assert ctx.to_args() == second
        assert ctx.params == params
        assert {name: ctx.get_parameter_source(name) for name in params} == sources


@pytest.mark.parametrize(
    "argv",
    [["-n", "bob", "-v", "-s"], ["--verbose", "--name=bob", "-q"]],
    ids=["short-aliases", "long-aliases"],
)
def test_r2_equivalent_invocations_use_first_two_character_prefix(argv):
    """The primary name is the first name in `opts`, in declaration order, whose prefix is two characters long (for example `--verbose` for `('-v', '--verbose')`)."""
    @click.command()
    @click.option("-v", "--verbose", is_flag=True)
    @click.option("-n", "++name", "--name", "name")
    @click.option("-q", "-s", is_flag=True)
    def cli(verbose, name, q):
        pass

    with cli.make_context("cli", list(argv)) as ctx:
        assert ctx.to_args() == ["--verbose", "++name", "bob", "-q"]


@pytest.mark.parametrize(
    ("given", "expected"),
    [("--colour", "--color"), ("--no-colour", "--no-color")],
)
def test_r2_paired_flag_selects_name_from_matching_side(given, expected):
    """A `False` value uses the name chosen by the same rule from `secondary_opts`."""
    @click.command()
    @click.option("-c/-C", "--color/--no-color", "--colour/--no-colour", default=True)
    def cli(color):
        pass

    with cli.make_context("cli", [given]) as ctx:
        assert ctx.to_args() == [expected]


def test_r3_flags_counts_and_value_options_render_by_kind():
    """`multiple=True` option: the rendering above is repeated once per element, in order."""
    @click.command()
    @click.option("--quiet", is_flag=True)
    @click.option("--loud", is_flag=True)
    @click.option("-v", "--verbose", count=True)
    @click.option("--retries", count=True)
    @click.option("--label")
    @click.option("--point", nargs=2, type=int)
    @click.option("--entry", type=(str, float), multiple=True)
    def cli(**params):
        pass

    argv = [
        "--entry", "a", "2.5", "--point", "1", "2", "--entry", "b", "3.5",
        "-vvv", "--loud", "--label=",
    ]
    with cli.make_context("cli", argv) as ctx:
        assert ctx.to_args(include_defaults=True) == [
            "--loud", "--verbose", "--verbose", "--verbose", "--label", "",
            "--point", "1", "2", "--entry", "a", "2.5", "--entry", "b", "3.5",
        ]


@pytest.mark.parametrize(
    ("argv", "include_defaults", "expected"),
    [(["--upper"], False, ["--upper"]), ([], False, []), ([], True, ["--lower"])],
)
def test_r3_feature_switch_checks_activation_value(argv, include_defaults, expected):
    """For feature-switch groups, where several options share one parameter name, each option is checked on its own, so only the option whose `flag_value` matches is emitted."""
    @click.command()
    @click.option("--upper", "case", flag_value="upper")
    @click.option("--lower", "case", flag_value="lower", default=True)
    def cli(case):
        pass

    with cli.make_context("cli", list(argv)) as ctx:
        assert ctx.to_args(include_defaults=include_defaults) == expected


def test_r3_multiple_flags_emit_only_matching_elements():
    """For multiple flags, the name is repeated once per element equal to the activation value."""
    @click.command()
    @click.option("--mark", flag_value="marked", multiple=True)
    def cli(mark):
        pass

    with cli.make_context(
        "cli", [], default_map={"mark": ("other", "marked", "marked", "inactive")}
    ) as ctx:
        assert ctx.to_args() == ["--mark", "--mark"]


class Color(Enum):
    RED = "not the member name"


class DisplayPath:
    def __fspath__(self):
        return "some/path"

    def __str__(self):
        return "not the filesystem path"


def test_r4_converts_each_value_to_its_specified_string():
    """Each individual value is converted to a string as follows:"""
    @click.command()
    @click.option("--color", type=click.Choice(Color))
    @click.option("--debug", type=bool)
    @click.option("--enabled", type=bool)
    @click.option("--path", type=click.UNPROCESSED)
    @click.option("--data", type=click.UNPROCESSED)
    @click.argument("number", type=int)
    def cli(**params):
        pass

    with cli.make_context(
        "cli", ["--color", "RED", "--debug", "yes", "--enabled", "no", "2"],
        default_map={"path": DisplayPath(), "data": b"\xc3\xa9\xff"},
    ) as ctx:
        assert ctx.to_args() == [
            "--color", "RED", "--debug", "true", "--enabled", "false",
            "--path", "some/path", "--data", "é\ufffd", "2",
        ]


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (["--tag=x", "--", "head", "1", "2", "-x", "-y"],
         ["--tag", "x", "--", "head", "1", "2", "-x", "-y"]),
        (["head", "1", "2", "-"], ["head", "1", "2", "-"]),
        (["head", "1", "2"], ["head", "1", "2"]),
        (["--tag=-x", "head", "1", "2"], ["--tag", "-x", "head", "1", "2"]),
        (["--", "-head", "1", "2"], ["--", "-head", "1", "2"]),
    ],
)
def test_r5_argument_arity_and_end_of_options_separator(argv, expected):
    """If any emitted argument token starts with `-` and is not exactly `-`, a single `'--'` token is inserted immediately before the first argument token."""
    @click.command()
    @click.argument("head")
    @click.argument("pair", nargs=2, type=int)
    @click.argument("tail", nargs=-1)
    @click.option("--tag")
    def cli(head, pair, tail, tag):
        pass

    with cli.make_context("cli", list(argv)) as ctx:
        assert ctx.to_args() == expected


def test_r6_omits_only_default_sources_unless_requested(monkeypatch):
    """When `include_defaults=True`, parameters from `DEFAULT` are rendered like any other value, still following R1 and R3."""
    monkeypatch.setenv("CLICK_TF_NORMALIZED_ENV", "from-env")

    @click.command()
    @click.option("--ordinary", default="default-option")
    @click.option("--explicit", default="same")
    @click.option("--env", envvar="CLICK_TF_NORMALIZED_ENV", default="from-env")
    @click.option("--mapped", default="from-map")
    @click.option("--color/--no-color", default=False)
    @click.option("--silent", is_flag=True)
    @click.option("--verbose", count=True)
    @click.argument("target", required=False, default="default-arg")
    def cli(**params):
        pass

    with cli.make_context(
        "cli", ["--explicit=same"], default_map={"mapped": "from-map"}
    ) as ctx:
        assert ctx.to_args() == [
            "--explicit", "same", "--env", "from-env", "--mapped", "from-map"
        ]
        assert ctx.to_args(include_defaults=True) == [
            "--ordinary", "default-option", "--explicit", "same", "--env", "from-env",
            "--mapped", "from-map", "--no-color", "default-arg",
        ]


def test_r6_prompt_value_is_emitted_even_when_equal_to_default():
    """Values from `COMMANDLINE`, `ENVIRONMENT`, `DEFAULT_MAP` and `PROMPT` are always emitted, subject to R1 and R3."""
    @click.command()
    @click.option("--name", prompt=True, default="world")
    @click.pass_context
    def cli(ctx, name):
        assert ctx.get_parameter_source("name") is ParameterSource.PROMPT
        assert ctx.to_args() == ["--name", "world"]

    result = CliRunner().invoke(cli, [], input="world\n", catch_exceptions=False)
    assert result.exit_code == 0, result.output


def test_r6_normalized_tokens_round_trip_through_make_context():
    """Re-parsing the result of `to_args()` with the same command (`cmd.make_context(name, ctx.to_args())`) yields the same `params` for options and arguments of the kinds covered above."""
    class Mode(Enum):
        FAST = 1

    @click.command()
    @click.option("-v", "--verbose", count=True)
    @click.option("--color/--no-color", default=True)
    @click.option("--debug", type=bool)
    @click.option("--mode", type=click.Choice(Mode))
    @click.option("--tag", multiple=True)
    @click.option("--point", type=(int, float))
    @click.option("--name", default="world")
    @click.argument("src", nargs=-1)
    def cli(**params):
        pass

    argv = [
        "a", "-vv", "--no-color", "--debug=no", "--tag=x", "--point", "1", "2.5",
        "--tag", "y", "--mode=FAST", "--", "-b",
    ]
    with cli.make_context("cli", argv) as original:
        with cli.make_context("cli", original.to_args()) as reparsed:
            assert reparsed.params == original.params


@pytest.mark.parametrize("chain", [False, True], ids=["group", "chain"])
def test_r7_group_and_subcommands_serialize_only_their_own_parameters(chain):
    """For a `Group` context, chained or not, `to_args()` serializes only the group's own parameters."""
    captured = {}

    @click.group(chain=chain)
    @click.option("--root")
    @click.pass_context
    def cli(ctx, root):
        captured["group"] = ctx.to_args()

    @cli.command()
    @click.option("-n", "--name")
    @click.argument("item")
    @click.pass_context
    def first(ctx, name, item):
        captured["first"] = ctx.to_args()

    @cli.command()
    @click.option("-v", "--verbose", is_flag=True)
    @click.pass_context
    def second(ctx, verbose):
        captured["second"] = ctx.to_args()

    argv = ["--root=top", "first", "-n", "bob", "item"]
    expected = {"group": ["--root", "top"], "first": ["--name", "bob", "item"]}
    if chain:
        argv.extend(["second", "-v"])
        expected["second"] = ["--verbose"]

    result = CliRunner().invoke(cli, argv, catch_exceptions=False)
    assert result.exit_code == 0, result.output
    assert captured == expected
