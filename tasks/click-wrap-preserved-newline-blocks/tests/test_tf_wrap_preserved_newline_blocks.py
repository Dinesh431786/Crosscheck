import os
import shutil

import pytest

import click
from click.testing import CliRunner


def test_r1_preserves_source_line_boundaries():
    """Check that each source line of the block starts a new output row."""
    text = "\b\nfoo bar baz qux\n x  \ny\nz "
    assert click.wrap_text(text, width=10, preserve_paragraphs=True) == (
        "foo bar\nbaz qux\n x  \ny\nz "
    )


@pytest.mark.parametrize(
    ("source", "width", "indent", "expected"),
    [
        ("one  two   three", 10, "", "one  two\nthree"),
        ("abc-def ghi", 5, "", "abc-\ndef\nghi"),
        ("abcdefghij", 4, "", "abcd\nefgh\nij"),
        ("abc", 3, "  ", "  a\n  b\n  c"),
    ],
    ids=["whitespace", "hyphen", "long-word", "one-column"],
)
def test_r2_uses_regular_word_splitting(source, width, indent, expected):
    """Wrapping uses the same word-splitting rules as regular (rewrapped) paragraphs."""
    assert click.wrap_text(
        f"\b\n{source}",
        width=width,
        initial_indent=indent,
        subsequent_indent=indent,
        preserve_paragraphs=True,
    ) == expected


def test_r3_combines_block_and_source_line_indents():
    """Every other row of the block [...] uses `subsequent_indent`."""
    text = "  \b\n  red green blue gold\n  aa bbbb\nend"
    result = click.wrap_text(
        text,
        width=15,
        initial_indent="> ",
        subsequent_indent=".... ",
        preserve_paragraphs=True,
    )
    initial = "> " + "  "
    subsequent = ".... " + "  "
    assert result.split("\n") == [
        initial + "  red green",
        subsequent + "  blue",
        subsequent + "  gold",
        subsequent + "  aa",
        subsequent + "  bbbb",
        subsequent + "end",
    ]


def test_r4_wraps_to_visible_width():
    r"""ANSI escape sequences in a `\b` block do not count toward the width budget."""
    red = click.style("aaaa", fg="red")
    assert click.wrap_text(
        f"\b\n{red} bbbb cccc", width=9, preserve_paragraphs=True
    ) == f"{red} bbbb\ncccc"


def test_r4_does_not_split_escape_sequences_in_a_long_word():
    """ANSI escape sequences [...] are never split."""
    word = "abcdefghij"
    styled = click.style(word, fg="red", bold=True)
    opening, reset = styled.split(word)
    rows = click.wrap_text(
        f"\b\n{styled}", width=4, preserve_paragraphs=True
    ).split("\n")
    assert [click.unstyle(row) for row in rows] == ["abcd", "efgh", "ij"]
    assert any(opening in row for row in rows)
    assert any(reset in row for row in rows)


def test_r4_r6_preserves_trailing_spaces_on_visually_fitting_styled_line():
    """A source line that fits [...] is emitted [...] unchanged."""
    # With the indent and trailing spaces this row is exactly nine columns,
    # but the escape sequences make its raw length longer than nine.
    fitting = click.style("abcde", fg="red") + "  "
    assert click.wrap_text(
        f"\b\n{fitting}\nalpha beta",
        width=9,
        initial_indent="> ",
        subsequent_indent="  ",
        preserve_paragraphs=True,
    ) == f"> {fitting}\n  alpha\n  beta"


@pytest.mark.parametrize("label", ["--mode TEXT", "ITEM"], ids=["option", "argument"])
def test_r5_wraps_and_aligns_definition_list_help(label):
    """Wrapped to the second-column width and aligned under the help column."""
    first = "alpha bravo charlie delta echo"
    continuation = "abcdefghijklmnopq"
    help_text = f"\b\n{first} {continuation}\nA separate item."

    @click.command(context_settings={"terminal_width": 52})
    @click.option("--mode", help=help_text)
    @click.argument("item", metavar="ITEM", help=help_text)
    def cli(mode, item):
        pass

    result = CliRunner().invoke(cli, ["--help"])
    assert result.exit_code == 0, result.output
    rows = result.output.splitlines()
    index = next(i for i, row in enumerate(rows) if row.lstrip().startswith(label + " "))
    column = rows[index].index(first)
    assert rows[index][column:] == first
    assert rows[index + 1 : index + 3] == [
        " " * column + continuation,
        " " * column + "A separate item.",
    ]
    assert all(len(row) <= 52 for row in rows[index : index + 3])


@pytest.mark.parametrize("field", ["help", "epilog"])
def test_r5_wraps_command_text_at_context_max_content_width(monkeypatch, field):
    """All bounded by the formatter width resolved from `Context.terminal_width` / `Context.max_content_width`."""
    monkeypatch.setattr(shutil, "get_terminal_size", lambda: os.terminal_size((120, 24)))
    first = "alpha bravo charlie delta echo foxtrot golf"
    continuation = "abcdefghijklmnopq"
    text = f"\b\n{first} {continuation}\nAnother item."
    cli = click.Command("cli", **{field: text})

    with click.Context(cli, info_name="cli", max_content_width=56) as ctx:
        rows = ctx.get_help().splitlines()

    index = next(i for i, row in enumerate(rows) if row.lstrip().startswith(first))
    indent = rows[index][: rows[index].index(first)]
    assert rows[index : index + 3] == [
        indent + first,
        indent + continuation,
        indent + "Another item.",
    ]
    assert all(len(row) <= 56 for row in rows[index : index + 3])


def test_r6_keeps_regular_paragraphs_blank_lines_and_fitting_blocks():
    r"""Regular (non-`\b`) paragraphs are wrapped exactly as before."""
    fitting = "\b\nfoo  \n bar "
    assert click.wrap_text(fitting, width=12, preserve_paragraphs=True) == "foo  \n bar "
    text = f"normal\nwords here\n\n{fitting}\n\n\b\nfoo bar baz qux\n\nlast line"
    assert click.wrap_text(text, width=12, preserve_paragraphs=True) == (
        "normal words\nhere\n\nfoo  \n bar \n\nfoo bar baz\nqux\n\nlast line"
    )


def test_r6_marker_is_ordinary_when_paragraphs_are_not_preserved():
    r"""With `preserve_paragraphs=False` the `\b` marker has no special meaning."""
    text = "\b\nfoo bar baz qux"
    assert click.wrap_text(text, width=10, preserve_paragraphs=False) == (
        "\b\nfoo bar\nbaz qux"
    )
    assert click.wrap_text(text, width=10, preserve_paragraphs=True) == (
        "foo bar\nbaz qux"
    )
