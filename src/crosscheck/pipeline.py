"""Orchestrator (spec §5.1): seeds -> novelty -> cards -> diverse selection -> per candidate
(spec -> blind roles -> consensus -> gates -> package -> Harbor nop/oracle -> quality) -> measured
diversity -> ship. Every stage result is persisted so an interrupted run resumes where it stopped."""

from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable

from crosscheck import serial
from crosscheck.gates.overfit import MAX_CHEAT_SHARE
from crosscheck.llm.client import BudgetExceeded, LLMOutputError
from crosscheck.models import GateResult, TaskBundle
from crosscheck.stages.planner import select_diverse

BLOCKING_GATES = {"mutation", "semantic_mutants", "overfit_probe", "leakage"}
BLOCKING_QUALITY = {"harbor_lint", "solver_panel"}
RUN = "_run"


class Manifest:
    """state.json (latest payload per candidate/stage) + manifest.jsonl (append-only history)."""

    def __init__(self, run_dir: Path):
        self.run_dir = Path(run_dir)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.state_path = self.run_dir / "state.json"
        self.log_path = self.run_dir / "manifest.jsonl"
        self._lock = threading.Lock()
        self.state: dict = json.loads(self.state_path.read_text(encoding="utf-8")) if self.state_path.exists() else {}

    def done(self, candidate: str, stage: str) -> bool:
        return stage in self.state.get(candidate, {})

    def get(self, candidate: str, stage: str):
        return self.state[candidate][stage]

    def record(self, candidate: str, stage: str, payload) -> None:
        with self._lock:
            self.state.setdefault(candidate, {})[stage] = payload
            tmp = self.state_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.state, indent=1), encoding="utf-8")
            tmp.replace(self.state_path)
            with self.log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"ts": time.time(), "candidate": candidate, "stage": stage}) + "\n")


def rev_key(stage: str, rev: int) -> str:
    """Stage name for a bundle revision: rev 0 is the first bundle, rev k the bundle after the k-th repair."""
    return stage if rev == 0 else f"{stage}:{rev}"


def _rev_of(key: str) -> int:
    return int(key.split(":")[1]) if ":" in key else 0


def latest_stage(stages: dict, stage: str):
    """The payload of the highest revision of `stage` ("validated", "validated:1", ...), or None."""
    keys = [k for k in stages if k == stage or (k.startswith(stage + ":") and k.split(":")[1].isdigit())]
    return stages[max(keys, key=_rev_of)] if keys else None


def rejudge(gate: GateResult) -> GateResult:
    """Apply today's pass rule to a recorded gate result; rules may tighten between resumes of a run."""
    if gate.gate == "overfit_probe" and gate.score is not None:
        return GateResult(gate.gate, gate.score <= MAX_CHEAT_SHARE, gate.score, gate.details)
    return gate


def still_valid(m: "Manifest", cid: str) -> bool:
    """Validated, and its final gates still pass under the current rules."""
    stages = m.state.get(cid, {})
    keys = [k for k in stages if k == "validated" or (k.startswith("validated:") and k.split(":")[1].isdigit())]
    if not keys:
        return False
    rev = max(_rev_of(k) for k in keys)
    gates = [rejudge(serial.gate_from(d)) for d in stages.get(rev_key("gates", rev), [])]
    return all(g.passed for g in gates if g.gate in BLOCKING_GATES)


def _gates_pass(stages: dict) -> tuple[bool, int]:
    """(latest gate results pass under the current rules, their revision)."""
    keys = [k for k in stages if k == "gates" or (k.startswith("gates:") and k.split(":")[1].isdigit())]
    if not keys:
        return False, 0
    rev = max(_rev_of(k) for k in keys)
    gates = [rejudge(serial.gate_from(d)) for d in stages[rev_key("gates", rev)]]
    return all(g.passed for g in gates if g.gate in BLOCKING_GATES), rev


def _harbor_ok(matrix: dict | None) -> bool:
    return bool(matrix and matrix["nop"] and all(r == 0.0 for r in matrix["nop"])
                and matrix["oracle"] and all(r == 1.0 for r in matrix["oracle"]))


def funnel_from_state(m: "Manifest", shipped: int) -> dict[str, int]:
    """How many candidates reached each stage, read from the persisted run record (so the numbers are the
    same however many times the run was interrupted and resumed). Later stages are judged at the latest
    bundle revision under the current rules, so each count is a subset of the one before."""
    run = m.state.get(RUN, {})
    chosen = {card for key, cards in run.items() if key == "selection" or key.startswith("selection:")
              for card in cards}
    candidates = {c: s for c, s in m.state.items() if c != RUN}
    selected = {c: s for c, s in candidates.items() if (s.get("card") or {}).get("card_id") in chosen}
    gated = {c: rev for c, s in selected.items() for ok, rev in [_gates_pass(s)] if ok}
    return {
        "seeds": len(run.get("seeds", [])),
        "novel": sum("card" in s for s in candidates.values()),
        "selected": len(selected),
        "spec": sum("spec" in s for s in selected.values()),
        "consensus_agreed": sum((s.get("consensus") or {}).get("status") == "agreed" for s in selected.values()),
        "gates_passed": len(gated),
        "harbor_validated": sum(_harbor_ok(selected[c].get(rev_key("harbor", rev))) for c, rev in gated.items()),
        "quality_passed": sum(still_valid(m, c) for c in selected),
        "shipped": shipped,
    }


