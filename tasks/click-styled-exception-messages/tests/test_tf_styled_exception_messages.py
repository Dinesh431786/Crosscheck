from gettext import gettext
from io import StringIO
from types import MappingProxyType

import pytest

import click
from click.testing import CliRunner


def error_line(exc):
    return gettext("Error: {message}").format(message=exc.format_message())


def with_styled_error_line(plain_output, line, style):
    suffix = line + "\n"
    assert plain_output.endswith(suffix)
    return plain_output.removesuffix(suffix) + click.style(line, **style) + "\n"


def test_r1_class_default_is_inherited():
    """It is inherited by every subclass."""
    for exception_type in (
        click.ClickException,
        click.UsageError,
        click.BadParameter,
        click.MissingParameter,
        click.NoSuchOption,
        click.NoSuchCommand,
        click.BadArgumentUsage,
        click.BadOptionUsage,
        click.FileError,
    ):
        assert exception_type.error_style is None


@pytest.mark.parametrize(
    "make_error",
    [click.ClickException, click.UsageError, click.BadParameter, click.FileError],
)
def test_r1_none_and_empty_mapping_preserve_output(make_error):
    """When error_style is None or an empty mapping, show() output is byte-for-byte identical to the current behaviour for ClickException, UsageError and all other subclasses."""
    style = {"fg": "red"}

    class StyledError(make_error):
        error_style = style

    @click.command()
    def cli():
        raise exc

    runner = CliRunner()
    exc = make_error("bad")
    baseline = runner.invoke(cli, color=True).stderr_bytes
    for disabled_style in (None, {}, MappingProxyType({})):
        exc = StyledError("bad")
        exc.error_style = disabled_style
        assert runner.invoke(cli, color=True).stderr_bytes == baseline

    exc = StyledError("bad")
    expected = with_styled_error_line(baseline.decode("utf-8"), error_line(exc), style)
    assert runner.invoke(cli, color=True).stderr == expected


@pytest.mark.parametrize("make_error", [click.ClickException, click.UsageError])
def test_r1_instance_style_does_not_change_class_style(make_error):
    """It can be overridden on a subclass, or on a single exception instance by plain attribute assignment."""
    class StyledError(make_error):
        error_style = {"fg": "red"}

    @click.command()
    def cli():
        raise exc

    runner = CliRunner()
    exc = StyledError("bad")
    exc.error_style = {"fg": "yellow"}
    plain = runner.invoke(cli, color=False).stderr
    assert runner.invoke(cli, color=True).stderr == with_styled_error_line(
        plain, error_line(exc), {"fg": "yellow"}
    )
    exc = StyledError("bad")
    assert runner.invoke(cli, color=True).stderr == with_styled_error_line(
        plain, error_line(exc), {"fg": "red"}
    )


@pytest.mark.parametrize(
    "make_error",
    [
        lambda: click.ClickException("bad"),
        lambda: click.UsageError("bad"),
        lambda: click.FileError("data.txt", "bad"),
        lambda: click.BadParameter("bad", param_hint="--count"),
        lambda: click.MissingParameter(param_type="option", param_hint="--count"),
    ],
    ids=["click", "usage", "file", "bad-parameter", "missing-parameter"],
)
def test_r2_styles_the_full_formatted_error_line(make_error):
    """The line is written exactly as click.style(line, **error_style) would produce it, followed by the usual newline."""
    style = MappingProxyType(
        {"fg": "yellow", "bg": "blue", "bold": True, "underline": True, "reset": False}
    )

    @click.command()
    def cli():
        exc = make_error()
        exc.error_style = style
        raise exc

    runner = CliRunner()
    plain = runner.invoke(cli, color=False).stderr
    expected = with_styled_error_line(plain, error_line(make_error()), style)
    assert runner.invoke(cli, color=True).stderr == expected


def test_r3_usage_header_and_hint_are_not_styled(monkeypatch):
    """The usage line, the `Try '<command path> <help option>' for help.` hint, and the blank line that follows remain unstyled."""
    @click.command()
    def cli():
        pass

    runner = CliRunner()
    monkeypatch.setattr(click.UsageError, "error_style", {"fg": "red"}, raising=False)
    header = "Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n\n"
    line = "Error: No such option '--x'."
    assert runner.invoke(cli, ["--x"], color=True).stderr == (
        header + click.style(line, fg="red") + "\n"
    )
    assert runner.invoke(cli, ["--x"], color=False).stderr == header + line + "\n"


@pytest.mark.parametrize("make_error", [click.ClickException, click.UsageError])
def test_r4_runner_color_can_be_enabled_or_disabled(make_error):
    """When stripped, the visible text equals the unstyled output."""
    style = {"fg": "red"}

    @click.command()
    @click.option("--styled", is_flag=True)
    def cli(styled):
        exc = make_error("bad")
        if styled:
            exc.error_style = style
        raise exc

    runner = CliRunner()
    plain = runner.invoke(cli, color=True).stderr
    assert runner.invoke(cli, ["--styled"], color=False).stderr == plain
    assert runner.invoke(cli, ["--styled"]).stderr == plain
    styled = runner.invoke(cli, ["--styled"], color=True).stderr
    assert styled == with_styled_error_line(plain, error_line(make_error("bad")), style)


