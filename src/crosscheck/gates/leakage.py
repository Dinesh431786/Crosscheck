"""Leakage gate: the instruction must not contain the solution's code.

Compares the instruction with the code the reference patch adds (string literals and comments
removed — exact user-facing messages appear in specs by design). Tokens that are public-interface
names or punctuation are neutral; the score is the most informative tokens in any shared run."""

from __future__ import annotations

import re

from crosscheck.languages import is_js, is_test_path, strip_js
from crosscheck.models import GateResult, TaskBundle

_TOKEN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|\d+|[^\s\w]")
_STRING = re.compile(r"(\"\"\"|''')[\s\S]*?\1|[rbuRBUfF]*\"(?:\\.|[^\"\\\n])*\"|[rbuRBUfF]*'(?:\\.|[^'\\\n])*'")
_COMMENT = re.compile(r"#.*$", re.M)


def _added_code(patch: str) -> str:
    """Added non-test source lines of the patch with string literals and comments removed (Python first, then
    JavaScript/TypeScript, each stripped by its own rules)."""
    keep, js_keep, current = [], [], None
    for line in patch.splitlines():
        if line.startswith("+++ "):
            path = line[4:].strip()
            source = "/tests/" not in path and not path.startswith(("b/tests/", "b/docs/"))
            current = ("py" if path.endswith(".py") and source else
                       "js" if is_js(path) and source and not is_test_path(path) else None)
        elif current and line.startswith("+"):
            (keep if current == "py" else js_keep).append(line[1:])
    code = _COMMENT.sub("", _STRING.sub(" ", "\n".join(keep)))
    return code + "\n" + strip_js("\n".join(js_keep)) if js_keep else code


def _informative(token: str, allowed: set[str]) -> bool:
    return token not in allowed and (token[0].isalnum() or token[0] == "_")


def max_shared_run(instruction: str, patch: str, allowed: set[str]) -> int:
    a = _TOKEN.findall(instruction)
    b = _TOKEN.findall(_added_code(patch))
    if not a or not b:
        return 0
    prefix = [0]
    for token in b:
        prefix.append(prefix[-1] + (1 if _informative(token, allowed) else 0))
    best = 0
    previous = [0] * (len(b) + 1)
    for token_a in a:
        current = [0] * (len(b) + 1)
        for j, token_b in enumerate(b, start=1):
            if token_a == token_b:
                run = previous[j - 1] + 1
                current[j] = run
                informative = prefix[j] - prefix[j - run]
                if informative > best:
                    best = informative
        previous = current
    return best


def leakage_gate(bundle: TaskBundle, threshold: int = 8) -> GateResult:
    allowed = set(_TOKEN.findall(bundle.spec.interface))
    run = max_shared_run(bundle.spec.render(), bundle.solution_patch, allowed)
    return GateResult("leakage", run < threshold, float(run), {"max_informative_shared_run": run, "threshold": threshold})
