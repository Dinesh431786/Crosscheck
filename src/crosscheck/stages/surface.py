"""Public API surface map: what exists, so specs are grounded and novelty can be checked. Python is read with
its AST; JavaScript/TypeScript with a scan of `export` declarations and class members (strings, template
literals, regex literals and comments are masked first, so braces inside them do not count)."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path

from crosscheck.languages import PY_SUFFIXES, is_js, source_paths, strip_js


@dataclass(frozen=True)
class SurfaceEntry:
    module: str
    qualname: str
    kind: str  # class | function | method | attribute
    params: tuple[str, ...] = ()
    bases: tuple[str, ...] = ()


def _base_name(expr: ast.expr) -> str:
    text = ast.unparse(expr)
    return re.sub(r"\[.*\]$", "", text).split(".")[-1]


def _params(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[str, ...]:
    args = fn.args
    names = [a.arg for a in (*args.posonlyargs, *args.args, *args.kwonlyargs)]
    return tuple(n for n in names if n not in {"self", "cls"})


@dataclass
class SurfaceMap:
    entries: list[SurfaceEntry] = field(default_factory=list)

    def _classes(self) -> dict[str, SurfaceEntry]:
        return {e.qualname: e for e in self.entries if e.kind in {"class", "interface"}}

    def _members(self, cls: str) -> set[str]:
        members: set[str] = set()
        for e in self.entries:
            if e.qualname.startswith(cls + "."):
                members.add(e.qualname.split(".", 1)[1])
                if e.qualname == f"{cls}.__init__":
                    members.update(e.params)
        return members

    def has_symbol(self, name: str) -> bool:
        """True if `name` (e.g. "IntRange.clamp" or "echo") already exists, following class bases."""
        if "." not in name:
            return any(e.qualname == name for e in self.entries)
        cls, attr = name.rsplit(".", 1)
        cls = cls.split(".")[-1]
        classes, seen, todo = self._classes(), set(), [cls]
        while todo:
            current = todo.pop()
            if current in seen or current not in classes:
                continue
            seen.add(current)
            if attr in self._members(current):
                return True
            todo.extend(classes[current].bases)
        return False

    def to_prompt(self, max_chars: int = 80_000) -> str:
        lines, module = [], None
        for e in sorted(self.entries, key=lambda x: (x.module, x.qualname)):
            if e.module != module:
                module = e.module
                lines.append(f"\n# module {module}")
            if e.kind in {"class", "interface"}:
                lines.append(f"{e.kind} {e.qualname}({', '.join(e.bases)})")
            elif e.kind in {"function", "method"}:
                lines.append(f"  def {e.qualname}({', '.join(e.params)})" if e.kind == "method" else
                             f"def {e.qualname}({', '.join(e.params)})")
            elif e.kind in {"type", "constant"}:
                lines.append(f"{e.kind} {e.qualname}")
            else:
                lines.append(f"  {e.qualname}")
        return "\n".join(lines)[:max_chars]


def _module_name(path: Path, src_root: Path) -> str:
    rel = path.relative_to(src_root.parent).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def build_surface_map(repo_dir: Path, src_roots: list[str], suffixes: tuple[str, ...] = PY_SUFFIXES,
                      exclude: list[str] | tuple[str, ...] = ()) -> SurfaceMap:
    entries: list[SurfaceEntry] = []
    for root in src_roots:
        src_root = Path(repo_dir) / root
        for path in source_paths(repo_dir, root, suffixes, exclude):
            module = _module_name(path, src_root)
            if is_js(path.name):
                entries.extend(_js_entries(path.read_text(encoding="utf-8"), module))
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in tree.body:
                if isinstance(node, ast.ClassDef):
                    entries.append(SurfaceEntry(module, node.name, "class",
                                                bases=tuple(_base_name(b) for b in node.bases)))
                    for item in node.body:
                        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            if not item.name.startswith("_") or item.name == "__init__":
                                entries.append(SurfaceEntry(module, f"{node.name}.{item.name}", "method", _params(item)))
                        elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                            entries.append(SurfaceEntry(module, f"{node.name}.{item.target.id}", "attribute"))
                        elif isinstance(item, ast.Assign):
                            for target in item.targets:
                                if isinstance(target, ast.Name):
                                    entries.append(SurfaceEntry(module, f"{node.name}.{target.id}", "attribute"))
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
                    entries.append(SurfaceEntry(module, node.name, "function", _params(node)))
    return SurfaceMap(entries)


_JS_IDENT = r"[A-Za-z_$][\w$]*"
_JS_FUNCTION = re.compile(rf"export\s+(?:default\s+)?(?:declare\s+)?(?:async\s+)?function\s*\*?\s*({_JS_IDENT})")
_JS_CLASS = re.compile(rf"export\s+(?:default\s+)?(?:declare\s+)?(?:abstract\s+)?(class|interface)\s+({_JS_IDENT})")
_JS_CONST = re.compile(rf"export\s+(?:declare\s+)?(?:const|let|var)\s+({_JS_IDENT})\s*(?::[^=]*)?=?\s*(.*)")
_JS_TYPE = re.compile(rf"export\s+(?:declare\s+)?(?:type|enum|namespace)\s+({_JS_IDENT})")


def _body_brace(code: str, start: int) -> int:
    """Index of the `{` that opens a class/interface body: the first one outside generic `<...>`."""
    angle = 0
    for k in range(start, len(code)):
        c = code[k]
        if c == "<":
            angle += 1
        elif c == ">" and code[k - 1] != "=":
            angle = max(0, angle - 1)
        elif c == "{" and angle == 0:
            return k
    return -1


def _heritage(header: str) -> tuple[str, ...]:
    """Base names after `extends` in a class/interface header (generic arguments and `implements` dropped)."""
    h = header.replace("=>", " ")
    while re.search(r"<[^<>]*>", h):
        h = re.sub(r"<[^<>]*>", "", h)
    m = re.search(r"\bextends\s+(.*?)(?:\bimplements\b|$)", h, re.S)
    if not m:
        return ()
    return tuple(b.strip().split(".")[-1] for b in m.group(1).split(",") if b.strip())
_JS_MODIFIERS = r"(?:(?:public|protected|private|static|readonly|async|override|abstract|declare|get|set)\s+)*"
_JS_METHOD = re.compile(rf"\s*({_JS_MODIFIERS})(#?{_JS_IDENT})\s*\??\s*(?:<[^(]*>)?\s*\(")
_JS_FIELD = re.compile(rf"\s*({_JS_MODIFIERS})(#?{_JS_IDENT})\s*[?!]?\s*[:=;]")
_JS_NOT_MEMBERS = {"constructor", "if", "for", "while", "switch", "return", "catch", "function"}


def _js_params(text: str, start: int) -> tuple[str, ...]:
    """Parameter names of the parenthesised list that starts at text[start] == "("."""
    depth, k = 0, start
    while k < len(text):
        depth += {"(": 1, "[": 1, "{": 1, "<": 1, ")": -1, "]": -1, "}": -1, ">": -1}.get(text[k], 0)
        if depth == 0:
            break
        k += 1
    names, depth, current = [], 0, ""
    for ch in text[start + 1:k]:
        if ch in "([{<":
            depth += 1
        elif ch in ")]}>":
            depth -= 1
        if ch == "," and depth == 0:
            names.append(current)
            current = ""
        else:
            current += ch
    names.append(current)
    found = (re.match(rf"\s*(?:\.\.\.)?({_JS_IDENT})", n) for n in names)
    return tuple(m.group(1) for m in found if m and m.group(1) != "this")


def _line_depths(code: str) -> list[tuple[int, int]]:
    """(offset, brace depth) at the start of every line of masked code."""
    result, depth, offset = [], 0, 0
    for line in code.split("\n"):
        result.append((offset, depth))
        depth += line.count("{") - line.count("}")
        offset += len(line) + 1
    return result


def _js_entries(text: str, module: str) -> list[SurfaceEntry]:
    code = strip_js(text)
    entries: list[SurfaceEntry] = []
    lines = _line_depths(code)
    for index, (offset, depth) in enumerate(lines):
        if depth != 0:
            continue
        end = code.find("\n", offset)
        line = code[offset:end if end >= 0 else len(code)].strip()
        if m := _JS_FUNCTION.match(line):
            paren = line.find("(", m.end())
            entries.append(SurfaceEntry(module, m.group(1), "function", _js_params(line, paren) if paren >= 0 else ()))
        elif m := _JS_CLASS.match(line):
            brace = _body_brace(code, offset + m.end())
            if brace < 0:
                continue
            kind_name, cls = m.group(1), m.group(2)
            entries.append(SurfaceEntry(module, cls, kind_name, bases=_heritage(code[offset:brace])))
            brace_line = max(i for i, (start, _) in enumerate(lines) if start <= brace)  # header may span lines
            for member_offset, member_depth in lines[brace_line + 1:]:
                if member_depth == 0:
                    break
                if member_depth != 1:
                    continue
                end = code.find("\n", member_offset)
                member = code[member_offset:end if end >= 0 else len(code)]
                kind, mm = "method", _JS_METHOD.match(member)
                if not mm:
                    kind, mm = "attribute", _JS_FIELD.match(member)
                if not mm:
                    continue
                modifiers, name = mm.group(1).split(), mm.group(2)
                if name in _JS_NOT_MEMBERS or name.startswith(("#", "_")) or {"private", "protected"} & set(modifiers):
                    continue
                params = _js_params(member, member.find("(", mm.start(2))) if kind == "method" else ()
                entries.append(SurfaceEntry(module, f"{cls}.{name}", kind, params))
        elif m := _JS_TYPE.match(line):
            entries.append(SurfaceEntry(module, m.group(1), "type"))
        elif m := _JS_CONST.match(line):
            value = m.group(2)
            arrow = re.match(r"(?:async\s+)?(?:<[^(]*>)?\s*\(", value)
            if arrow and "=>" in value:
                entries.append(SurfaceEntry(module, m.group(1), "function",
                                            _js_params(value, value.find("(", arrow.start()))))
            else:
                entries.append(SurfaceEntry(module, m.group(1), "constant"))
    return entries
