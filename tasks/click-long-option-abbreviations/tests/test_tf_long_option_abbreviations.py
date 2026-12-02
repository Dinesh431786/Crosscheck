import click
import pytest


_ENABLED = {"allow_option_abbreviations": True}


def _invoke(runner, command, args):
    result = runner.invoke(command, args, standalone_mode=False)
    assert result.exit_code == 0, result.exception or result.output
    return result.return_value


def _error(runner, command, args, error_type, **settings):
    result = runner.invoke(command, args, standalone_mode=False, **settings)
    assert isinstance(result.exception, error_type), result.exception
    return result.exception


@pytest.mark.parametrize("settings", [{}, {"allow_option_abbreviations": None}])
def test_r1_root_defaults_to_false(settings):
    """A root context uses `False`."""
    with click.Context(click.Command("archive"), **settings) as ctx:
        assert ctx.allow_option_abbreviations is False


@pytest.mark.parametrize(
    ("parent_setting", "child_settings", "expected"),
    [
        (True, {}, True),
        (True, {"allow_option_abbreviations": None}, True),
        (False, {"allow_option_abbreviations": None}, False),
        (True, {"allow_option_abbreviations": False}, False),
        (False, {"allow_option_abbreviations": True}, True),
    ],
)
def test_r1_context_inherits_or_overrides(parent_setting, child_settings, expected):
    """An explicit `True`/`False` on a child overrides the inherited value."""
    with click.Context(
        click.Command("archive"), allow_option_abbreviations=parent_setting
    ) as parent:
        assert parent.allow_option_abbreviations is parent_setting
        with click.Context(
            click.Command("extract"), parent=parent, **child_settings
        ) as child:
            assert child.allow_option_abbreviations is expected


@pytest.mark.parametrize("default_settings", [{}, {"allow_option_abbreviations": None}])
def test_r1_disabled_keeps_unknown_option_diagnostic(runner, default_settings):
    """An abbreviated token still produces the existing `NoSuchOption` error, with its existing message and suggestions."""
    @click.command(context_settings=default_settings)
    @click.option("--watermark", is_flag=True)
    @click.pass_context
    def cli(ctx, watermark):
        return ctx.allow_option_abbreviations, watermark

    original = _error(runner, cli, ["--watermar"], click.NoSuchOption)
    assert original.possibilities == ["--watermark"]
    cli.context_settings["allow_option_abbreviations"] = False
    disabled = _error(runner, cli, ["--watermar"], click.NoSuchOption)
    assert disabled.option_name == original.option_name
    assert disabled.possibilities == original.possibilities
    assert disabled.format_message() == original.format_message()
    cli.context_settings["allow_option_abbreviations"] = True
    assert _invoke(runner, cli, ["--watermar"]) == (True, True)


@pytest.mark.parametrize(
    ("parent_setting", "child_settings", "enabled"),
    [
        (True, {}, True),
        (True, {"allow_option_abbreviations": None}, True),
        (True, {"allow_option_abbreviations": False}, False),
        (False, {"allow_option_abbreviations": True}, True),
    ],
)
def test_r1_subcommand_uses_resolved_setting(runner, parent_setting, child_settings, enabled):
    """If not given (`None`), a child context inherits the parent's value."""
    @click.group(context_settings={"allow_option_abbreviations": parent_setting})
    def cli():
        pass

    @cli.command(context_settings=child_settings)
    @click.option("--compression-level", type=int)
    @click.pass_context
    def pack(ctx, compression_level):
        return ctx.allow_option_abbreviations, compression_level

    if enabled:
        assert _invoke(runner, cli, ["pack", "--compress=6"]) == (True, 6)
    else:
        assert _invoke(runner, cli, ["pack", "--compression-level=6"]) == (False, 6)
        result = runner.invoke(cli, ["pack", "--compress=6"], standalone_mode=False)
        assert isinstance(result.exception, click.NoSuchOption)
        assert result.exception.option_name == "--compress"


