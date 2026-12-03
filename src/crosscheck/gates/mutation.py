"""Mechanical mutation testing restricted to the lines the reference patch added.
A mutant is killed when at least one fail-to-pass test stops passing."""

from __future__ import annotations

import ast
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from crosscheck.languages import is_js, is_test_path, js_code_mask
from crosscheck.models import GateResult, TaskBundle
from crosscheck.patching import added_lines, patched_files

__all__ = ["Mutant", "added_lines", "mechanical_mutants", "mutation_gate"]

_SWAP_CMP = {
    ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt,
    ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Is: ast.IsNot, ast.IsNot: ast.Is,
    ast.In: ast.NotIn, ast.NotIn: ast.In,
}
_SWAP_BIN = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.FloorDiv, ast.Mod: ast.Mult}
_DELETABLE = (ast.Expr, ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Raise)
_ORDER = ["compare", "negate_condition", "delete", "return_none", "boolop", "constant", "binop", "unary"]


@dataclass(frozen=True)
class Mutant:
    file: str
    line: int
    operator: str
    new_text: str
    description: str = ""


def _splice(lines: list[str], node: ast.AST, replacement: str) -> str:
    line = lines[node.lineno - 1]
    raw = line.encode("utf-8")
    new_line = (raw[: node.col_offset] + replacement.encode("utf-8") + raw[node.end_col_offset:]).decode("utf-8")
    return "".join(lines[: node.lineno - 1] + [new_line] + lines[node.lineno:])


def _single_line(node: ast.AST) -> bool:
    return getattr(node, "lineno", None) is not None and node.lineno == getattr(node, "end_lineno", None)


def _variants(node: ast.AST, parents: dict, docstrings: set[int]):
    """Yield (operator, target_node, replacement_source, description)."""
    if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in _SWAP_CMP:
        mutated = ast.Compare(node.left, [_SWAP_CMP[type(node.ops[0])]()], node.comparators)
        yield "compare", node, ast.unparse(mutated), f"{ast.unparse(node)} -> {ast.unparse(mutated)}"
    elif isinstance(node, ast.BoolOp):
        mutated = ast.BoolOp(ast.Or() if isinstance(node.op, ast.And) else ast.And(), node.values)
        yield "boolop", node, ast.unparse(mutated), "and/or swapped"
    elif isinstance(node, ast.BinOp) and type(node.op) in _SWAP_BIN:
        mutated = ast.BinOp(node.left, _SWAP_BIN[type(node.op)](), node.right)
        yield "binop", node, ast.unparse(mutated), f"{ast.unparse(node)} -> {ast.unparse(mutated)}"
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        yield "unary", node, f"({ast.unparse(node.operand)})", "`not` removed"
    elif isinstance(node, ast.Constant) and id(node) not in docstrings and not isinstance(parents.get(id(node)), ast.JoinedStr):
        if isinstance(node.value, bool):
            yield "constant", node, repr(not node.value), f"{node.value} -> {not node.value}"
        elif isinstance(node.value, int):
            yield "constant", node, repr(node.value + 1), f"{node.value} -> {node.value + 1}"
        elif isinstance(node.value, str) and node.value:
            yield "constant", node, repr("__mut__"), "string constant replaced"
    if isinstance(node, (ast.If, ast.While)) and _single_line(node.test):
        yield "negate_condition", node.test, f"not ({ast.unparse(node.test)})", "condition negated"
    if isinstance(node, ast.Return) and node.value is not None and _single_line(node.value) and not (
        isinstance(node.value, ast.Constant) and node.value.value is None
    ):
        yield "return_none", node.value, "None", "return value replaced by None"


# JavaScript/TypeScript: token swaps on code (never inside strings, template literals, regex literals or
# comments). Comparison operators must have spaces on both sides, which keeps generics (`Array<T>`) and
# arrows (`=>`) out; no line is ever deleted, so every mutant still parses.
_JS_SWAP = {"===": "!==", "!==": "===", "==": "!=", "!=": "==", "<": "<=", "<=": "<", ">": ">=", ">=": ">",
            "&&": "||", "||": "&&"}
