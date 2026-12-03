# Word-wrap \b (no-rewrap) help blocks to the available width while preserving their line breaks

## Context

Click currently offers two ways to render help text: normal paragraphs are fully rewrapped (newlines collapsed), while paragraphs introduced by a line containing only `\b` keep their line breaks but are emitted verbatim. On narrow consoles the verbatim lines overflow the terminal and get hard-wrapped by the terminal mid-word, breaking the help column layout. CLI authors want to keep explicit line breaks (lists, one item per line) but still have each long line word-wrapped to the console width with correct indentation (pallets/click#3016).

## Requirements

R1. In `click.wrap_text(..., preserve_paragraphs=True)`, a paragraph whose first line is the `\b` marker still preserves every explicit newline: each source line of the block starts a new output row, source lines are never joined together, and the `\b` marker line itself is not emitted. A source line that fits (visible length of its indentation plus the line is <= `width`) is emitted exactly as before this change: indentation followed by the line, unchanged.
R2. A source line inside a `\b` block that does not fit is word-wrapped onto additional rows instead of being emitted verbatim. Wrapping uses the same word-splitting rules as regular (rewrapped) paragraphs: breaks occur at whitespace (and hyphens), the whitespace at a break point is dropped, and a single word longer than the available width is split. No output row exceeds `width` visible characters (provided the indentation leaves at least one column). Internal whitespace of rows that are not broken is preserved.
R3. Indentation inside a `\b` block: the very first output row of the block uses `initial_indent`; every other row of the block — both rows for subsequent source lines and continuation rows produced by wrapping (including continuation rows of the first source line) — uses `subsequent_indent`. Any extra indentation the block already receives from the indentation of its `\b` marker line keeps applying as before. If a source line has its own leading whitespace, that whitespace is kept on its first row and is repeated at the start of each of its continuation rows (after the indent), and it counts toward the width.
R4. Widths are measured in visible characters: ANSI escape sequences in a `\b` block do not count toward the width budget and are never split, consistent with how regular paragraphs are wrapped.
R5. Help output uses this behaviour automatically wherever paragraphs are preserved: option/argument help in the definition list (`HelpFormatter.write_dl`, wrapped to the second-column width and aligned under the help column) and command help text / epilog (`HelpFormatter.write_text`), all bounded by the formatter width resolved from `Context.terminal_width` / `Context.max_content_width`.
R6. Unchanged behaviour: regular (non-`\b`) paragraphs are wrapped exactly as before; blank lines still separate paragraphs and are rendered as before; with `preserve_paragraphs=False` the `\b` marker has no special meaning and output is unchanged; `\b` blocks whose lines all fit produce byte-for-byte the same output as before.

## Interface

```
No new public API. This changes the behaviour of the existing `click.wrap_text(text, width=78, initial_indent="", subsequent_indent="", preserve_paragraphs=False)` (from `click` / `click.formatting`) when `preserve_paragraphs=True` and a paragraph begins with a `\b` line, and consequently the output of `click.HelpFormatter.write_text`, `click.HelpFormatter.write_dl`, and generated `--help` pages.
```

## Examples (normative)

```
Plain wrapping:
  click.wrap_text("\b\nfoo bar baz qux\nshort", width=10, preserve_paragraphs=True)
  -> "foo bar\nbaz qux\nshort"

Indents (continuation rows use subsequent_indent):
  click.wrap_text("\b\nfoo bar baz qux\nshort", width=12, initial_indent="> ", subsequent_indent="  ", preserve_paragraphs=True)
  -> "> foo bar\n  baz qux\n  short"

Line with its own leading whitespace:
  click.wrap_text("\b\nitems:\n  - alpha beta gamma delta", width=14, preserve_paragraphs=True)
  -> "items:\n  - alpha beta\n  gamma delta"

ANSI does not count toward width:
  click.wrap_text("\b\n" + click.style("aaaa", fg="red") + " bbbb cccc", width=9, preserve_paragraphs=True)
  -> "\x1b[31maaaa\x1b[0m bbbb\ncccc"

Fitting lines are unchanged:
  click.wrap_text("\b\nfoo\nbar", width=78, preserve_paragraphs=True) -> "foo\nbar"

Help page (CliRunner().invoke(cli, ["--help"])):
  @click.command(context_settings={"terminal_width": 60})
  @click.option("--test", type=click.Choice(["value1", "value2"]),
      help="\b\nExample text to show word wrapping.\n'Value1' - short comment.\n'Value2' - A longer comment that should wrap to the next line.")
  def cli(test): pass

  output:
Usage: cli [OPTIONS]

Options:
  --test [value1|value2]  Example text to show word
                          wrapping.
                          'Value1' - short comment.
                          'Value2' - A longer comment that
                          should wrap to the next line.
  --help                  Show this message and exit.
```

## Out of scope

No new parameters or opt-out switch. Regular paragraph wrapping, usage-line formatting, short-help generation for command listings, the `\f` help truncation, and help formatter width resolution are unchanged. No hanging-indent detection beyond repeating a line's own leading whitespace (e.g. no alignment under list bullets).
