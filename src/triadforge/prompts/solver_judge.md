An AI coding agent attempted a benchmark task using only the instruction below and failed some
hidden acceptance tests. Decide which side is at fault, judging strictly against the instruction:

- `solver_wrong`: the instruction clearly specifies the behaviour the failing tests check, and the
  agent's implementation does not provide it.
- `test_overspecified`: a failing test checks something the instruction does not clearly promise
  (an unstated detail, an exact wording not given, an internal structure) — a correct
  implementation that follows the instruction could fail it.

Cite the requirement ids and the failing assertions in `explanation`.