_JS_OP = re.compile(r"(?<=\s)(===|!==|==|!=|<=|>=|&&|\|\||<|>)(?=\s)")
_JS_BOOL = re.compile(r"(?<![\w$.])(true|false)(?![\w$])")
_JS_NUMBER = re.compile(r"(?<![\w$.])\d+(?![\w$.])")
_JS_RETURN = re.compile(r"(?<![\w$.])return\s+(?!undefined\s*;)([^;]+);\s*$")


def text_mutants(text: str, lines: set[int]) -> list[tuple[str, int, str, str]]:
    """(operator, line, mutated text, description) for each single-token mutant on the given lines."""
    mask = js_code_mask(text)
    source_lines = text.splitlines(keepends=True)
    offsets, total = [], 0
    for line in source_lines:
        offsets.append(total)
        total += len(line)
    result = []
    for line_no in sorted(lines):
        if not 1 <= line_no <= len(source_lines):
            continue
        line, start = source_lines[line_no - 1], offsets[line_no - 1]

        def code(a: int, b: int) -> bool:
            return all(mask[start + k] for k in range(a, b))

        def mutant(operator: str, a: int, b: int, replacement: str, description: str) -> None:
            new_line = line[:a] + replacement + line[b:]
            result.append((operator, line_no, "".join(source_lines[:line_no - 1] + [new_line] +
                                                      source_lines[line_no:]), description))

        for m in _JS_OP.finditer(line):
            if code(m.start(), m.end()):
                swapped = _JS_SWAP[m.group(1)]
                mutant("boolop" if m.group(1) in {"&&", "||"} else "compare", m.start(), m.end(), swapped,
                       f"{m.group(1)} -> {swapped}")
        for m in _JS_BOOL.finditer(line):
            if code(m.start(), m.end()):
                flipped = "false" if m.group(1) == "true" else "true"
                mutant("constant", m.start(), m.end(), flipped, f"{m.group(1)} -> {flipped}")
        for m in _JS_NUMBER.finditer(line):
            if code(m.start(), m.end()):
                mutant("constant", m.start(), m.end(), str(int(m.group()) + 1), f"{m.group()} -> {int(m.group()) + 1}")
        if (m := _JS_RETURN.search(line)) and code(m.start(), m.start() + 6):
            mutant("return_none", m.start(1), m.end(1), "undefined", "return value replaced by undefined")
    return result


def mechanical_mutants(repo_dir: Path, patch: str, limit: int = 40) -> list[Mutant]:
    files = patched_files(repo_dir, patch)
    by_operator: dict[str, list[Mutant]] = defaultdict(list)
    seen: set[str] = set()
    for rel, lines_added in sorted(added_lines(patch).items()):
        if rel in files and is_js(rel) and not is_test_path(rel):
            for operator, line_no, new_text, description in text_mutants(files[rel], lines_added):
                if new_text != files[rel] and new_text not in seen:
                    seen.add(new_text)
                    by_operator[operator].append(Mutant(rel, line_no, operator, new_text, description))
            continue
        if not rel.endswith(".py") or rel not in files:
            continue
        text = files[rel]
        lines = text.splitlines(keepends=True)
        tree = ast.parse(text)
        parents = {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
        docstrings = {
            id(stmt.value) for stmt in ast.walk(tree)
            if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str)
        }
        nodes = sorted((n for n in ast.walk(tree) if hasattr(n, "lineno")), key=lambda n: (n.lineno, n.col_offset))
        for node in nodes:
            candidates = []
            for operator, target, replacement, description in _variants(node, parents, docstrings):
                if _single_line(target) and target.lineno in lines_added:
                    candidates.append((operator, target.lineno, _splice(lines, target, replacement), description))
            if isinstance(node, _DELETABLE) and _single_line(node) and node.lineno in lines_added and id(getattr(node, "value", None)) not in docstrings:
                line = lines[node.lineno - 1]
                indent = line[: len(line) - len(line.lstrip())]
                newline = "\n" if line.endswith("\n") else ""
                deleted = "".join(lines[: node.lineno - 1] + [f"{indent}pass{newline}"] + lines[node.lineno:])
                candidates.append(("delete", node.lineno, deleted, f"deleted: {line.strip()[:60]}"))
            for operator, line_no, new_text, description in candidates:
                if new_text == text or new_text in seen:
                    continue
                try:
                    ast.parse(new_text)
                except SyntaxError:
                    continue
                seen.add(new_text)
                by_operator[operator].append(Mutant(rel, line_no, operator, new_text, description))
    # round-robin across operators so a small limit still samples every kind of fault
    ordered, queues = [], [by_operator[op] for op in _ORDER if by_operator[op]]
    while queues and len(ordered) < limit:
        for queue in list(queues):
            if queue and len(ordered) < limit:
                ordered.append(queue.pop(0))
            if not queue:
                queues.remove(queue)
    return ordered