class StageError(RuntimeError):
    def __init__(self, stage: str, error: Exception):
        super().__init__(f"{stage}: {error}")
        self.stage = stage


@dataclass
class RunSummary:
    status: str
    shipped: list[str] = field(default_factory=list)
    dropped: dict[str, str] = field(default_factory=dict)
    funnel: dict[str, int] = field(default_factory=dict)
    cost: dict[str, float] = field(default_factory=dict)
    run_dir: str = ""


def _step(m: Manifest, candidate: str, stage: str, compute: Callable, to=lambda x: x, back=lambda x: x):
    if m.done(candidate, stage):
        return back(m.get(candidate, stage))
    try:
        value = compute()
    except BudgetExceeded:
        raise
    except LLMOutputError as exc:
        raise StageError(stage, exc) from exc
    m.record(candidate, stage, to(value))
    return value


def _drop(m: Manifest, dropped: dict, candidate: str, reason: str) -> None:
    dropped[candidate] = reason
    m.record(candidate, "dropped", reason)


def _process(factory, m: Manifest, seed, card, p2p: list[str], dropped: dict, gate_repairs: int):
    cid = seed.seed_id
    spec = _step(m, cid, "spec", lambda: factory.spec(card, seed), serial.spec_to, serial.spec_from)
    impl = _step(m, cid, "author:implementer", lambda: factory.author("implementer", spec), serial.role_to, serial.role_from)
    tests = _step(m, cid, "author:test_author", lambda: factory.author("test_author", spec), serial.role_to, serial.role_from)
    cons = _step(m, cid, "consensus", lambda: factory.consensus(spec, impl, tests), serial.consensus_to, serial.consensus_from)
    if cons.status != "agreed":
        return _drop(m, dropped, cid, f"consensus: {cons.reason or 'no agreement'}")

    bundle = TaskBundle(
        slug=cons.spec.slug, card=card, spec=cons.spec, solution_patch=cons.solution_patch,
        test_files=cons.test_files, f2p=cons.f2p, p2p=p2p,
        metadata={"seed_issue": seed.url or seed.seed_id, "consensus_rounds": cons.rounds,
                  "consensus_rulings": len(cons.rulings)},
    )
    gates = _step(m, cid, "gates", lambda: factory.gates(bundle), lambda gs: [serial.gate_to(g) for g in gs],
                  lambda ds: [serial.gate_from(d) for d in ds])
    gates = [rejudge(g) for g in gates]
    rev = 0
    for attempt in range(gate_repairs):
        failures = [g for g in gates if g.gate in BLOCKING_GATES and not g.passed]
        if not failures:
            break
        repaired = _step(m, cid, f"repair:{attempt + 1}", lambda: factory.repair_tests(bundle, failures),
                         lambda b: serial.bundle_to(b) if b else None, lambda d: serial.bundle_from(d) if d else None)
        if repaired is None:
            break
        bundle, rev = repaired, attempt + 1
        gates = _step(m, cid, f"gates:{attempt + 1}", lambda: factory.gates(bundle),
                      lambda gs: [serial.gate_to(g) for g in gs], lambda ds: [serial.gate_from(d) for d in ds])
        gates = [rejudge(g) for g in gates]
    failed = [g.gate for g in gates if g.gate in BLOCKING_GATES and not g.passed]
    if failed:
        return _drop(m, dropped, cid, f"gates: {', '.join(failed)} failed")
    bundle.metadata["gates"] = {g.gate: {"passed": g.passed, "score": g.score} for g in gates}
    bundle.metadata["mutation_equivalent"] = next(
        (int(g.details.get("equivalent", 0)) for g in gates if g.gate == "mutation"), 0)

    # stages after the gates are named per bundle revision, so a repaired bundle is packaged and validated
    # afresh while the earlier revision's records stay in the run history
    task_dir = _step(m, cid, rev_key("package", rev), lambda: str(factory.package(bundle)))
    matrix = _step(m, cid, rev_key("harbor", rev), lambda: factory.harbor_matrix(task_dir))
    if not (matrix["nop"] and all(r == 0.0 for r in matrix["nop"]) and matrix["oracle"]
            and all(r == 1.0 for r in matrix["oracle"])):
        return _drop(m, dropped, cid, f"harbor: nop={matrix['nop']} oracle={matrix['oracle']}")
    quality = _step(m, cid, rev_key("quality", rev), lambda: factory.quality(task_dir, bundle),
                    lambda gs: [serial.gate_to(g) for g in gs], lambda ds: [serial.gate_from(d) for d in ds])
    bad = [g.gate for g in quality if g.gate in BLOCKING_QUALITY and not g.passed]
    if bad:
        return _drop(m, dropped, cid, f"quality: {', '.join(bad)} failed")
    m.record(cid, rev_key("validated", rev), {"slug": bundle.slug, "task_dir": task_dir, "bundle": serial.bundle_to(bundle),
                                "score": next((g.score or 0 for g in gates if g.gate == "mutation"), 0)})


