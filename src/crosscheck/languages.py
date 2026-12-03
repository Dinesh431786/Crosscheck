"""Per-language helpers for the stages that read source code. Python keeps its AST-based paths; JavaScript and
TypeScript use a small lexer that tells code apart from strings, template literals, regex literals and
comments, which is all the factory needs (mutating operators, stripping literals, scanning exports)."""

from __future__ import annotations

import re
from fnmatch import fnmatch
from pathlib import Path

PY_SUFFIXES = (".py",)
JS_SUFFIXES = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")
CODE_SUFFIXES = PY_SUFFIXES + JS_SUFFIXES

_TEST_NAME = re.compile(r"\.(test|spec|test-d)\.[cm]?[jt]sx?$")
# after these characters (or keywords) a "/" starts a regex literal, otherwise it is a division
_REGEX_AFTER = set("(,=:[!&|?{};+-*%<>~^")
_REGEX_KEYWORDS = {"return", "typeof", "case", "in", "of", "delete", "void", "throw", "new", "instanceof", "yield",
                   "await", "else", "do"}


def is_js(path: str) -> bool:
    return path.endswith(JS_SUFFIXES)


def is_test_path(path: str) -> bool:
    """A test file of either language (a repository test or a hidden feature test)."""
    return "/tests/" in f"/{path}" or bool(_TEST_NAME.search(path))


def excluded(rel: str, patterns: list[str] | tuple[str, ...]) -> bool:
    """Repo-relative POSIX path matches any glob (fnmatch: `*` also crosses `/`)."""
    return any(fnmatch(rel, pattern) for pattern in patterns)


def source_paths(repo_dir: Path, root: str, suffixes: tuple[str, ...], exclude=()) -> list[Path]:
    """Files under `repo_dir/root` with one of `suffixes`, sorted, minus excluded repo-relative globs. With the
    Python default this is exactly `sorted(root.rglob("*.py"))`."""
    found = sorted({p for suffix in suffixes for p in (Path(repo_dir) / root).rglob(f"*{suffix}")})
    return [p for p in found if not excluded(p.relative_to(repo_dir).as_posix(), exclude)]


def js_code_mask(text: str) -> list[bool]:
    """mask[i] is True when text[i] is code: not inside a string, template literal (its `${...}` parts are
    code), regex literal or comment. Delimiters count as non-code."""
    n = len(text)
    mask = [True] * n
    stack: list[int] = []  # brace depth at each `${` we are inside, for returning to the template
    depth = 0
    i = 0
    last = ""  # last significant code token (char or word) before i, for the regex-or-division decision

    def blank(start: int, end: int) -> None:
        for k in range(start, min(end, n)):
            mask[k] = False

    def template_from(start: int) -> int:
        """Scan template text from `start` (just after "`" or a closing "}" of `${`); return the index after
        the closing backtick, or the index just after `${` (pushing the brace depth)."""
        nonlocal depth
        k = start
        while k < n:
            c = text[k]
            if c == "\\":
                k += 2
                continue
            if c == "`":
                blank(start, k + 1)
                return k + 1
            if c == "$" and k + 1 < n and text[k + 1] == "{":
                blank(start, k + 2)
                stack.append(depth)
                depth += 1
                return k + 2
            k += 1
        blank(start, n)
        return n

    while i < n:
        c = text[i]
        two = text[i:i + 2]
        if two == "//":
            end = text.find("\n", i)
            end = n if end == -1 else end
            blank(i, end)
            i = end
        elif two == "/*":
            end = text.find("*/", i + 2)
            end = n if end == -1 else end + 2
            blank(i, end)
            i = end
        elif c in "'\"":
            k = i + 1
            while k < n and text[k] != c and text[k] != "\n":
                k += 2 if text[k] == "\\" else 1
            blank(i, k + 1)
            i = k + 1
            last = "str"
        elif c == "`":
            mask[i] = False
            i = template_from(i + 1)
            last = "str"
        elif c == "/" and (last == "" or last in _REGEX_AFTER or last in _REGEX_KEYWORDS):
            k, in_class = i + 1, False
            while k < n and text[k] != "\n":
                ch = text[k]
                if ch == "\\":
                    k += 2
                    continue
                if ch == "[":
                    in_class = True
                elif ch == "]":
                    in_class = False
                elif ch == "/" and not in_class:
                    break
                k += 1
            k += 1
            while k < n and (text[k].isalpha()):
                k += 1
            blank(i, k)
            i = k
            last = "str"
        elif c == "{":
            depth += 1
            last = c
            i += 1
        elif c == "}":
            depth -= 1
            if stack and depth == stack[-1]:
                stack.pop()
                mask[i] = False
                i = template_from(i + 1)
                last = "str"
            else:
                last = c
                i += 1
        elif c.isalnum() or c in "_$":
            k = i
            while k < n and (text[k].isalnum() or text[k] in "_$"):
                k += 1
            last = text[i:k]
            i = k
        else:
            if not c.isspace():
                last = c
            i += 1
    return mask


def strip_js(text: str) -> str:
    """Code with every string, template text, regex literal and comment replaced by spaces (newlines kept)."""
    mask = js_code_mask(text)
    return "".join(ch if keep or ch == "\n" else " " for ch, keep in zip(text, mask))