def mutation_gate(bundle: TaskBundle, sandbox, repo_dir: Path, threshold: float = 0.8, limit: int = 40) -> GateResult:
    mutants = mechanical_mutants(repo_dir, bundle.solution_patch, limit)
    if not mutants:
        return GateResult("mutation", False, None, {"total": 0, "reason": "no mutants could be generated"})
    killed, survivors, by_regressions = [], [], 0
    for mutant in mutants:
        # pass 1 (fast): feature tests only
        outcomes = sandbox.run_tests(
            patch=bundle.solution_patch, test_files=bundle.test_files,
            overlay={mutant.file: mutant.new_text}, select=sorted(bundle.test_files),
        )[0]
        if any(outcomes.get(t) != "passed" for t in bundle.f2p):
            killed.append(mutant)
            continue
        # pass 2 (faithful to the real grader): full suite — a broken regression test also detects it
        outcomes = sandbox.run_tests(
            patch=bundle.solution_patch, test_files=bundle.test_files, overlay={mutant.file: mutant.new_text},
        )[0]
        if any(outcomes.get(t) != "passed" for t in bundle.f2p) or any(outcomes.get(t) != "passed" for t in bundle.p2p):
            killed.append(mutant)
            by_regressions += 1
        else:
            survivors.append(mutant)
    score = len(killed) / len(mutants)
    return GateResult(
        "mutation", score >= threshold, round(score, 3),
        {
            "total": len(mutants), "killed": len(killed), "threshold": threshold,
            "killed_by_regressions": by_regressions,
            "by_operator": {op: sum(1 for m in mutants if m.operator == op) for op in _ORDER},
            "survivors": [{"file": m.file, "line": m.line, "operator": m.operator, "description": m.description,
                           "mutated": m.new_text.splitlines()[m.line - 1].strip()}
                          for m in survivors],
        },
    )


EQUIVALENCE_SCHEMA = {
    "type": "object",
    "properties": {"equivalent": {"type": "array", "items": {"type": "integer"}}},
    "required": ["equivalent"],
    "additionalProperties": False,
}


def equivalence_filter(result: GateResult, bundle: TaskBundle, llm, model: str = "claude-opus-5-5") -> int:
    """Ask Claude which surviving mutants cannot change specified behaviour; returns how many."""
    survivors = result.details.get("survivors") or []
    if not survivors:
        return 0
    from crosscheck.prompts import load_prompt

    listing = "\n".join(f"[{i}] {s['file']}:{s['line']} ({s['operator']}) {s['description']} -> `{s['mutated']}`"
                        for i, s in enumerate(survivors))
    response = llm.complete(
        role="equivalence_judge", provider="anthropic", model=model, system=load_prompt("equivalence"),
        user=f"Specification:\n{bundle.spec.render()}\n\nReference patch:\n{bundle.solution_patch}\n\n"
             f"Surviving mutants:\n{listing}\n\nReturn the indices of the equivalent mutants.",
        schema=EQUIVALENCE_SCHEMA, effort="high",
    )
    return len({i for i in response.data["equivalent"] if 0 <= i < len(survivors)})


def rescore_with_equivalents(result: GateResult, equivalent: int) -> GateResult:
    """Kill rate excluding equivalent mutants (they cannot be killed by any correct test)."""
    total = result.details["total"] - equivalent
    killed = result.details["killed"]
    score = killed / total if total > 0 else 1.0
    threshold = result.details.get("threshold", 0.8)
    return GateResult("mutation", score >= threshold, round(score, 3), {**result.details, "equivalent": equivalent,
                                                                        "raw_score": result.score})
