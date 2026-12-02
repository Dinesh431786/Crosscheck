# Configurable styling for Click exception error messages

## Context

Click only offers colors through `click.echo`/`click.secho`. Errors shown by `ClickException` and its subclasses (`UsageError`, `BadParameter`, `MissingParameter`, `NoSuchOption`, …) are always plain text, so CLI authors cannot make them stand out, for example in red. This feature adds an opt-in style for the `Error: ...` line. It reuses Click's existing color resolution, so ANSI codes are removed whenever color output is disabled or unsupported.

## Requirements

R1. `ClickException` gains an attribute `error_style`, defaulting to `None` on the class.
- It is inherited by every subclass.
- It can be overridden on a subclass, or on a single exception instance by plain attribute assignment.
- When `error_style` is `None` or an empty mapping, `show()` output is byte-for-byte identical to the current behaviour for `ClickException`, `UsageError` and all other subclasses. This holds even when color is enabled.
R2. When `error_style` is a non-empty mapping, `show()` styles the error line.
- The styled text is the full error line, i.e. the translated `Error: {message}` text where `{message}` is `self.format_message()`.
- The line is written exactly as `click.style(line, **error_style)` would produce it, followed by the usual newline.
- The mapping's keys and values are the keyword arguments of `click.style` (e.g. `fg`, `bg`, `bold`, `underline`).
- This applies to `ClickException.show` and to `UsageError.show`, and therefore to all their subclasses.
R3. In `UsageError.show` (and subclasses), only the final `Error: ...` line is styled.
- The usage line, the `Try '<command path> <help option>' for help.` hint, and the blank line that follows remain unstyled.
- Their content is unchanged.
R4. Styling respects Click's existing color resolution.
- `ClickException.show` passes its stored `show_color` to `click.echo`.
- `UsageError.show` uses the context's `color` when it has a context.
- ANSI codes therefore appear only when color output is enabled. Examples: `CliRunner.invoke(..., color=True)`, `Context.color=True`, or a TTY.
- ANSI codes are stripped otherwise. Examples: `CliRunner.invoke(..., color=False)` (the default), a context created with `color=False`, or a non-TTY file such as `io.StringIO` when color is not forced.
- When stripped, the visible text equals the unstyled output.
R5. Exit codes and other behaviour are unchanged.
- The exit code is 1 for `ClickException` and 2 for `UsageError`.
- `format_message()`, `message` and `str(exc)` are unchanged and never contain ANSI codes.
- The `file` argument of `show()` is honoured as before.
R6. Invalid style values fail like `click.style` does, and only when `show()` is called, not when the attribute is set.
- An unknown key raises `TypeError`.
- An unknown color raises `ValueError`.

## Interface

```
New attribute on `click.ClickException` (from `click.exceptions`): `error_style: collections.abc.Mapping[str, typing.Any] | None = None`.
- It is a class-level default that subclasses inherit, e.g. `click.UsageError.error_style`, `click.BadParameter.error_style`.
- It may be assigned on a subclass or on an individual exception instance.
- Its items are forwarded as keyword arguments to `click.style` when rendering the `Error: ...` line in `ClickException.show()` and `UsageError.show()`.
- No signature of any existing constructor or method changes.
```

## Examples (normative)

Plain ClickException with color forced:
```python
class RedError(click.ClickException):
    error_style = {"fg": "red", "bold": True}

@click.command()
def cli():
    raise RedError("bad")

r = CliRunner().invoke(cli, color=True)
r.exit_code == 1
r.stderr == "\x1b[31m\x1b[1mError: bad\x1b[0m\n"
# == click.style("Error: bad", fg="red", bold=True) + "\n"

CliRunner().invoke(cli).stderr == "Error: bad\n"   # color=False: stripped
```

Per-instance style:
```python
e = click.ClickException("oops")
e.error_style = {"fg": "yellow"}
# raised from a command and invoked with color=True ->
# stderr == "\x1b[33mError: oops\x1b[0m\n"
```

UsageError subclass, given `click.UsageError.error_style = {"fg": "red"}` and a command `cli` with no options, invoked as `invoke(cli, ["--x"], color=True)`:
```
stderr == "Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n\n\x1b[31mError: No such option '--x'.\x1b[0m\n"
exit_code == 2
```
The same invocation with `context_settings={"color": False}` yields `"Usage: cli [OPTIONS]\nTry 'cli --help' for help.\n\nError: No such option '--x'.\n"`.

Default (no style), color=True: output identical to Click 8.5.1, with no ANSI codes added.

Invalid style: `error_style = {"fg": "notacolor"}` makes `show()` raise `ValueError`.

## Out of scope

- Styling of the usage line, the help hint, the help page shown by `no_args_is_help` (`NoArgsIsHelpError`), the `Aborted!` message, deprecation warnings, and prompt validation errors printed by `click.prompt`.
- A Context-level or global setting for error styles.
- Changes to `format_message()`, `str()`, exception constructors, exit codes, or color auto-detection logic.
- Any default coloring: errors stay unstyled unless `error_style` is set.
