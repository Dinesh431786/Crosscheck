import os

import pytest

import click


def _echo(value):
    click.echo(repr(value))


def _assert_value(result, expected):
    assert result.exit_code == 0, (result.output, result.exception)
    assert result.output == f"{expected!r}\n"


@pytest.mark.parametrize(
    ("constructor", "decls"),
    [(click.Option, ["--entries"]), (click.Argument, ["entries"])],
    ids=["option", "argument"],
)
def test_r1_constructor_stores_public_attribute(constructor, decls):
    """The value is stored on the instance as the public attribute `envvar_list_splitter`."""
    implicit = constructor(decls)
    explicit = constructor(decls, envvar_list_splitter=None)
    custom = constructor(decls, envvar_list_splitter=" <-> ")
    assert implicit.envvar_list_splitter is None
    assert explicit.envvar_list_splitter is None
    assert custom.envvar_list_splitter == " <-> "


@pytest.mark.parametrize(
    ("constructor", "decls"),
    [(click.Option, ["--entries"]), (click.Argument, ["entries"])],
    ids=["option", "argument"],
)
def test_r1_constructor_rejects_empty_splitter(constructor, decls):
    """Passing `envvar_list_splitter=""` (empty string) raises `ValueError` at construction time."""
    with pytest.raises(ValueError):
        constructor(decls, envvar_list_splitter="")


class TildeType(click.ParamType):
    name = "tilde-separated text"

    def split_envvar_value(self, rv):
        return rv.split("~")


@pytest.mark.parametrize(
    ("value_type", "raw", "expected"),
    [
        (str, "\t cedar  birch\nmaple ", ("cedar", "birch", "maple")),
        (click.Path(), f"red oak{os.pathsep}blue spruce", ("red oak", "blue spruce")),
        (TildeType(), "red oak~blue spruce", ("red oak", "blue spruce")),
    ],
    ids=["whitespace", "pathsep", "type-method"],
)
def test_r1_none_keeps_type_splitting(runner, value_type, raw, expected):
    """When it is `None`, behaviour is identical to Click 8.5.1."""
    option = click.option(
        "--value", multiple=True, type=value_type, envvar="TF_BASELINE",
        envvar_list_splitter=None,
    )
    cli = click.command()(option(_echo))
    _assert_value(runner.invoke(cli, [], env={"TF_BASELINE": raw}), expected)


@pytest.mark.parametrize(
    ("splitter", "raw", "expected"),
    [
        (",", "a, b,,c,", ("a", "b", "c")),
        ("<>", "<>\t half<open > name \n<> \t <> last\t<>", ("half<open > name", "last")),
        (".*", "\tlog file.*.* result.one*two \n", ("log file", "result.one*two")),
        (" ", "  field\tinside    next  ", ("field\tinside", "next")),
        ("::", "\t north wing \n", ("north wing",)),
    ],
    ids=["example", "literal-token", "not-regex", "space-separator", "no-match"],
)
def test_r2_splits_literally_then_trims_and_drops(runner, splitter, raw, expected):
    """It is split on exactly that string, instead of the type's splitter."""
    option = click.option(
        "--value", multiple=True, envvar="TF_TEXT", envvar_list_splitter=splitter
    )
    cli = click.command()(option(_echo))
    _assert_value(runner.invoke(cli, [], env={"TF_TEXT": raw}), expected)


def test_r2_converts_every_remaining_item(runner):
    """Every resulting item is still converted by the parameter's type."""
    @click.command()
    @click.option(
        "--value", multiple=True, type=int, envvar="TF_NUMBERS",
        envvar_list_splitter="=>",
    )
    def cli(value):
        _echo(value)

    result = runner.invoke(cli, [], env={"TF_NUMBERS": "=> -17 => \t =>0=>+42 "})
    _assert_value(result, (-17, 0, 42))


