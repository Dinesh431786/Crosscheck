"""Measured variation between tasks: changed functions, categories, and spec text (spec §5.5)."""

from __future__ import annotations

import ast
import itertools
import re
from dataclasses import dataclass, field
from pathlib import Path

from crosscheck.languages import is_js, is_test_path
from crosscheck.models import TaskBundle
from crosscheck.patching import patched_files

_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def _touched_lines(patch: str) -> dict[str, set[int]]:
    """New-file line numbers of added lines (deletions map to the next new-file line), per file."""
    result: dict[str, set[int]] = {}
    current, line_no = None, 0
    for line in patch.splitlines():
        if line.startswith("+++ "):
            path = line[4:].strip()
            current = None if path == "/dev/null" else re.sub(r"^b/", "", path)
            if current:
                result.setdefault(current, set())
        elif (match := _HUNK.match(line)) and current:
            line_no = int(match.group(1))
        elif current and line.startswith("+") and not line.startswith("+++"):
            result[current].add(line_no)
            line_no += 1
        elif current and line.startswith("-") and not line.startswith("---"):
            result[current].add(line_no)
        elif current and line.startswith(" "):
            line_no += 1
    return result


def _module(rel_path: str) -> str:
    return re.sub(r"^src/", "", rel_path).removesuffix(".py").replace("/", ".").removesuffix(".__init__")


def _enclosing(tree: ast.Module, line: int) -> str | None:
    best, best_span = None, None

    def visit(node, prefix):
        nonlocal best, best_span
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = f"{prefix}.{child.name}" if prefix else child.name
                start = min([child.lineno] + [d.lineno for d in child.decorator_list])
                if start <= line <= (child.end_lineno or child.lineno):
                    span = (child.end_lineno or child.lineno) - start
                    if best_span is None or span <= best_span:
                        best, best_span = name, span
                    visit(child, name)

    visit(tree, "")
    return best


_JS_NAME = r"([A-Za-z_$][\w$]*)"
_JS_CONTEXT = [re.compile(p) for p in (
    rf"\bfunction\s*\*?\s*{_JS_NAME}", rf"\bclass\s+{_JS_NAME}", rf"\b(?:interface|type|enum|namespace)\s+{_JS_NAME}",
    rf"\b(?:const|let|var)\s+{_JS_NAME}",
    rf"^\s*(?:(?:public|protected|private|static|async|get|set|override|readonly)\s+)*{_JS_NAME}\s*[<(]",
)]


def _js_changed(rel: str, patch: str) -> set[str]:
    """For JavaScript/TypeScript: the declaration git names in each hunk header of `rel` (its function
    context), or the module itself for hunks without one (e.g. a new file)."""
    module = re.sub(r"^src/", "", rel)
    module = module[: module.rfind(".")].replace("/", ".") if "." in module else module.replace("/", ".")
    names, current = set(), None
    for line in patch.splitlines():
        if line.startswith("+++ "):
            current = re.sub(r"^b/", "", line[4:].strip())
        elif current == rel and _HUNK.match(line):
            context = line.split("@@", 2)[2].strip() if line.count("@@") >= 2 else ""
            match = next((m for p in _JS_CONTEXT if (m := p.search(context))), None)
            names.add(f"{module}.{match.group(1)}" if match else module)
    return names


def changed_functions(repo_dir: Path, patch: str) -> set[str]:
    """Qualified names (module.Class.function) of code a patch touches, measured on the patched files
    (Python) or read from the hunk headers' function context (JavaScript/TypeScript)."""
    touched = _touched_lines(patch)
    files = patched_files(repo_dir, patch) if any(rel.endswith(".py") for rel in touched) else {}
    names: set[str] = set()
    for rel, lines in touched.items():
        if is_js(rel) and not is_test_path(rel):
            names |= _js_changed(rel, patch)
            continue
        if not rel.endswith(".py") or rel not in files:
            continue
        tree = ast.parse(files[rel])
        module = _module(rel)
        for line in lines:
            inner = _enclosing(tree, line)
            names.add(f"{module}.{inner}" if inner else module)
    return names


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z_][a-z0-9_]{2,}", text.lower()))


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


@dataclass
class DiversityMatrix:
    pairs: dict[tuple[str, str], dict] = field(default_factory=dict)
    too_similar: list[tuple[str, str]] = field(default_factory=list)
    functions: dict[str, list[str]] = field(default_factory=dict)

    def summary(self) -> dict:
        values = list(self.pairs.values())
        return {
            "pairs": len(values),
            "mean_function_distance": round(1 - sum(v["function_jaccard"] for v in values) / len(values), 3) if values else None,
            "mean_spec_distance": round(1 - sum(v["spec_jaccard"] for v in values) / len(values), 3) if values else None,
            "same_category_pairs": sum(1 for v in values if v["same_category"]),
            "too_similar": len(self.too_similar),
        }


def measure(bundles: list[TaskBundle], repo_dir: Path, threshold: float = 0.5) -> DiversityMatrix:
    functions = {b.slug: changed_functions(repo_dir, b.solution_patch) for b in bundles}
    matrix = DiversityMatrix(functions={k: sorted(v) for k, v in functions.items()})
    for a, b in itertools.combinations(sorted(bundles, key=lambda x: x.slug), 2):
        same_category = a.card.category == b.card.category
        fn = _jaccard(functions[a.slug], functions[b.slug])
        spec = _jaccard(_tokens(a.spec.render()), _tokens(b.spec.render()))
        matrix.pairs[(a.slug, b.slug)] = {
            "same_category": same_category, "function_jaccard": round(fn, 3), "spec_jaccard": round(spec, 3),
        }
        if same_category and fn > threshold:
            matrix.too_similar.append((a.slug, b.slug))
    return matrix