@pytest.mark.parametrize("make_error", [click.ClickException, click.UsageError])
def test_r4_context_color_overrides_runner_color(make_error):
    """ANSI codes therefore appear only when color output is enabled."""
    @click.command()
    @click.pass_context
    def cli(ctx):
        if make_error is click.UsageError:
            exc = make_error("bad", ctx=ctx)
        else:
            exc = make_error("bad")
        exc.error_style = {"fg": "red"}
        raise exc

    runner = CliRunner()
    line = error_line(make_error("bad"))
    cli.context_settings["color"] = False
    disabled = runner.invoke(cli, color=True).stderr
    assert disabled.endswith(line + "\n")
    cli.context_settings["color"] = True
    enabled = runner.invoke(cli, color=False).stderr
    assert enabled == disabled.removesuffix(line + "\n") + (
        click.style(line, fg="red") + "\n"
    )


class TtyBuffer(StringIO):
    def isatty(self):
        return True


@pytest.mark.parametrize("make_error", [click.ClickException, click.UsageError])
def test_r4_auto_color_depends_on_output_stream(make_error):
    """ANSI codes therefore appear only when color output is enabled."""
    exc = make_error("bad")
    exc.error_style = {"fg": "red"}
    line = error_line(exc)

    non_tty = StringIO()
    exc.show(file=non_tty)
    assert non_tty.getvalue() == line + "\n"

    tty = TtyBuffer()
    exc.show(file=tty)
    assert tty.getvalue() == click.style(line, fg="red") + "\n"


def test_r4_click_exception_uses_stored_color_when_shown_later():
    """ClickException.show passes its stored show_color to click.echo."""
    command = click.Command("cli")
    style = {"fg": "red"}
    for color, stream in ((False, TtyBuffer()), (True, StringIO())):
        with click.Context(command, color=color):
            exc = click.ClickException("bad")
        exc.error_style = style
        with click.Context(command, color=not color):
            exc.show(file=stream)
        line = error_line(exc)
        expected = click.style(line, **style) if color else line
        assert stream.getvalue() == expected + "\n"


def test_r4_usage_error_uses_its_supplied_context_color():
    """UsageError.show uses the context's color when it has a context."""
    command = click.Command("cli")
    style = {"fg": "red"}
    for color, stream in ((False, TtyBuffer()), (True, StringIO())):
        ctx = click.Context(command, info_name="cli", color=color)
        with click.Context(command, info_name="cli", color=not color):
            exc = click.UsageError("bad", ctx=ctx)
        baseline = StringIO()
        exc.show(file=baseline)
        exc.error_style = style
        exc.show(file=stream)
        plain = baseline.getvalue()
        expected = (
            with_styled_error_line(plain, error_line(exc), style) if color else plain
        )
        assert stream.getvalue() == expected


@pytest.mark.parametrize(
    ("make_error", "exit_code"), [(click.ClickException, 1), (click.UsageError, 2)]
)
def test_r5_styled_cli_keeps_exit_codes(make_error, exit_code):
    """The exit code is 1 for ClickException and 2 for UsageError."""
    @click.command()
    def cli():
        exc = make_error("bad")
        exc.error_style = {"fg": "red"}
        raise exc

    runner = CliRunner()
    result = runner.invoke(cli, color=True)
    assert result.exit_code == exit_code
    assert result.stderr == with_styled_error_line(
        runner.invoke(cli, color=False).stderr,
        error_line(make_error("bad")),
        {"fg": "red"},
    )


@pytest.mark.parametrize(
    "make_error",
    [lambda: click.FileError("data.txt", "bad"), lambda: click.BadParameter("bad")],
    ids=["file", "bad-parameter"],
)
def test_r5_only_rendering_changes_and_show_honors_file(make_error):
    """format_message(), message and str(exc) are unchanged and never contain ANSI codes."""
    exc = make_error()
    original = exc.format_message(), exc.message, str(exc)
    expected = click.style(error_line(exc), fg="red") + "\n"
    exc.error_style = {"fg": "red"}
    assert (exc.format_message(), exc.message, str(exc)) == original

    stream = TtyBuffer()
    exc.show(file=stream)
    assert (exc.format_message(), exc.message, str(exc)) == original
    assert all("\x1b" not in text for text in original)
    assert stream.getvalue() == expected


@pytest.mark.parametrize("make_error", [click.ClickException, click.UsageError])
@pytest.mark.parametrize(
    ("style", "error_type"),
    [({"not_a_style_keyword": True}, TypeError), ({"fg": "notacolor"}, ValueError)],
    ids=["unknown-key", "unknown-color"],
)
def test_r6_invalid_styles_raise_only_from_show(make_error, style, error_type):
    """Invalid style values fail like click.style does, and only when show() is called, not when the attribute is set."""
    exc = make_error("bad")
    exc.error_style = style
    exc.format_message()
    str(exc)
    with pytest.raises(error_type):
        exc.show(file=StringIO())