def test_r2_applies_to_variadic_arguments(runner):
    """The parameter is multi-value (`multiple=True` or `nargs != 1`, including `nargs=-1` arguments)."""
    @click.command()
    @click.argument("value", nargs=-1, envvar="TF_INPUTS", envvar_list_splitter="//")
    def cli(value):
        _echo(value)

    result = runner.invoke(cli, [], env={"TF_INPUTS": " red oak // // west/wing //"})
    _assert_value(result, ("red oak", "west/wing"))


@pytest.mark.parametrize("custom", [False, True], ids=["pathsep", "override"])
def test_r1_r2_file_splitting(runner, tmp_path, monkeypatch, custom):
    """The custom splitter takes precedence over the type's splitter for every type, including `click.Path` and `click.File`."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "red notes.txt").write_text("first", encoding="utf-8")
    (tmp_path / "blue notes.txt").write_text("second", encoding="utf-8")
    splitter = "||" if custom else None
    raw = (
        "||\tred notes.txt || \t || blue notes.txt ||"
        if custom else f"red notes.txt{os.pathsep}blue notes.txt"
    )

    @click.command()
    @click.option(
        "--input-file", multiple=True, type=click.File(encoding="utf-8"),
        envvar="TF_FILES", envvar_list_splitter=splitter,
    )
    def cli(input_file):
        _echo(tuple(file.read() for file in input_file))

    _assert_value(runner.invoke(cli, [], env={"TF_FILES": raw}), ("first", "second"))


@pytest.mark.parametrize("value_type", [click.Path(), TildeType()], ids=["path", "type-method"])
def test_r2_overrides_the_type_splitter(runner, value_type):
    """The custom splitter takes precedence over the type's splitter for every type."""
    @click.command()
    @click.option(
        "--value", multiple=True, type=value_type, envvar="TF_OVERRIDE",
        envvar_list_splitter="<->",
    )
    def cli(value):
        _echo(value)

    result = runner.invoke(cli, [], env={"TF_OVERRIDE": " dock~side <->\t upper deck "})
    _assert_value(result, ("dock~side", "upper deck"))


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        (" first choice ++\tsecond choice ", "ignored++also ignored", ("first choice", "second choice")),
        ("", "  backup ++ ++ reserve ", ("backup", "reserve")),
        (None, " lower + deck ++ upper ", ("lower + deck", "upper")),
    ],
    ids=["first-wins", "skip-empty", "skip-unset"],
)
def test_r3_envvar_list_uses_first_nonempty_name(runner, first, second, expected):
    """This covers an explicit `envvar=` given as a string or as a list of names (the first non-empty one is used, as today)."""
    @click.command()
    @click.option(
        "--value", multiple=True, envvar=["TF_FIRST", "TF_SECOND"],
        envvar_list_splitter="++",
    )
    def cli(value):
        _echo(value)

    result = runner.invoke(cli, [], env={"TF_FIRST": first, "TF_SECOND": second})
    _assert_value(result, expected)


def test_r3_auto_envvar_prefix_for_option(runner):
    """It also covers a name derived from `Context.auto_envvar_prefix` (`{PREFIX}_{NAME}`) for options."""
    @click.command()
    @click.option("--build-target", multiple=True, envvar_list_splitter=";;")
    def cli(build_target):
        _echo(build_target)

    result = runner.invoke(
        cli, [], auto_envvar_prefix="TF_BUILD",
        env={"TF_BUILD_BUILD_TARGET": " local;debug ;; \t ;; remote release ;;"},
    )
    _assert_value(result, ("local;debug", "remote release"))


@pytest.mark.parametrize(
    ("nargs", "splitter", "raw", "expected"),
    [
        (2, ",", "a,b, c,d", (("a", "b"), ("c", "d"))),
        (2, "@@", " first @@ @@ two words @@ third @@ fourth @@", (("first", "two words"), ("third", "fourth"))),
        (3, "|", "|one| \t |two|three|four||five|six|", (("one", "two", "three"), ("four", "five", "six"))),
    ],
    ids=["example", "filtered-pairs", "filtered-triples"],
)
def test_r4_groups_after_filtering(runner, nargs, splitter, raw, expected):
    """The split, stripped and filtered items are grouped into tuples of `nargs` items, in order."""
    option = click.option(
        "--value", multiple=True, nargs=nargs, envvar="TF_GROUPS",
        envvar_list_splitter=splitter,
    )
    cli = click.command()(option(_echo))
    _assert_value(runner.invoke(cli, [], env={"TF_GROUPS": raw}), expected)


