"""Evidence: per-task dossiers and the factory report (static HTML, rubric-ordered sections)."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

from crosscheck.package import TEMPLATES
from crosscheck.pipeline import latest_stage


def _final_gates(stages: dict) -> list[dict]:
    keys = sorted((k for k in stages if k == "gates" or k.startswith("gates:")),
                  key=lambda k: int(k.split(":")[1]) if ":" in k else 0)
    return stages[keys[-1]] if keys else []


def _load_json(path: Path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _shipped_variation(diversity: dict, shipped: set) -> dict:
    """The pipeline measures every validated candidate; report the pairs whose tasks both shipped."""
    pairs = {k: v for k, v in (diversity.get("pairs") or {}).items() if set(k.split("|")) <= shipped}
    values = list(pairs.values())
    summary = {
        "pairs": len(values),
        "mean_function_distance": round(1 - sum(v["function_jaccard"] for v in values) / len(values), 3)
        if values else None,
        "mean_spec_distance": round(1 - sum(v["spec_jaccard"] for v in values) / len(values), 3) if values else None,
        "same_category_pairs": sum(1 for v in values if v["same_category"]),
        "too_similar": sum(1 for a, b in diversity.get("too_similar", []) if {a, b} <= shipped),
    }
    return {**diversity, "pairs": pairs, "summary": summary}


def collect(run_dir: Path, tasks_dir: Path, validation_dir: Path | None = None, ledger_path: Path | None = None,
            models_path: Path | None = None, repo_label: str = "click 8.5.1") -> dict:
    run_dir, tasks_dir = Path(run_dir), Path(tasks_dir)
    state = _load_json(run_dir / "state.json", {})
    summary = _load_json(run_dir / "summary.json", {})
    shipped = set(summary.get("shipped", []))
    validation_dir = Path(validation_dir) if validation_dir else Path("validation")

    tasks = []
    for candidate, stages in state.items():
        record = latest_stage(stages, "validated")
        if candidate == "_run" or not record or record["slug"] not in shipped:
            continue
        bundle = record["bundle"]
        quality = {g["gate"]: g for g in latest_stage(stages, "quality") or []}
        solver = quality.get("solver_panel", {}).get("details", {})
        validation = _load_json(validation_dir / f"{Path(record['task_dir']).name}.json", None)
        consensus = stages.get("consensus", {})
        tasks.append({
            "candidate": candidate,
            "slug": record["slug"],
            "task_name": Path(record["task_dir"]).name,
            "title": bundle["spec"]["title"],
            "category": bundle["card"]["category"],
            "modules": bundle["card"]["modules"],
            "seed": bundle["metadata"].get("seed_issue", ""),
            "requirements": len(bundle["spec"]["requirements"]),
            "f2p": len(bundle["f2p"]),
            "p2p": len(bundle["p2p"]),
            "consensus_rounds": consensus.get("rounds"),
            "rulings": [r.get("verdict") for r in consensus.get("rulings", [])],
            "gates": _final_gates(stages),
            "harbor": latest_stage(stages, "harbor") or {},
            "solver_rewards": solver.get("rewards", {}),
            "difficulty": solver.get("difficulty", "unknown"),
            "harbor_check": quality.get("harbor_check", {}),
            "lint": quality.get("harbor_lint", {}),
            "validation": validation,
        })
    tasks.sort(key=lambda t: t["slug"])
    dropped_ids = set(summary.get("dropped", {}))
    spare = sorted(record["slug"] for candidate, stages in state.items()
                   if candidate != "_run" and candidate not in dropped_ids and "dropped" not in stages
                   and (record := latest_stage(stages, "validated")) and record["slug"] not in shipped)

    ledger = defaultdict(float)
    # The run's own ledger (saved by scripts/finish_run.sh) is authoritative; the workdir ledger is shared by
    # every run and smoke test, so it is only the fallback while a run is still in progress.
    ledger_file = run_dir / "llm-ledger.jsonl"
    if not ledger_file.exists():
        ledger_file = Path(ledger_path) if ledger_path else run_dir.parent.parent / ".work" / "llm-ledger.jsonl"
    if ledger_file.exists():
        for line in ledger_file.read_text(encoding="utf-8").splitlines():
            if line.strip():
                entry = json.loads(line)
                ledger[f"{entry.get('provider')} · {entry.get('role')}"] += float(entry.get("cost_usd", 0))
    models = yaml.safe_load(Path(models_path).read_text(encoding="utf-8")) if models_path and Path(models_path).exists() else {}
    manual = Path("manual_fixes.jsonl")
    return {
        "run_id": run_dir.name,
        "repo_label": repo_label,
        "tasks_dir": tasks_dir.name if tasks_dir.is_absolute() else tasks_dir.as_posix(),  # README links are relative
        "report": "reports/factory-report.html",
        "status": summary.get("status", "not run"),
        "funnel": summary.get("funnel", {}),
        "cost": summary.get("cost", {}),
        "dropped": sorted(summary.get("dropped", {}).items()),
        "spare": spare,
        "drop_reasons": Counter(reason.split(":")[0] for reason in summary.get("dropped", {}).values()),
        "baseline_p2p": len(state.get("_run", {}).get("baseline", [])),
        "diversity": _shipped_variation(state.get("_run", {}).get("diversity", {}), shipped),
        "categories": Counter(t["category"] for t in tasks),
        "tasks": tasks,
        "ledger": sorted(((k, round(v, 3)) for k, v in ledger.items()), key=lambda kv: -kv[1]),
        "models": models,
        "manual_fixes": [json.loads(l) for l in manual.read_text(encoding="utf-8").splitlines() if l.strip()]
        if manual.exists() else [],
    }


def render_report(data: dict, out: Path) -> Path:
    env = Environment(loader=FileSystemLoader(str(TEMPLATES)), autoescape=select_autoescape(["html", "j2"]))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(env.get_template("report.html.j2").render(**data), encoding="utf-8", newline="\n")
    return out


def write_dossier(task_dir: Path, task: dict) -> Path:
    dossier = Path(task_dir) / "dossier"
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / "dossier.json").write_text(json.dumps(task, indent=2), encoding="utf-8", newline="\n")
    gate_rows = "\n".join(
        f"| {g['gate']} | {'pass' if g['passed'] else 'FAIL'} | {g.get('score')} |" for g in task["gates"])
    solver_rows = "\n".join(f"| {m} | {r} |" for m, r in task["solver_rewards"].items()) or "| (not run) | |"
    validation = task.get("validation")
    lines = [
        f"# Evidence dossier — {task['title']}",
        "",
        f"- Task: `{task['task_name']}` · category **{task['category']}** · modules {', '.join(task['modules'])}",
        f"- Seed: {task['seed']}",
        f"- {task['requirements']} requirements · {task['f2p']} fail-to-pass tests · {task['p2p']} pass-to-pass tests",
        f"- Blind consensus: {task['consensus_rounds']} round(s); arbiter rulings: {', '.join(task['rulings']) or 'none'}",
        f"- Harbor: nop {task['harbor'].get('nop')} · oracle {task['harbor'].get('oracle')}",
        f"- Difficulty (solver panel): **{task['difficulty']}**",
        "",
        "## Gates",
        "",
        "| gate | result | score |",
        "|---|---|---|",
        gate_rows,
        "",
        "## Solver panel (instruction-only attempts)",
        "",
        "| agent model | reward |",
        "|---|---|",
        solver_rows,
        "",
        "## Key-free re-validation",
        "",
        (f"ok={validation['ok']} · nop {validation['nop']} · oracle {validation['oracle']}" if validation else "not run"),
        "",
    ]
    (dossier / "README.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return dossier


FUNNEL_ORDER = [("seeds", "seeds"), ("novel", "novel"), ("selected", "selected"), ("consensus_agreed", "agreed"),
                ("gates_passed", "passed the attacks"), ("harbor_validated", "Harbor-validated"),
                ("quality_passed", "passed the solver panel"), ("shipped", "shipped")]


def _gate(task: dict, name: str) -> dict:
    return next((g for g in task["gates"] if g["gate"] == name), {})


def _source(seed: str) -> str:
    """A real issue as a link, or a model-proposed idea."""
    match = re.search(r"github\.com/[^/]+/[^/]+/issues/(\d+)", seed or "")
    return f"[issue #{match.group(1)}]({seed})" if match else "model idea"


def _solvers(rewards: dict) -> str:
    if not rewards:
        return "n/a"
    return " \u00b7 ".join(f"{'Claude' if 'claude' in m.lower() else 'GPT'} {r:.1f}" for m, r in rewards.items())


def results_markdown(data: dict) -> str:
    """The README results block, generated from the same data as the HTML report."""
    funnel, cost = data.get("funnel", {}), data.get("cost", {})
    total = sum(cost.values())
    tasks = data["tasks"]
    steps = " \u2192 ".join(f"{funnel[k]} {label}" for k, label in FUNNEL_ORDER if k in funnel)
    lines = [
        f"**Run `{data.get('run_id', 'main')}`** (`runs/{data.get('run_id', 'main')}`, status "
        f"`{data.get('status')}`): {steps}. Funnel stages are counted from the "
        "run record under the current gate rules.",
        f"API cost ${total:.2f} (Anthropic ${cost.get('anthropic', 0):.2f}, Azure ${cost.get('azure', 0):.2f})"
        + (f", ${total / len(tasks):.2f} per shipped task including dropped candidates." if tasks else "."),
        "",
        "| Task | Source | Category | Feature tests | Mutant kill | Wrong variants caught | nop \u00d73 "
        "| oracle \u00d73 | Solvers | Difficulty |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for t in tasks:
        sem = _gate(t, "semantic_mutants").get("details", {})
        harbor = t.get("harbor", {})
        lines.append(
            f"| [`{t['task_name']}`]({data.get('tasks_dir', 'tasks')}/{t['task_name']}) | {_source(t.get('seed', ''))} "
            f"| {t['category'].replace('_', ' ')} | {t['f2p']} "
            f"| {(_gate(t, 'mutation').get('score') or 0) * 100:.0f}% "
            f"| {sem.get('killed', 0)}/{sem.get('valid', 0)} "
            f"| {' '.join(f'{r:.1f}' for r in harbor.get('nop', [])) or 'n/a'} "
            f"| {' '.join(f'{r:.1f}' for r in harbor.get('oracle', [])) or 'n/a'} "
            f"| {_solvers(t.get('solver_rewards', {}))} | {t.get('difficulty', 'unknown')} |")
    variation = (data.get("diversity") or {}).get("summary") or {}
    if variation.get("pairs"):
        overlap = ("no two tasks change a common function" if variation.get("mean_function_distance") == 1.0 else
                   f"mean changed-function distance {variation['mean_function_distance']:.2f}")
        lines += ["", f"Variation, measured on the reference patches over {variation['pairs']} task pairs: {overlap}; "
                      f"mean specification distance {variation['mean_spec_distance']:.2f}; "
                      f"{variation['same_category_pairs']} pairs share a category."]
    dropped = data.get("dropped", [])
    screened = [cid for cid, reason in dropped if reason.startswith("novelty")]
    later = [(cid, reason) for cid, reason in dropped if not reason.startswith("novelty")]
    if dropped:
        lines += ["", f"Dropped (every reason is recorded in `runs/{data.get('run_id', 'main')}/summary.json`):", ""]
        if screened:
            lines.append(f"- {len(screened)} seeds rejected by the novelty and scope judge (already in "
                         f"{data.get('repo_label', 'click 8.5.1')}, not a feature request, or out of scope)")
        errors: dict[str, list[str]] = {}  # the same API error dropping several candidates is one event
        for cid, reason in later:
            if reason.startswith("error:"):
                message = re.search(r"'message': '([^']+)'", reason)
                errors.setdefault(reason.split(" - {")[0].removeprefix("error: ") +
                                  (f": {message.group(1)}" if message else ""), []).append(cid)
            else:
                lines.append(f"- `{cid}`: {reason}")
        lines += [f"- {len(ids)} stopped by an API error, not by a quality gate ({what}): "
                  + ", ".join(f"`{cid}`" for cid in ids) for what, ids in errors.items()]
    if data.get("spare"):
        lines += ["", f"Passed every check but not shipped (the run's target of {len(tasks)} tasks was reached; "
                      f"ranked by score): " + ", ".join(f"`{slug}`" for slug in data["spare"]) + "."]
    lines += ["", f"Full evidence: `{data.get('report', 'reports/factory-report.html')}` and "
                  f"`{data.get('tasks_dir', 'tasks')}/<task>/dossier/`."]
    return "\n".join(lines)


def update_readme_results(readme: Path, data: dict, marker: str = "RESULTS") -> bool:
    """Replace the text between the <marker> markers; returns False (and changes nothing) without them."""
    start, end = f"<!-- {marker}:START -->", f"<!-- {marker}:END -->"
    readme = Path(readme)
    text = readme.read_text(encoding="utf-8")
    if start not in text or end not in text:
        return False
    head, rest = text.split(start, 1)
    _, tail = rest.split(end, 1)
    new = f"{head}{start}\n{results_markdown(data)}\n{end}{tail}"
    readme.write_bytes(new.encode("utf-8"))
    return True
