# Findings: model strengths and weaknesses

Two full factory runs on click 8.5.1 are recorded in this repository, and everything below is read from their
records (`runs/<id>/state.json`, `runs/<id>/manifest.jsonl`) and cost ledgers:

- **`runs/clean`**: the submitted run. Unattended, with an empty LLM cache, on commit `fc57703` (later commits add the zod support, which leaves
  click's packages and prompts byte-identical, and fix the upstream-main check; `docs/technical.md` §8).
  40 seeds → 8 candidates → 7 validated → 5 shipped (`tasks/`).
- **`runs/main`**: the earlier run, during which several factory fixes were made (`docs/technical.md`).
  It shipped five other tasks (`tasks-main/`).

Two model families worked against each other: **Claude Opus 5.5** (Anthropic API) wrote the specifications
and the reference implementations, and judged; **GPT-6.2 Sol** (`gpt-6.2-sol`, Azure OpenAI) wrote the hidden
tests, the plausible-but-wrong variants and the example-only cheats. Both also attempted every finished task
as solvers. A pattern that shows up in both runs is called out as such.

## As solvers: the tasks are easy for frontier agents

In the clean run both agents (Harbor `terminus-2`, one attempt each, instruction only) solved all seven
validated tasks, the five shipped and the two spares, with reward 1.0. Every task is therefore labelled `easy`.
The main run gave the same result on its five shipped tasks.

In the main run, one candidate both solvers failed (`issue-2679`, reward 0.0 each) was not hard but
**unfair**: its specification required a new key in `to_info_dict()` that click's existing tests assert is
absent. Both failures were judged `test_overspecified` independently and the candidate was dropped, so the
solver panel also works as a fairness check. In the clean run the same issue produced a different, fair
specification (`number-range-show-range`), which shipped.

## As test author: GPT anchors on the instruction's examples, and fixes it when told

An example-only cheat (GPT asked to hard-code just the instruction's examples) runs against each test suite.
The reward is the share of feature tests passed, so the cheat's share is what it would earn. The gate
requires at most half.

Clean run, all seven candidates that reached the attacks:

| Task | First suite: cheat passed | After repair |
|---|---|---|
| short-option-separate-value (spare) | 27 of 27 (1.00) | 34 of 49 (0.69), then 25 of 60 (0.42) |
| duration-param-type | 57 of 67 (0.85) | 65 of 142 (0.46) |
| number-range-show-range | 26 of 33 (0.79) | 15 of 43 (0.35) |
| command-error-handlers (spare) | 32 of 48 (0.67) | 22 of 48 (0.46) |
| wrap-preserved-newline-blocks | 2 of 16 (0.12) | 1 of 15 (0.07), repaired for a surviving variant |
| dynamic-choice-callable | 3 of 26 (0.12) | not needed |
| context-to-normalized-args | 0 of 25 (0.00) | not needed |

Main run, the five shipped tasks: first suites let the cheat pass 0.88, 0.73, 0.69, 0.14 and 0.03 of the
feature tests; the three that needed it fell to 0.45, 0.19 and 0.40 after one repair.

**Pattern in both runs.** In about half of the candidates (4 of 7 in the clean run, 3 of 5 shipped in the
main run) GPT's first suite mostly re-tested the instruction's own examples. Given the exact count as
feedback, it added tests derived from the requirements (67 to 142 tests on `duration-param-type`), and every
repaired suite went back through consensus with the reference and agreed. One candidate needed two repair
rounds. The cheat's share is a reward cap, not a pass/fail: the repaired `short-option-separate-value` suite
still lets the cheat earn 0.42.

Other test-author results: the arbiter ruled `test_wrong` once in each run (clean: one parametrised case of
`wrap-preserved-newline-blocks` computed the second-column width wrongly; main:
`per-param-envvar-list-splitter`), and the re-authored tests agreed. Mechanical mutation kill rates of the
shipped suites were 0.95 to 1.0 in the clean run (0.89 to 1.0 over all seven) and 0.86 to 1.0 in the main run.

## As reference implementer: Claude is usually right, and the cross-check catches it when not

- Clean run: every reference whose specification was satisfiable agreed with GPT's blind tests without being
  rewritten (seven of seven; one needed the tests fixed first). The eighth specification was not satisfiable
  (see the specification-author section).
- Main run: six of seven references agreed at the first attempt. On `issue-928` (lazy `click.Choice`
  choices) GPT's strengthened tests exposed a real reference bug: a value that is both callable and iterable
  must stay static. The first version of the repair step discarded that test; repairs now go back through
  consensus, and in the clean run the same feature shipped (`dynamic-choice-callable`) with all tests passing.

## As adversary: GPT's plausible-but-wrong variants

GPT writes three plausible-but-wrong implementations per candidate. Clean run: 21 valid variants over seven
candidates, of which the first test suites caught 19. The two survivors were subtle:
`command-error-handlers` reused a caller's dict after validating it (aliasing), and
`wrap-preserved-newline-blocks` counted ANSI escape bytes when checking whether a line fits. Both suites were
repaired and then caught 3 of 3. Main run: 20 of 21 caught in the first round; the survivor (`issue-928`,
which restored `ctx.params` only when the choices provider succeeded) led to that candidate being dropped.

## As specification author: Claude grounds well, with one recurring error

**Pattern in both runs.** One specification per run required a new key in `to_info_dict()`, which click's
existing tests compare as exact dictionaries:

- Main run, `issue-2679`: the second reference stayed green and the hidden tests did not check the
  conflicting requirement, so consensus and the attacks could not see it. Only the solver panel, whose agents
  followed the instruction literally, exposed it.
- Clean run, `llm-5` (`envvar_separator`): requirement R6 asks for the key. The reference broke six existing
  `test_info_dict.py` tests in every round, and the factory dropped the candidate after three rounds.

The factory never ships such a task, but it handles the second case crudely: any regression is ruled
`impl_wrong` without asking the arbiter, so a specification that forces a regression costs three
implementation rounds and is blamed on the implementer. Sending a repeated regression to the arbiter, which
can rule `spec_ambiguous` and have the specification rewritten, would keep the candidate.

In the main run two specifications were also rejected by the leaked-code check because their examples
contained a user-side `async def` command; that check was too strict and was fixed (decorated functions count
as usage).

## Cost

Measured from each run's ledger at published prices. Clean run: Anthropic $12.24, Azure $3.30, total $15.54,
$3.11 per shipped task. Main run: Anthropic $14.37, Azure $3.41, total $17.78. GPT-6.2 Sol is priced at
Microsoft's published Global Standard rates; see `src/crosscheck/llm/pricing.py`.

## Smaller solver: the tasks do not separate models yet

`crosscheck solve` runs extra solver models once on each shipped task (instruction only, same Harbor
`terminus-2` agent, failures judged for fairness) and keeps its own cost ledger.

- **Submitted tasks** (`experiments/solvers-clean/`, $0.10): Claude Haiku 5.5, Anthropic's smallest model,
  scored 1.0 on four tasks and **0.96 on `context-to-normalized-args`** (24 of 25 feature tests). The judge
  ruled the failure `solver_wrong`: the instruction defines the canonical name as the first option whose
  prefix is two characters long, and Haiku hard-coded a literal `--` instead, so `++zulu` was missed. Both
  frontier solvers applied the general rule.
- **Main-run tasks** (`experiments/solvers/`): Haiku solved all five, reward 1.0 each. Sonnet 5.5 was also
  requested but every trial was refused by the API (the key has no access to that model), so it has no
  result.

This is the clearest weakness of the current tasks: with ~700-930-word instructions that state every rule,
each normative example and the exact interface, the features are well within reach of small models. The one
miss shows where separation can come from (a general rule that a small model narrows to its example), but
as a benchmark the tasks barely discriminate between today's models.