def test_r4_normative_option_count_error(runner):
    """Error: Invalid value for '--pt': Takes 2 values but 3 were given."""
    @click.command()
    @click.option("--pt", nargs=2, envvar="TF_POINT", envvar_list_splitter=",")
    def cli(pt):
        _echo(pt)

    result = runner.invoke(cli, [], env={"TF_POINT": "a,b,c"})
    assert result.exit_code == 2
    assert "Error: Invalid value for '--pt': Takes 2 values but 3 were given." in result.output


@pytest.mark.parametrize("kind", ["option", "argument"])
@pytest.mark.parametrize(
    ("raw", "baseline_raw"),
    [("@@ first @@ \t @@", "first"), (" first @@ second @@@@ third ", "first second third")],
    ids=["too-few-after-filtering", "too-many-after-filtering"],
)
def test_r4_fixed_arity_keeps_existing_count_error(runner, kind, raw, baseline_raw):
    """For a non-multiple parameter with a fixed `nargs > 1`, a wrong item count after splitting produces Click's existing count error."""
    def make_cli(**kwargs):
        param = (
            click.option("--value", **kwargs) if kind == "option"
            else click.argument("value", **kwargs)
        )
        return click.command("check")(param(_echo))

    baseline = make_cli(nargs=2, envvar="TF_FIXED")
    cli = make_cli(nargs=2, envvar="TF_FIXED", envvar_list_splitter="@@")
    old = runner.invoke(baseline, [], env={"TF_FIXED": baseline_raw})
    new = runner.invoke(cli, [], env={"TF_FIXED": raw})
    assert old.exit_code == new.exit_code == 2
    assert new.output.splitlines()[-1] == old.output.splitlines()[-1]


@pytest.mark.parametrize("kind", ["option", "argument"])
@pytest.mark.parametrize(
    ("default_map", "expected"),
    [(None, ("local default", "reserve")), ({"value": "map,item backup"}, ("map,item", "backup"))],
    ids=["parameter-default", "string-default-map"],
)
def test_r5_empty_split_falls_back_without_environment_source(runner, kind, default_map, expected):
    """The value then falls back to `default_map` or to the parameter's default."""
    kwargs = dict(
        nargs=2, default=("local default", "reserve"), envvar="TF_FALLBACK",
        envvar_list_splitter=",",
    )
    param = click.option("--value", **kwargs) if kind == "option" else click.argument("value", **kwargs)

    @click.command()
    @param
    @click.pass_context
    def cli(ctx, value):
        _echo((value, ctx.get_parameter_source("value") == click.ParameterSource.ENVIRONMENT))

    result = runner.invoke(cli, [], env={"TF_FALLBACK": ",\t,, \n,"}, default_map=default_map)
    _assert_value(result, (expected, False))


def test_r5_empty_split_for_repeated_grouped_option(runner):
    """If a custom splitter is set and no items remain after stripping and dropping empties, the environment variable is treated as if it were unset."""
    @click.command()
    @click.option(
        "--pair", nargs=2, multiple=True, default=(("sun rise", "moon set"),),
        envvar="TF_EMPTY_GROUPS", envvar_list_splitter="@@",
    )
    @click.pass_context
    def cli(ctx, pair):
        _echo((pair, ctx.get_parameter_source("pair") == click.ParameterSource.ENVIRONMENT))

    result = runner.invoke(cli, [], env={"TF_EMPTY_GROUPS": " \t @@ \n @@@@ "})
    _assert_value(result, ((("sun rise", "moon set"),), False))