@pytest.mark.parametrize("token", ["--CACHE_P", "--CACHE_P=MiXeD=a=b"])
def test_r2_normalizes_name_but_not_value(runner, token):
    """That part is first normalized with `Context.token_normalize_func`, if one is set, as it already is today."""
    @click.command(
        context_settings={
            **_ENABLED,
            "token_normalize_func": lambda name: name.lower().replace("_", "-"),
        }
    )
    @click.option("--cache-policy")
    def cli(cache_policy):
        return cache_policy

    args = [token] if "=" in token else [token, "MiXeD=a=b"]
    assert _invoke(runner, cli, args) == "MiXeD=a=b"


@pytest.mark.parametrize("args", [["--LAYOUT", "wide"], ["--LAYOUT=wide"]])
def test_r2_normalized_exact_match_wins(runner, args):
    """An exact match always wins over prefix matches."""
    @click.command(context_settings={**_ENABLED, "token_normalize_func": str.lower})
    @click.option("--layout-mode")
    @click.option("--layout")
    def cli(layout, layout_mode):
        return layout, layout_mode

    assert _invoke(runner, cli, args + ["--layout-m=narrow"]) == ("wide", "narrow")


def test_r2_end_of_options_marker(runner):
    """The bare `--` end-of-options marker is unchanged."""
    @click.command(context_settings=_ENABLED)
    @click.option("--dry-run", is_flag=True)
    @click.option("--destination")
    @click.argument("words", nargs=-1)
    def cli(dry_run, destination, words):
        return dry_run, destination, words

    assert _invoke(runner, cli, ["--dr", "--", "--dest=x", "--dr"]) == (
        True,
        None,
        ("--dest=x", "--dr"),
    )


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["--reg", "north"], "north"),
        (["--reg=north=west"], "north=west"),
        (["--reg="], ""),
        (["--replica-r", "south"], "south"),
        (["--loca=east"], "east"),
    ],
)
def test_r3_resolves_each_long_alias(runner, args, expected):
    """This includes secondary boolean-flag names such as `--no-color`, every alias of an option, and the automatic help option's names."""
    @click.command(context_settings=_ENABLED)
    @click.option("--region", "--replica-region", "--locality")
    def cli(region):
        return region

    assert _invoke(runner, cli, args) == expected


@pytest.mark.parametrize(
    ("token", "expected"), [("--fol", True), ("--skip-l", False)]
)
def test_r3_secondary_boolean_name(runner, token, expected):
    """This includes secondary boolean-flag names such as `--no-color`, every alias of an option, and the automatic help option's names."""
    @click.command(context_settings=_ENABLED)
    @click.option("--follow-links/--skip-links", default=not expected)
    def cli(follow_links):
        return follow_links

    assert _invoke(runner, cli, [token]) is expected


@pytest.mark.parametrize(
    ("full", "prefix", "settings"),
    [
        ("--help", "--he", {}),
        ("--instructions", "--ins", {"help_option_names": ["--instructions", "--guide"]}),
        ("--guide", "--gui", {"help_option_names": ["--instructions", "--guide"]}),
    ],
)
def test_r3_automatic_help_names(runner, full, prefix, settings):
    """This includes secondary boolean-flag names such as `--no-color`, every alias of an option, and the automatic help option's names."""
    @click.command(context_settings=settings)
    def cli():
        pytest.fail("The help option should exit before calling the command")

    exact = runner.invoke(cli, [full])
    abbreviated = runner.invoke(cli, [prefix], **_ENABLED)
    assert exact.exit_code == 0, exact.exception
    assert abbreviated.exit_code == 0, abbreviated.exception
    assert abbreviated.output == exact.output


