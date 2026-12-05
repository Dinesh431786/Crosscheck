# CrossCheck — a consensus coding-task factory

**Innodata AI Hackathon 2026 · Track 1: Coding Task Factory** · **Demo video (2:16):
https://youtu.be/M1o8_7s-iOg**

CrossCheck turns a real repository at a real release into **validated feature-development tasks for
evaluating AI coding agents**, packaged for [Harbor](https://www.harborframework.com/) 0.25. It is a
factory, not a set of hand-made tasks: point it at a repository profile and it harvests real feature
requests, plans a deliberately diverse set, writes each task three ways **blind**, and ships a task only
when the three agree and survive attacks on its tests.

> **Core idea.** A task is a triad — the instruction, the hidden tests, and the reference code. CrossCheck
> has Claude write the reference implementation and GPT write the tests, in separate sandboxes, from the
> instruction alone. If two different model families independently agree, the instruction is
> unambiguous and the tests are fair. Then it tries to break the tests.

Target repository: **pallets/click 8.5.1** (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, BSD-3-Clause). The
same pipeline also runs on **colinhacks/zod v4.5.4** (TypeScript, vitest) through a second profile and a
vitest adapter (`profiles/zod.yaml`, `docs/technical.md` §9).

## Results

<!-- RESULTS:START -->
**Run `clean`** (`runs/clean`, status `complete`): 40 seeds → 15 novel → 8 selected → 7 agreed → 7 passed the attacks → 7 Harbor-validated → 7 passed the solver panel → 5 shipped. Funnel stages are counted from the run record under the current gate rules.
API cost $15.54 (Anthropic $12.24, Azure $3.30), $3.11 per shipped task including dropped candidates.

| Task | Source | Category | Feature tests | Mutant kill | Wrong variants caught | nop ×3 | oracle ×3 | Solvers | Difficulty |
|---|---|---|---|---|---|---|---|---|---|
| [`click-context-to-normalized-args`](tasks/click-context-to-normalized-args) | [issue #1279](https://github.com/pallets/click/issues/1279) | introspection | 25 | 98% | 3/3 | 0.0 0.0 0.0 | 1.0 1.0 1.0 | Claude 1.0 · GPT 1.0 | easy |
| [`click-duration-param-type`](tasks/click-duration-param-type) | model idea | param type | 142 | 95% | 3/3 | 0.0 0.0 0.0 | 1.0 1.0 1.0 | Claude 1.0 · GPT 1.0 | easy |
| [`click-dynamic-choice-callable`](tasks/click-dynamic-choice-callable) | [issue #928](https://github.com/pallets/click/issues/928) | param type | 26 | 100% | 3/3 | 0.0 0.0 0.0 | 1.0 1.0 1.0 | Claude 1.0 · GPT 1.0 | easy |
| [`click-number-range-show-range`](tasks/click-number-range-show-range) | [issue #2679](https://github.com/pallets/click/issues/2679) | help output | 43 | 100% | 3/3 | 0.0 0.0 0.0 | 1.0 1.0 1.0 | Claude 1.0 · GPT 1.0 | easy |
| [`click-wrap-preserved-newline-blocks`](tasks/click-wrap-preserved-newline-blocks) | [issue #3016](https://github.com/pallets/click/issues/3016) | help output | 15 | 96% | 3/3 | 0.0 0.0 0.0 | 1.0 1.0 1.0 | Claude 1.0 · GPT 1.0 | easy |

Variation, measured on the reference patches over 10 task pairs: mean changed-function distance 0.99; mean specification distance 0.79; 2 pairs share a category.

Dropped (every reason is recorded in `runs/clean/summary.json`):

- 25 seeds rejected by the novelty and scope judge (already in click 8.5.1, not a feature request, or out of scope)
- `llm-5`: consensus: no agreement after 3 rounds

Passed every check but not shipped (the run's target of 5 tasks was reached; ranked by score): `command-error-handlers`, `short-option-separate-value`.

Full evidence: `reports/factory-report.html` and `tasks/<task>/dossier/`.
<!-- RESULTS:END -->

### Second repository: zod

The same pipeline, pointed at colinhacks/zod through `profiles/zod.yaml`, shipped one task that passed every check.
Most zod candidates were stopped by a temporary suspension of the Claude model on the API account during the run
(HTTP 403 `model_access_suspended`, 2026-12-03 until 18:18 UTC), not by a quality gate; the run resumes from
`runs/zod`.

<!-- ZOD:START -->
**Run `zod`** (`runs/zod`, status `complete`): 107 seeds → 28 novel → 28 selected → 2 agreed → 1 passed the attacks → 1 Harbor-validated → 1 passed the solver panel → 1 shipped. Funnel stages are counted from the run record under the current gate rules.
API cost $14.30 (Anthropic $12.58, Azure $1.72), $14.30 per shipped task including dropped candidates.

| Task | Source | Category | Feature tests | Mutant kill | Wrong variants caught | nop ×3 | oracle ×3 | Solvers | Difficulty |
|---|---|---|---|---|---|---|---|---|---|
| [`zod-object-nullable-fields`](tasks-zod/zod-object-nullable-fields) | [issue #2893](https://github.com/colinhacks/zod/issues/2893) | schema method | 38 | 100% | 3/3 | 0.0 0.0 0.0 | 1.0 1.0 1.0 | Claude 1.0 · GPT 1.0 | easy |

Dropped (every reason is recorded in `runs/zod/summary.json`):

- 79 seeds rejected by the novelty and scope judge (already in zod v4.5.4, not a feature request, or out of scope)
- 27 stopped by an API error, not by a quality gate (PermissionDeniedError: Error code: 403: model: "claude-opus-5-5" is suspended for this organization until 2026-12-03T18:18:04Z. The suspension is temporary.): `issue-3824`, `issue-3884`, `issue-475`, `issue-6036`, `issue-6219`, `issue-6591`, `issue-6615`, `issue-6616`, `issue-6623`, `issue-6628`, `issue-6635`, `issue-6644`, `issue-6673`, `issue-6681`, `issue-6693`, `issue-6695`, `issue-6718`, `issue-6720`, `issue-6721`, `issue-6722`, `issue-6778`, `llm-1`, `llm-2`, `llm-3`, `llm-4`, `llm-5`, `llm-6`

Full evidence: `reports/zod-report.html` and `tasks-zod/<task>/dossier/`.
<!-- ZOD:END -->

## How it works

```
real open issues ──┐
(no linked PR)     ├─► novelty & scope judge ─► feature cards ─► max-diversity selection
LLM proposals ─────┘   (+ symbol checks on       (category ×          (behaviour space)
                        8.5.1 and upstream main)   modules × interactions)
                                    │
                                    ▼
                         spec author (Claude, full source)
                          ┌─────────┴──────────┐
            blind implementer (Claude)   blind test author (GPT)     ← separate Harbor sandboxes,
                          └─────────┬──────────┘                       spec only
                                    ▼
             consensus: tests fail on base, pass on implementation, 2,434 regressions green
             (disagreement → arbiter: spec_ambiguous | test_wrong | impl_wrong)
                                    ▼
   attacks: mechanical mutants (+ full-suite pass) · GPT plausible-but-wrong variants ·
            example-only cheater · leakage check          (weak tests → test author repairs)
                                    ▼
   Harbor package ─► nop ×3 = 0.0, oracle ×3 = 1.0 ─► harbor lint · solver panel (unfair-test judge)
                                    ▼
                measured diversity on real patches ─► ship + evidence dossier
```

## Working implementation

Requirements: Linux with Docker, Python 3.12 and [uv](https://docs.astral.sh/uv/). Harbor 0.25 is a
dependency of the package. Validation and reports need no API keys. Live generation needs an Anthropic API
key and an Azure OpenAI deployment (endpoint, key and deployment name in `.env`); the model for each role is
set in `profiles/models.yaml`.

```bash
uv sync
uv run crosscheck validate tasks/       # re-check every shipped task — no API keys needed
uv run crosscheck report                # rebuild dossiers + reports/factory-report.html — no API keys
cp .env.example .env                    # ANTHROPIC_API_KEY, AZURE_OPENAI_* for live generation
uv run crosscheck generate --n 8 --ship 5 --run-id mine --cache .work/cache-mine --ship-dir tasks-mine
                                        # empty cache: every model call is live; resumable
uv run crosscheck baseline              # S0 only: click's suite must pass 100%, 3 runs

# another repository: a profile, an issue snapshot, the same commands
uv run crosscheck seeds --repo colinhacks/zod --out seeds/zod-issues.json
uv run crosscheck generate --profile profiles/zod.yaml --seeds seeds/zod-issues.json --run-id zod \
  --n 4 --ship 2 --workdir .work-zod --cache .work-zod/cache-llm --ship-dir tasks-zod
uv run crosscheck validate tasks-zod/ --profile profiles/zod.yaml
```

Or in a container (the project is mounted at the same path inside and outside, because Harbor starts
task containers through the host Docker daemon):

```bash
docker build -t crosscheck .
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v "$PWD:$PWD" -w "$PWD" crosscheck validate tasks/
```

Every stage result is persisted in `runs/<id>/state.json`, so an interrupted run resumes where it stopped.

**Reproduced from scratch.** The shipped tasks come from one unattended overnight run (commit `fc57703`) with
an empty LLM cache (`runs/clean/`): generate, then key-free validation ×3, then the organisers' exact
commands, with no manual step in between. Both checks were re-run on the committed `tasks/` folder after it
was renamed from the run's `tasks-clean/` (`evidence/validate-output.txt`, `evidence/organiser-commands/`):
5/5 valid, 10/10 as expected. Two earlier runs are kept as further evidence: `runs/main/` shipped five other
tasks for $17.78 (`tasks-main/`, re-validated on the hardened grader in `validation-main/` and
`evidence/main-organiser-commands/`), and `runs/e2e/` shipped one task from 60 live model calls for $2.75
(`tasks-e2e/`). The full test suite, the live API tests and the factory container were also run on the final
code (`evidence/test-runs/`).
Every direct LLM call is recorded in `cache/llm/` and every run's costs in a ledger with a hard stop of
$300 per provider.

## Accuracy & validation

Each shipped task in `tasks/` passed all of these, and its evidence is in `tasks/<task>/dossier/`:

| Check | What it proves |
|---|---|
| Baseline 100% (3 runs) | the task starts from a real commit where all 2,434 existing tests pass |
| Blind consensus | tests written from the spec alone pass on an implementation written from the spec alone |
| Fail-to-pass on base | every feature test fails on the unmodified repository (nop → 0.0) |
| Regression protection | all existing tests stay green; they are restored from a read-only pristine copy before grading, so an agent cannot delete or skip them |
| Hardened grading | pytest runs with `python -P`, plugin autoload off, the repository's pristine pytest config and `--confcutdir` at the restored tests, with empty site hooks in the verifier, so a `pytest.py`, outcome plugin, `conftest.py`, `pytest.ini`, `sitecustomize.py` or plugin package that an agent plants in the repository is never loaded (six attack tests, `evidence/attacks/`). The agent's own code under test still runs in the grader, as in any unit-test grading. |
| Mechanical mutation | deliberately broken versions of the reference's new lines are caught (≥ 80%, equivalent mutants excluded) |
| Semantic mutants | GPT-written plausible-but-wrong implementations are all caught |
| Overfit probe | an implementation that hard-codes only the instruction's examples fails at least half of the feature tests, so it can earn at most half the reward |
| Leakage | the instruction does not contain the solution's code |
| Harbor nop/oracle ×3 | the organisers' exact commands give 0.0 and 1.0 on every attempt |
| `harbor lint` | Harbor's own static checks on the package (default rules, including the separate verifier) |
| Solver panel | two agents attempt the task from the instruction alone; failures are judged for unfair tests |

`crosscheck validate tasks/` re-runs the deterministic part (nop/oracle ×3, mutation, leakage, lint)
with no LLM calls. Golden-fixture evidence: `evidence/golden/` (nop 0.0 · oracle 1.0 · broken patch 0.0).

## Meaningful variation

Variation is planned and **measured**, not asserted. Each candidate becomes a feature card (category ×
modules touched × existing features it interacts with); selection maximises the minimum distance between
cards. After implementation, the report measures overlap of the **functions actually changed** and of the
specification text for every pair, and drops one of any same-category pair that changes mostly the same
functions.

## Originality & engineering

- **Blind cross-family triad** with an arbiter whose rulings (`spec_ambiguous`, `test_wrong`, `impl_wrong`)
  are logged — ambiguity becomes evidence that the instruction was sharpened.
- **Attacks on the tests themselves** (mechanical + semantic mutants, example-only cheater), with automatic
  test repair before a candidate is dropped. Repaired tests go back through consensus, so a stronger test
  that exposes a bug in the reference gets the reference fixed rather than the test thrown away.
- **Delivers its target**: when candidates drop, the factory tops up from unused feature ideas, continuing
  the diversity selection.
- **Grounded realism**: seeds are real open click issues with no linked pull request (74 open, 40 dropped
  for an existing PR), plus model proposals, judged new at 8.5.1. The check that a proposed name is not on upstream
  `main` did not run in these runs (a path bug, fixed in `src/crosscheck/repo.py`); re-run afterwards, none of
  the 100 names proposed by candidates that passed the screen is on main (`evidence/novelty-main-check.txt`). Of the five
  shipped tasks, four come from real issues and one from a model idea (Source column above).
- **Hardened packages**: the real base commit as `HEAD` with no other history (shallow fetch), non-root
  agent, separate no-network verifier image with exactly pinned test dependencies, pristine regression
  tests and pytest config, a grader that does not load files an agent plants, time-limited test runs,
  content-hashed images.
- **Repeatable**: resumable stage manifest, recorded LLM calls, key-free validation, a factory container.
- **Reusable across repositories and languages**: repository settings live in a profile and the test runner
  sits behind an adapter (`src/crosscheck/adapters/`). A second profile, `profiles/zod.yaml` (zod v4.5.4,
  TypeScript, vitest), runs on the same pipeline: on Docker and Harbor its golden task scores nop 0.0 and
  oracle 1.0, its 7,847 tests are stable over five runs under the task limits, and planted configs, setup
  files, `node_modules` and test edits cannot forge a score (two of them forge 6/6 hidden tests on a naive
  grader; `evidence/attacks/`). Click's packages and prompts are pinned byte for byte, so the generalisation
  changed nothing for click. How zod is graded: `docs/technical.md` §9.

## Practical impact

Coding-agent builders need fresh, uncontaminated, *verified* tasks — for evaluation and for RL training.
Real feature work (not bug fixes) on a widely used library, validated against its whole existing suite,
is exactly what is hard to produce by hand. The solver panel labels each task's difficulty: all five are
easy for both frontier models, and Claude Haiku 5.5 scored 1.0 on four and 0.96 on one (a general rule it
narrowed to the instruction's example; `docs/findings.md`). The tasks are valid and fair but barely separate
stronger from weaker models yet.

## Repository layout

```
src/crosscheck/      factory package (stages/, gates/, llm/, adapters/, prompts/, templates/)
profiles/            repository profiles (click; zod for reuse) and model settings
seeds/               snapshot of click's open issues (offline replay)
tasks/               shipped Harbor task packages (+ dossier/ evidence per task), from runs/clean
runs/clean/          stage manifest, state, summaries and cost ledger of the submitted run
validation/          key-free re-validation of every shipped task (Harbor trial logs included)
runs/main/, tasks-main/, validation-main/  an earlier full run, its five tasks and their re-validation
runs/e2e/, tasks-e2e/  a one-task end-to-end run with an empty LLM cache
experiments/         solver experiments (crosscheck solve): solvers-clean/ on tasks/, solvers/ on tasks-main/
evidence/            organisers' commands, grader attacks, test runs, golden task, blind-role smoke
reports/             factory-report.html (runs/clean) and main-report.html (runs/main)
docs/                design spec, implementation plan, technical explanation, model findings
tests/               unit and integration tests (docker / harbor / llm markers); latest run in evidence/test-runs/
```

## Models and tools

- **Claude Opus 5.5** via the Anthropic API — spec author, arbiter, novelty/card judges, reference
  implementer and solver A (through Harbor's `terminus-2` agent), equivalence and solver judges.
- **GPT (`gpt-6.2-sol`)** via Azure OpenAI — blind test author and solver B (`terminus-2`), semantic
  mutants, example-only cheater.
- **Claude Haiku 5.5** via the Anthropic API — extra solver in the difficulty experiment (`crosscheck solve`).
- Harbor 0.25, Docker, pytest 9.0.2, LiteLLM (inside Harbor); for zod: vitest 4.1.5, Node 24, pnpm 10.12.1,
  TypeScript.
- Development assistant: **Claude Code** (used to build the factory; not called by the pipeline).

See [`docs/technical.md`](docs/technical.md) for design decisions, assumptions and limitations, and
[`docs/findings.md`](docs/findings.md) for what the run showed about each model's strengths and weaknesses.

## License

CrossCheck is licensed under the [Apache License 2.0](LICENSE). The generated task packages in `tasks/`
contain material derived from pallets/click, which stays under click's BSD-3-Clause licence (see [NOTICE](NOTICE)
and each task's `task.toml`).