@pytest.mark.parametrize("kind", ["option", "argument"])
def test_r6_single_value_environment_is_unchanged(runner, kind):
    """The env string is passed through unchanged and is not stripped."""
    kwargs = dict(envvar="TF_SINGLE", envvar_list_splitter="||")
    param = click.option("--value", **kwargs) if kind == "option" else click.argument("value", **kwargs)
    cli = click.command()(param(_echo))
    raw = "\t north || south \n "
    _assert_value(runner.invoke(cli, [], env={"TF_SINGLE": raw}), raw)


@pytest.mark.parametrize("raw", [None, "env@@ignored"], ids=["env-unset", "env-present"])
def test_r6_repeated_command_line_values_are_not_split(runner, raw):
    """Values given on the command line: they are never split."""
    @click.command()
    @click.option("--value", multiple=True, envvar="TF_CLI", envvar_list_splitter="@@")
    def cli(value):
        _echo(value)

    result = runner.invoke(
        cli, ["--value", "\tleft@@right ", "--value", "@@"], env={"TF_CLI": raw}
    )
    _assert_value(result, ("\tleft@@right ", "@@"))


@pytest.mark.parametrize("raw", ["red@mode", " YeS ", "off", "yes@no"], ids=["exact", "truthy", "falsy", "unrecognized"])
def test_r6_nonboolean_flag_keeps_existing_env_interpretation(runner, raw):
    """Non-boolean flag options: their environment value keeps the existing boolean/`flag_value` interpretation."""
    def make_cli(**kwargs):
        option = click.option(
            "--value", is_flag=True, flag_value="red@mode", default="standby",
            envvar="TF_MODE", **kwargs,
        )
        return click.command()(option(_echo))

    env = {"TF_MODE": raw}
    baseline = runner.invoke(make_cli(), [], env=env)
    custom = runner.invoke(make_cli(envvar_list_splitter="@"), [], env=env)
    assert baseline.exit_code == custom.exit_code == 0, custom.exception
    assert custom.output == baseline.output



def test_r2_parameters_use_their_own_literal_splitters(runner):
    """It is split on exactly that string, instead of the type's splitter."""

    @click.command()
    @click.option(
        "--left", multiple=True, envvar="TF_LEFT", envvar_list_splitter=" / "
    )
    @click.option(
        "--right", multiple=True, envvar="TF_RIGHT", envvar_list_splitter="##"
    )
    def cli(left, right):
        _echo((left, right))

    result = runner.invoke(
        cli, [], env={"TF_LEFT": " east/west / north wing ", "TF_RIGHT": "#1## #2 "}
    )
    _assert_value(result, (("east/west", "north wing"), ("#1", "#2")))


@pytest.mark.parametrize("kind", ["option", "argument"])
def test_r2_fixed_arity_converts_the_filtered_items(runner, kind):
    """Every resulting item is still converted by the parameter's type."""
    kwargs = dict(nargs=3, type=int, envvar="TF_TRIPLE", envvar_list_splitter="~")
    if kind == "option":
        param = click.option("--value", **kwargs)
    else:
        param = click.argument("value", **kwargs)
    cli = click.command()(param(_echo))

    result = runner.invoke(cli, [], env={"TF_TRIPLE": " ~ -8 ~ ~ 21 ~  5 ~"})
    _assert_value(result, (-8, 21, 5))


def test_r5_whitespace_only_env_for_repeated_option(runner):
    """The environment variable is treated as if it were unset."""

    @click.command()
    @click.option(
        "--value", multiple=True, default=("spare part",), envvar="TF_WHITESPACE",
        envvar_list_splitter="@@",
    )
    @click.pass_context
    def cli(ctx, value):
        from_env = ctx.get_parameter_source("value") == click.ParameterSource.ENVIRONMENT
        _echo((value, from_env))

    result = runner.invoke(cli, [], env={"TF_WHITESPACE": " \t \n "})
    _assert_value(result, (("spare part",), False))