@pytest.mark.parametrize("args", [["--coor", "12", "9"], ["--coor=12", "9"]])
def test_r3_multi_value_option(runner, args):
    """Taking a following value, `nargs`, flag constants, `count`, `multiple` and error messages all behave as for the full name."""
    @click.command(context_settings=_ENABLED)
    @click.option("--coordinates", nargs=2, type=int)
    def cli(coordinates):
        return coordinates

    assert _invoke(runner, cli, args) == (12, 9)


def test_r3_flag_constant(runner):
    """Taking a following value, `nargs`, flag constants, `count`, `multiple` and error messages all behave as for the full name."""
    @click.command(context_settings=_ENABLED)
    @click.option("--turbo-mode", flag_value="turbo")
    def cli(turbo_mode):
        return turbo_mode

    assert _invoke(runner, cli, ["--t"]) == "turbo"


def test_r3_count_and_multiple(runner):
    """Taking a following value, `nargs`, flag constants, `count`, `multiple` and error messages all behave as for the full name."""
    @click.command(context_settings=_ENABLED)
    @click.option("--retry", count=True)
    @click.option("--include-pattern", multiple=True)
    def cli(retry, include_pattern):
        return retry, include_pattern

    args = ["--retr", "--inc=*.py", "--retry", "--incl", "*.txt", "--re"]
    assert _invoke(runner, cli, args) == (3, ("*.py", "*.txt"))


@pytest.mark.parametrize(
    ("args", "full_args", "error_type"),
    [
        (["--po"], ["--port-number"], click.BadOptionUsage),
        (["--po=bad"], ["--port-number=bad"], click.BadParameter),
        (["--bo", "1"], ["--bounds", "1"], click.BadOptionUsage),
        (["--si=1"], ["--silent=1"], click.BadOptionUsage),
    ],
)
def test_r3_errors_match_full_option_name(runner, args, full_args, error_type):
    """Taking a following value, `nargs`, flag constants, `count`, `multiple` and error messages all behave as for the full name."""
    @click.command()
    @click.option("--port-number", type=int)
    @click.option("--bounds", nargs=2)
    @click.option("--silent", is_flag=True)
    def cli(port_number, bounds, silent):
        pass

    exact = _error(runner, cli, full_args, error_type)
    abbreviated = _error(runner, cli, args, error_type, **_ENABLED)
    assert abbreviated.format_message() == exact.format_message()
    if error_type is click.BadOptionUsage:
        assert abbreviated.option_name == exact.option_name


def test_r3_flag_with_attached_value_uses_full_name(runner):
    """An abbreviated flag given `=value` fails with `Option '--verbose' does not take a value.`"""
    @click.command(context_settings=_ENABLED)
    @click.option("--verbose", is_flag=True)
    def cli(verbose):
        pass

    exc = _error(runner, cli, ["--verb=1"], click.UsageError)
    assert exc.format_message() == "Option '--verbose' does not take a value."


@pytest.mark.parametrize("ignore_unknown", [False, True])
def test_r4_ambiguous_normalized_name_with_attached_value(runner, ignore_unknown):
    """The exception's `option_name` is the normalized option-name part of the token."""
    @click.command(
        context_settings={
            **_ENABLED,
            "token_normalize_func": lambda name: name.lower().replace("_", "-"),
            "ignore_unknown_options": ignore_unknown,
            "allow_extra_args": True,
        }
    )
    @click.option("--session-timeout")
    @click.option("--session-title")
    @click.option("--session-target")
    def cli(session_timeout, session_title, session_target):
        pass

    exc = _error(runner, cli, ["--SESSION_T=Case=Sensitive"], click.BadOptionUsage)
    assert exc.option_name == "--session-t"
    assert exc.message == (
        "Option '--session-t' is ambiguous (possible options: "
        "--session-target, --session-timeout, --session-title)."
    )


def test_r4_distinct_aliases_of_same_option_are_ambiguous(runner):
    """This happens even when the names belong to the same option, such as aliases `--color` and `--colour`."""
    @click.command(context_settings=_ENABLED)
    @click.option("--synchronize", "--sync-all", is_flag=True)
    def cli(synchronize):
        pass

    exc = _error(runner, cli, ["--syn"], click.BadOptionUsage)
    assert exc.option_name == "--syn"
    assert exc.message == (
        "Option '--syn' is ambiguous (possible options: --sync-all, --synchronize)."
    )