def generate(factory, run_dir: Path, n_candidates: int = 8, n_ship: int = 5, workers: int = 1,
             gate_repairs: int = 2) -> RunSummary:
    m = Manifest(run_dir)
    dropped: dict[str, str] = {c: s["dropped"] for c, s in m.state.items() if "dropped" in s}
    status = "complete"
    try:
        p2p = _step(m, RUN, "baseline", factory.baseline_p2p)
        if hasattr(factory, "set_p2p"):
            factory.set_p2p(p2p)  # also needed when the baseline came from a resumed run
        seeds = _step(m, RUN, "seeds", factory.seeds, lambda ss: [serial.seed_to(s) for s in ss],
                      lambda ds: [serial.seed_from(d) for d in ds])
        cards = []
        for seed in seeds:
            if seed.seed_id in dropped and not m.done(seed.seed_id, "card"):
                continue
            try:
                verdict = _step(m, seed.seed_id, "novelty", lambda s=seed: factory.novelty(s),
                                serial.verdict_to, serial.verdict_from)
                if not verdict.novel:
                    _drop(m, dropped, seed.seed_id, "novelty: " + "; ".join(verdict.reasons))
                    continue
                cards.append((seed, _step(m, seed.seed_id, "card", lambda s=seed: factory.card(s),
                                          serial.card_to, serial.card_from)))
            except StageError as exc:
                _drop(m, dropped, seed.seed_id, str(exc))
        all_cards = [c for _, c in cards]
        chosen = list(_step(m, RUN, "selection",
                            lambda: [c.card_id for c in select_diverse(all_cards, n_candidates)]))
        batch = [(s, c) for s, c in cards if c.card_id in chosen]

        def work(pair):
            seed, card = pair
            if seed.seed_id in dropped or still_valid(m, seed.seed_id):
                return
            try:
                _process(factory, m, seed, card, p2p, dropped, gate_repairs)
            except StageError as exc:
                _drop(m, dropped, seed.seed_id, str(exc))
            except BudgetExceeded:
                raise
            except Exception as exc:  # one broken candidate (sandbox, Harbor, git) must not stop the factory
                _drop(m, dropped, seed.seed_id, f"error: {type(exc).__name__}: {str(exc)[:300]}")

        def run_batch(pairs):
            if workers <= 1:
                for pair in pairs:
                    work(pair)
            else:
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    for future in [pool.submit(work, pair) for pair in pairs]:
                        future.result()

        # Top-up: while fewer than n_ship candidates are validated, select replacements from the unused
        # cards (continuing the max-min diversity selection) until the target is met or the cards run out.
        round_no = 1
        while batch:
            run_batch(batch)
            validated_now = sum(1 for s, _ in cards if s.seed_id not in dropped and still_valid(m, s.seed_id))
            spare = [c for c in all_cards if c.card_id not in chosen]
            need = n_ship - validated_now
            if need <= 0 or not spare:
                break
            round_no += 1
            already = [c for c in all_cards if c.card_id in chosen]
            extra = _step(m, RUN, f"selection:{round_no}",
                          lambda: [c.card_id for c in select_diverse(spare, need, already=already)])
            chosen += extra
            batch = [(s, c) for s, c in cards if c.card_id in extra]
    except BudgetExceeded:
        status = "budget_stop"

    validated = [(c, latest_stage(m.state[c], "validated")) for c in m.state
                 if c != RUN and c not in dropped and still_valid(m, c)]
    bundles = {v["slug"]: serial.bundle_from(v["bundle"]) for _, v in validated}
    if len(bundles) > 1:
        matrix = factory.diversity(list(bundles.values()))
        by_slug = {v["slug"]: c for c, v in validated}
        scores = {v["slug"]: v.get("score", 0) for _, v in validated}
        for a, b in matrix.too_similar:
            if by_slug.get(a) in dropped or by_slug.get(b) in dropped:
                continue
            loser = b if scores.get(a, 0) >= scores.get(b, 0) else a
            winner = a if loser == b else b
            _drop(m, dropped, by_slug[loser], f"diversity: too similar to {winner}")
        m.record(RUN, "diversity", {"pairs": {f"{x}|{y}": v for (x, y), v in matrix.pairs.items()},
                                     "too_similar": matrix.too_similar, "summary": matrix.summary()})
    survivors = sorted(((c, v) for c, v in validated if c not in dropped), key=lambda cv: -cv[1].get("score", 0))
    shipped = []
    for candidate, record in survivors[:n_ship]:
        factory.ship(record["task_dir"], record["slug"], serial.bundle_from(record["bundle"]))
        shipped.append(record["slug"])
    summary = RunSummary(status, shipped, dropped, funnel_from_state(m, len(shipped)), factory.cost(), str(run_dir))
    (Path(run_dir) / "summary.json").write_text(json.dumps(asdict(summary), indent=2), encoding="utf-8")
    return summary
