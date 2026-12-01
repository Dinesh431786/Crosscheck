"""Evidence: per-task dossiers and the factory report (static HTML, rubric-ordered sections)."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

from crosscheck.package import TEMPLATES


def _final_gates(stages: dict) -> list[dict]:
    keys = sorted((k for k in stages if k == "gates" or k.startswith("gates:")),
                  key=lambda k: int(k.split(":")[1]) if ":" in k else 0)
    return stages[keys[-1]] if keys else []


def _load_json(path: Path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def collect(run_dir: Path, tasks_dir: Path, validation_dir: Path | None = None, ledger_path: Path | None = None,
            models_path: Path | None = None) -> dict:
    run_dir, tasks_dir = Path(run_dir), Path(tasks_dir)
    state = _load_json(run_dir / "state.json", {})
    summary = _load_json(run_dir / "summary.json", {})
    shipped = set(summary.get("shipped", []))
    validation_dir = Path(validation_dir) if validation_dir else Path("validation")

    tasks = []
    for candidate, stages in state.items():
        record = stages.get("validated")
        if candidate == "_run" or not record or record["slug"] not in shipped:
            continue
        bundle = record["bundle"]
        quality = {g["gate"]: g for g in stages.get("quality", [])}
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
            "harbor": stages.get("harbor", {}),
            "solver_rewards": solver.get("rewards", {}),
            "difficulty": solver.get("difficulty", "unknown"),
            "harbor_check": quality.get("harbor_check", {}),
            "lint": quality.get("harbor_lint", {}),
            "validation": validation,
        })
    tasks.sort(key=lambda t: t["slug"])

    ledger = defaultdict(float)
    ledger_file = Path(ledger_path) if ledger_path else run_dir.parent.parent / ".work" / "llm-ledger.jsonl"
    if ledger_file.exists():
        for line in ledger_file.read_text(encoding="utf-8").splitlines():
            if line.strip():
                entry = json.loads(line)
                ledger[f"{entry.get('provider')} · {entry.get('role')}"] += float(entry.get("cost_usd", 0))
    models = yaml.safe_load(Path(models_path).read_text(encoding="utf-8")) if models_path and Path(models_path).exists() else {}
    manual = Path("manual_fixes.jsonl")
    return {
        "status": summary.get("status", "not run"),
        "funnel": summary.get("funnel", {}),
        "cost": summary.get("cost", {}),
        "dropped": sorted(summary.get("dropped", {}).items()),
        "drop_reasons": Counter(reason.split(":")[0] for reason in summary.get("dropped", {}).values()),
        "baseline_p2p": len(state.get("_run", {}).get("baseline", [])),
        "diversity": state.get("_run", {}).get("diversity", {}),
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