@pytest.mark.filterwarnings("ignore:The parameter .* is used more than once")
def test_r4_duplicate_candidate_names_are_listed_once(runner):
    """`<candidates>` lists the matching full names, de-duplicated, sorted alphabetically and joined by `, `."""
    @click.command(context_settings=_ENABLED)
    @click.option("--snapshot-remote", "--snapshot-remote", is_flag=True)
    @click.option("--snapshot-local", is_flag=True)
    def cli(snapshot_remote, snapshot_local):
        pass

    exc = _error(runner, cli, ["--snapshot"], click.BadOptionUsage)
    assert exc.message == (
        "Option '--snapshot' is ambiguous (possible options: "
        "--snapshot-local, --snapshot-remote)."
    )


def test_r4_help_and_secondary_flag_are_ambiguity_candidates(runner):
    """If two or more registered long option names start with the prefix, parsing fails with a `click.BadOptionUsage`."""
    @click.command(context_settings={**_ENABLED, "help_option_names": ["--no-manual"]})
    @click.option("--monitor/--no-monitor")
    def cli(monitor):
        pass

    exc = _error(runner, cli, ["--no-m"], click.BadOptionUsage)
    assert exc.message == (
        "Option '--no-m' is ambiguous (possible options: --no-manual, --no-monitor)."
    )


def test_r4_ambiguity_as_standalone_usage_error(runner):
    """In standalone mode this is a usage error: exit code 2."""
    @click.command(context_settings=_ENABLED)
    @click.option("--version", is_flag=True)
    @click.option("--verbose", is_flag=True)
    def cli(version, verbose):
        pass

    result = runner.invoke(cli, ["--ver"])
    assert result.exit_code == 2, result.exception
    assert result.output.splitlines()[-1] == (
        "Error: Option '--ver' is ambiguous (possible options: --verbose, --version)."
    )


def test_r4_resilient_parsing_suppresses_ambiguity(runner):
    """Like other usage errors, it is suppressed during resilient parsing."""
    @click.command(context_settings=_ENABLED)
    @click.option("--verify", is_flag=True)
    @click.option("--render-json", is_flag=True)
    @click.option("--render-text", is_flag=True)
    def cli(verify, render_json, render_text):
        pass

    args = ["--verif", "--render"]
    _error(runner, cli, args, click.BadOptionUsage)
    result = runner.invoke(cli, args, resilient_parsing=True, standalone_mode=False)
    assert result.exit_code == 0, result.exception


@pytest.mark.parametrize("unknown", ["--profiel", "--file", "--zzz"])
def test_r5_no_match_preserves_unknown_option_error(runner, unknown):
    """This means `NoSuchOption` with its current message and suggestions."""
    @click.command()
    @click.option("--profile", is_flag=True)
    @click.option("--quiet-mode", is_flag=True)
    def cli(profile, quiet_mode):
        pass

    original = _error(runner, cli, ["--quiet-mode", unknown], click.NoSuchOption)
    enabled = _error(runner, cli, ["--quiet-m", unknown], click.NoSuchOption, **_ENABLED)
    assert enabled.option_name == original.option_name == unknown
    assert enabled.possibilities == original.possibilities
    assert enabled.format_message() == original.format_message()


def test_r5_ignored_unknown_tokens_are_left_intact(runner):
    """With `ignore_unknown_options` enabled, the token is kept in the leftover args as today."""
    @click.command(
        context_settings={
            **_ENABLED,
            "ignore_unknown_options": True,
            "allow_extra_args": True,
            "token_normalize_func": str.lower,
        }
    )
    @click.option("--destination")
    @click.pass_context
    def cli(ctx, destination):
        return destination, ctx.args

    assert _invoke(runner, cli, ["--ZZZ=X=y", "--DEST=out", "--OTHER"]) == (
        "out",
        ["--ZZZ=X=y", "--OTHER"],
    )


