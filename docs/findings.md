# Findings: model strengths and weaknesses

Everything below comes from the main run's record (`runs/main/state.json`, `runs/main/manifest.jsonl`) and
its cost ledger. Two model families worked against each other: **Claude Opus 5.5** (Anthropic API) wrote the
specifications and the reference implementations, and judged; **GPT-6.2 Sol** (`gpt-6.2-sol`, Azure OpenAI)
wrote the hidden tests, the plausible-but-wrong variants and the example-only cheats. Both also attempted
every finished task as solvers. Seven candidates reached the blind-authoring stage; five shipped.

## As solvers: the shipped tasks are easy for frontier agents

| Task | Claude Opus 5.5 | GPT-6.2 Sol |
|---|---|---|
| context-normalized-args | 1.0 | 1.0 |
| duration-param-type | 1.0 | 1.0 |
| long-option-abbreviations | 1.0 | 1.0 |
| per-param-envvar-list-splitter | 1.0 | 1.0 |
| styled-exception-messages | 1.0 | 1.0 |

Both agents (Harbor `terminus-2`, one attempt each, instruction only) solved all five tasks, so every shipped
task is labelled `easy` for frontier models. The one candidate both failed (`issue-2679`, reward 0.0 each)
was not hard but **unfair**: its specification required a new key in `to_info_dict()` that click's existing
tests assert is absent. Both solvers' failures were judged `test_overspecified` independently, and the
candidate was dropped. The solver panel therefore worked as a fairness check, not only as a difficulty label.

## As test author: GPT anchors on the instruction's examples, and fixes it when told

An example-only cheat (GPT asked to hard-code just the instruction's examples) was run against each test
suite. The reward is the share of feature tests passed, so the cheat's share is what it would earn.

| Task | First suite: cheat passed | After one repair round |
|---|---|---|
| duration-param-type | 57 of 65 (0.88) | 56 of 125 (0.45) |
| long-option-abbreviations | 32 of 44 (0.73) | 11 of 57 (0.19) |
| per-param-envvar-list-splitter | 27 of 39 (0.69) | 19 of 47 (0.40) |
| context-normalized-args | 1 of 32 (0.03) | not needed |
| styled-exception-messages | 4 of 29 (0.14) | not needed |

Weakness: in three of five tasks the first suite mostly re-tested the instruction's own examples. Strength:
given the exact count as feedback, GPT added tests derived from the requirements (65 to 125 tests on one task)
and every repaired suite still passed consensus with the reference in one round.

Other test-author results: on one of seven candidates (`per-param-envvar-list-splitter`) the arbiter ruled
`test_wrong` — two test defects, with the implementation following the spec — and the re-authored tests
agreed. Mechanical mutation kill rates of the shipped suites were 0.86 to 1.0.

## As reference implementer: Claude is usually right, and the cross-check catches it when not

- Six of seven references agreed with GPT's blind tests at the first attempt (consensus round 1).
- On `issue-2679` the reference broke two existing click tests; the arbiter ruled `impl_wrong` and the second
  attempt passed — though the candidate was later dropped as unfair (above).
- On `issue-928` (lazy `click.Choice` choices), GPT's strengthened tests exposed a real reference bug: the
  spec says a value that is both callable and iterable is static, and the reference treated it as dynamic.
  The first version of the repair step discarded that test; repairs now go back through consensus.

## As adversary: GPT's plausible-but-wrong variants

GPT wrote three plausible-but-wrong implementations per candidate. In the first attack round (21 valid
variants over seven candidates) the hidden tests caught 20; the repaired suites later caught 9 of 9. The
survivor (`issue-928`) restored `ctx.params` only when the choices provider succeeded — the exception path
was untested — and the candidate was dropped.

## As specification author: Claude grounds well, with two kinds of error

- One of seven specifications (`issue-2679`) required behaviour that contradicts click's existing tests. The
  arbiter sent the first reference back for breaking those tests; the second stayed green and passed the
  hidden tests, which did not check the conflicting requirement, so consensus and the attacks could not see
  the conflict. Only the solver panel, whose agents followed the instruction literally, exposed it.
- Two specifications were rejected by the factory's leaked-code check because their examples contained a
  user-side `async def` command; that check was too strict and was fixed (decorated functions count as usage).

## Cost

Measured from the ledger at published prices: Anthropic $14.37 (specs, judges, arbiter, implementer, solver,
and the retired `harbor check`), Azure $3.41 (test author, solver, semantic variants, cheats). GPT-6.2 Sol is
priced at Microsoft's published Global Standard rates; see `src/crosscheck/llm/pricing.py`.

## Smaller solver: the tasks do not separate models yet

`crosscheck solve` ran Claude Haiku 5.5, Anthropic's smallest model, once on each shipped task (instruction
only, same Harbor `terminus-2` agent; `experiments/solvers/solver-experiment.json`). **It solved all five**,
reward 1.0 each. Sonnet 5.5 was also requested but every trial was refused by the API (the key has no access
to that model), so it has no result.

This is the clearest weakness of the current tasks: with ~700-930-word instructions that state every rule,
each normative example and the exact interface, the features are well within reach of small models. The
tasks are valid and fair, but as a benchmark they do not discriminate between today's models.
