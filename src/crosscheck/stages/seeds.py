"""S1 — seeds: real open feature requests (snapshotted for offline replay) plus LLM proposals."""

from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path

from crosscheck.models import Seed
from crosscheck.prompts import load_prompt

_API = "https://api.github.com/repos/{slug}/{what}?state={state}&per_page=100&page={page}"


def _get(url: str) -> list:
    request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "crosscheck"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def snapshot_issues(slug: str, out: Path, max_pr_pages: int = 25) -> list[Seed]:
    """Save open issues with a `has_pr` flag (any PR, open or merged, that references the issue)."""
    issues, page = [], 1
    while True:
        batch = _get(_API.format(slug=slug, what="issues", state="open", page=page))
        if not batch:
            break
        issues += [i for i in batch if "pull_request" not in i]
        page += 1
    referenced: set[int] = set()
    for page in range(1, max_pr_pages + 1):
        batch = _get(_API.format(slug=slug, what="pulls", state="all", page=page))
        if not batch:
            break
        for pr in batch:
            text = f"{pr.get('title') or ''}\n{pr.get('body') or ''}"
            referenced.update(int(n) for n in re.findall(r"#(\d+)\b", text))
            referenced.update(int(n) for n in re.findall(rf"{re.escape(slug)}/issues/(\d+)", text))
    records = sorted(
        (
            {
                "number": i["number"],
                "title": i["title"],
                "body": (i.get("body") or "")[:4000],
                "url": i["html_url"],
                "labels": [label["name"] for label in i.get("labels", [])],
                "has_pr": i["number"] in referenced,
            }
            for i in issues
        ),
        key=lambda r: r["number"],
    )
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
    return load_seeds(out)


def load_seeds(path: Path) -> list[Seed]:
    records = json.loads(Path(path).read_text(encoding="utf-8"))
    return [
        Seed(f"issue-{r['number']}", "issue", r["title"], r.get("body", ""), r.get("url"), r["number"])
        for r in records
        if not r.get("has_pr")
    ]


_IDEAS_SCHEMA = {
    "type": "object",
    "properties": {
        "ideas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"title": {"type": "string"}, "body": {"type": "string"}},
                "required": ["title", "body"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["ideas"],
    "additionalProperties": False,
}


# click's spread of feature kinds (its prompt must stay byte-identical so recorded responses replay)
_CLICK_KINDS = ("new parameter types, new options on existing\n  parameters, parsing rules, help/usage output, "
                "environment-variable configuration, error reporting,\n  introspection APIs, and interactions between "
                "existing features")


def propose_seeds(llm, surface, n: int, *, repo: str, tag: str, model: str = "claude-opus-5-5",
                  categories: list[str] | tuple[str, ...] = ()) -> list[Seed]:
    """Model-proposed feature requests, spread over the profile's feature-card categories (click's by default)."""
    kinds = (f"these categories: {', '.join(c.replace('_', ' ') for c in categories)}" if categories
             else _CLICK_KINDS)
    response = llm.complete(
        role="seed_proposer",
        provider="anthropic",
        model=model,
        system=load_prompt("seed_propose").format(repo=repo, tag=tag, n=n, surface=surface.to_prompt(), kinds=kinds),
        user=f"Propose {n} feature requests.",
        schema=_IDEAS_SCHEMA,
        effort="high",
    )
    return [Seed(f"llm-{i + 1}", "llm", idea["title"], idea["body"]) for i, idea in enumerate(response.data["ideas"][:n])]