@pytest.mark.parametrize("token", ["-c", "-word", "+w", "/diag", "++fea"])
def test_r6_does_not_abbreviate_other_prefixes(runner, token):
    """Tokens that do not start with `--` (e.g. single-dash words like `-verb`, or custom prefixes like `+w`, `/debug`, `++foo`) are never prefix-matched."""
    @click.command()
    @click.option("-word-limit", is_flag=True)
    @click.option("+write", is_flag=True)
    @click.option("/diagnostics", is_flag=True)
    @click.option("++feature", is_flag=True)
    @click.option("--confirm", is_flag=True)
    def cli(word_limit, write, diagnostics, feature, confirm):
        pass

    exact = _error(runner, cli, ["--confirm", token], click.NoSuchOption)
    enabled = _error(runner, cli, ["--conf", token], click.NoSuchOption, **_ENABLED)
    assert enabled.option_name == exact.option_name
    assert enabled.format_message() == exact.format_message()


def test_r6_short_options_keep_cluster_and_attached_value_semantics(runner):
    """Short options (e.g. `-v`, `-vx`, `-ofile`) are never prefix-matched."""
    @click.command(context_settings=_ENABLED)
    @click.option("-q", is_flag=True)
    @click.option("-z", is_flag=True)
    @click.option("-qzip", is_flag=True)
    @click.option("-d")
    @click.option("-doutput", is_flag=True)
    @click.option("--manifest")
    def cli(q, z, qzip, d, doutput, manifest):
        return q, z, qzip, d, doutput, manifest

    assert _invoke(runner, cli, ["-qz", "-dout", "--mani=index"]) == (
        True,
        True,
        False,
        "out",
        False,
        "index",
    )


def test_r6_only_double_dash_declarations_are_candidates(runner):
    """Registered option names that do not start with `--` are never offered as candidates."""
    @click.command(context_settings=_ENABLED)
    @click.option("--storage-drive")
    @click.option("-storage-limit")
    @click.option("/storage-mode")
    @click.option("++storage-policy")
    def cli(storage_drive, storage_limit, storage_mode, storage_policy):
        return storage_drive, storage_limit, storage_mode, storage_policy

    assert _invoke(runner, cli, ["--storage=local"]) == ("local", None, None, None)


def test_r6_parent_and_child_use_separate_candidate_sets(runner):
    """Options of a parent group are not candidates for a subcommand's tokens."""
    @click.group(context_settings=_ENABLED)
    @click.option("--target-platform")
    @click.pass_context
    def cli(ctx, target_platform):
        ctx.obj = target_platform

    @cli.command()
    @click.option("--target-directory")
    @click.pass_obj
    def publish(platform, target_directory):
        return platform, target_directory

    assert _invoke(runner, cli, ["--target=linux", "publish", "--target=dist"]) == (
        "linux",
        "dist",
    )
    result = runner.invoke(
        cli, ["--target=linux", "publish", "--target-p=windows"], standalone_mode=False
    )
    assert isinstance(result.exception, click.NoSuchOption)
    assert result.exception.option_name == "--target-p"


def test_r6_subcommand_names_are_not_abbreviated(runner):
    """Subcommand name resolution is unaffected."""
    @click.group()
    @click.option("--configuration")
    def cli(configuration):
        pass

    @cli.command()
    def transform():
        pytest.fail("An abbreviated command name must not run the subcommand")

    original = runner.invoke(cli, ["--configuration=dev", "transf"])
    cli.context_settings.update(_ENABLED)
    enabled = runner.invoke(cli, ["--config=dev", "transf"])
    assert original.exit_code == 2, original.exception
    assert enabled.exit_code == 2, enabled.exception
    assert original.output == enabled.output
