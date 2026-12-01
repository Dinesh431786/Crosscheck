"""Public API surface map (AST): what exists, so specs are grounded and novelty can be checked."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path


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
        return {e.qualname: e for e in self.entries if e.kind == "class"}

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
            if e.kind == "class":
                lines.append(f"class {e.qualname}({', '.join(e.bases)})")
            elif e.kind in {"function", "method"}:
                lines.append(f"  def {e.qualname}({', '.join(e.params)})" if e.kind == "method" else
                             f"def {e.qualname}({', '.join(e.params)})")
            else:
                lines.append(f"  {e.qualname}")
        return "\n".join(lines)[:max_chars]


def _module_name(path: Path, src_root: Path) -> str:
    rel = path.relative_to(src_root.parent).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def build_surface_map(repo_dir: Path, src_roots: list[str]) -> SurfaceMap:
    entries: list[SurfaceEntry] = []
    for root in src_roots:
        src_root = Path(repo_dir) / root
        for path in sorted(src_root.rglob("*.py")):
            module = _module_name(path, src_root)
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
