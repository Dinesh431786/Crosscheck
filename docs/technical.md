# CrossCheck — technical explanation

This document covers the design decisions, assumptions, reused components, model choices and the task
variation strategy, as the organisers' guide asks. The full design is in
[`docs/specs/2026-12-01-crosscheck-design.md`](specs/2026-12-01-crosscheck-design.md).

## 1. Problem framing

A coding-task factory has to produce tasks that are *clear* (the instruction alone is enough), *solvable*
(a reference implementation exists and passes), and *reliably tested* (tests reject wrong code and accept
right code), and they must be *genuinely different* from each other. Known failure modes in public
benchmarks are under-specified instructions and tests that reject valid solutions (OpenAI discarded 68% of
SWE-bench for these reasons), weak tests that accept wrong patches, contamination, and shallow variation.
CrossCheck treats each of these as something to **measure and gate**, not assume.

## 2. Design decisions

| Decision | Alternatives considered | Why |
|---|---|---|
| Blind, role-separated authoring: Claude writes the reference, GPT writes the tests, each from the instruction alone, in separate Harbor sandboxes | one agent writes everything; scripted single API calls | One author writes tests that mirror its own implementation. Independent authors from different model families agreeing is evidence the instruction is sufficient and the tests are fair. Isolation is enforced by what exists in each container, not by prompt wording. |
| Consensus loop with an arbiter (`spec_ambiguous` / `test_wrong` / `impl_wrong`) | drop on first disagreement | Disagreements are information: ambiguous instructions get clarified and re-authored; the rulings are logged as evidence. |
| Attacks on the tests (mechanical mutants with a full-suite second pass, GPT semantic mutants, example-only cheater) | trust nop/oracle only | nop/oracle proves tests fail without the feature and pass with it; it does not prove they reject *wrong* implementations. |
| Weak tests are repaired, and the repair goes back through consensus | drop on a failed gate; or accept any stronger test that passes on the reference | A stronger test can expose a bug in the reference. In the main run a repaired test caught exactly that (a value that is both callable and iterable must stay static); routing repairs through the arbiter fixes the reference instead of discarding the test. |
| Top-up from spare candidates | a fixed batch | A factory should deliver its target. When candidates drop, the max-min diversity selection continues from the already-chosen cards over the unused ones until `n_ship` validate or the ideas run out. |
| Seeds from real open issues with no linked PR, plus LLM proposals | LLM-only ideas; removing existing features | Realism and no contamination: features must not exist at 8.5.1 or on upstream `main`, and public PR code is likely training data. |
| Planned and measured variation | prompt for "different" tasks | Variation is the hardest property to get and the easiest to fake; changed-function overlap on real patches is hard to fake. |
| Harbor as both output format and sandbox | custom Docker agent loop | Reuses Harbor's isolation, agent integrations and trial records; the same tool the judges use. |
| Separate verifier image, pristine regression tests, single-commit repo, non-root agent, no network for grading | Harbor's shared-verifier default | Anti-cheating: the agent cannot see upstream history, tests or solution, cannot edit the regression suite, and grading is hermetic. pytest runs as `python -P -m pytest -c <pristine config> --rootdir=/app --confcutdir=/app/tests`, so files an agent leaves in `/app` (a `pytest.py`, a plugin of the same name as ours, a root `conftest.py`, a `pytest.ini`) are never loaded. Passes `harbor lint` default rules. |
| Persisted stage manifest + recorded LLM calls + key-free validation | one-shot script | Repeatability: interrupted runs resume, shipped tasks re-validate without API keys, and generation can be replayed from the record. |

## 3. Assumptions

- The organisers' reward rule is implemented exactly: any pass-to-pass failure → 0.0; otherwise the share of
  passing fail-to-pass tests; a feature test that errors, is skipped or never runs counts as failing.
- Pass-to-pass is click's default test selection (its `addopts` deselects the `stress` marker), i.e. the
  suite its maintainers run: 2,434 tests, all passing in all three baseline runs inside the task image.
- click's pager tests need the `less` binary; it is installed in the task images (environment fixed, no
  tests excluded).
- `base_commit` (the full 40-character hash) is recorded under `[metadata]` in `task.toml`: Harbor 0.25's
  schema has no top-level field for it, and `harbor lint` rejects a top-level `base_commit` as an
  unknown config field.
- Agent tasks run with network access (agents need their model APIs); grading runs with no network.

## 4. Reused components

Harbor 0.25 (task format, `nop`/`oracle`/`terminus-2` agents, `lint`, `check`), Docker, pytest 9.0.2,
vitest 4.1.5 and pnpm (zod), LiteLLM (inside Harbor), the Anthropic and OpenAI Python SDKs, Typer, Jinja2.
Everything else (planner, consensus, gates, packager, reward script, pytest outcome plugin, vitest reporter,
TypeScript lexer, validator, report) is written for this project.

## 5. Model choices

| Role | Model | Access |
|---|---|---|
| Spec author, arbiter, novelty and card judges, equivalence judge, solver judge | Claude Opus 5.5 | Anthropic API (direct SDK; adaptive thinking; prompt caching of the full source) |
| Reference implementer, solver A | Claude Opus 5.5 | Harbor `terminus-2` → LiteLLM → Anthropic API |
| Blind test author, solver B | GPT `gpt-6.2-sol` | Harbor `terminus-2` → LiteLLM → Azure OpenAI v1 |
| Semantic mutants, example-only cheater | GPT `gpt-6.2-sol` | Azure OpenAI Responses API |
| Extra solver in the difficulty experiment | Claude Haiku 5.5 | Harbor `terminus-2` → LiteLLM → Anthropic API |

Claude Code was used as the development assistant that built the factory; it is not called by the pipeline.
Using two model families for the implementer and the test author is deliberate: shared blind spots between
two copies of one model would let ambiguous instructions slip through.

## 6. Task variation strategy

1. Each candidate is classified into a **feature card**: one of eight behaviour categories (new parameter
   type, new parameter attribute, parsing rule, help/usage output, environment/configuration, error
   reporting, introspection API, cross-feature interaction), the modules an implementation would touch,
   and the existing features it must interact with.
2. **Selection** greedily maximises the minimum Jaccard distance between cards over
   category ∪ modules ∪ interactions.
3. After implementation, **measured diversity** compares every pair of shipped tasks by the set of
   functions their reference patches actually change and by specification text; a same-category pair
   changing mostly the same functions (overlap > 0.5) loses its weaker member.

## 7. Validation matrix per task

See the README table. All numbers per task are in `tasks/<task>/dossier/` and in
`reports/factory-report.html`; the deterministic subset is re-runnable with `crosscheck validate`.

## 8. Failure cases and manual fixes

Every dropped candidate and its reason is in `runs/<id>/summary.json` (the submitted run is `runs/clean`) and
in the report's funnel; when a repair gives up, the reason is appended to `runs/<id>/notes.jsonl` (no repair
gave up in either run, so neither has one). Manual edits to generated tasks are forbidden by design; any that
became necessary are listed in `manual_fixes.jsonl` (none at the time of writing).

The submitted run (`runs/clean`, commit `fc57703`) ran unattended and needed no fix during the run. It dropped one
candidate, `llm-5`, whose specification required a change that breaks click's existing tests (see
`docs/findings.md` and the limitations below), and it validated two tasks more than its target of five; those
two are listed in the README but not shipped.

Failures found during the main run, and what changed in the factory as a result (the run was stopped, the
factory fixed with tests, and the run resumed from its manifest):

- **Spec check too strict.** Two candidates were dropped because their examples contained a user-side
  `async def` command longer than three lines, which the leaked-code check counted as implementation.
  Decorated functions are now treated as usage, and an invalid spec gets one retry with the error as
  feedback before the candidate is dropped.
- **Repair discarded a correct test.** For the dynamic-`Choice` task, GPT's strengthened tests included
  one that the Claude reference failed; the test was right and the reference was wrong. Repairs now go
  through the same consensus and arbiter as the first round.
- **Example-heavy tests.** The first overfit rule only failed a cheat that passed every test. In the run, the
  example-only cheat (a lookup table of the instruction's examples) passed 57 of 65 tests on one task, and
  27-32 of ~40 on two others, which under the fractional reward would score about 0.7-0.9. The gate now
  fails above 50%; recorded results are re-judged under the current rule when a run resumes, and the
  affected tasks went back through test repair and re-validation under revision-named stages.
- **Fixed batch.** With three of eight candidates dropped, the run could no longer reach five tasks. The
  pipeline now tops up from unused feature cards.

A self-review after the run found five more problems, each fixed with a test that failed first:

- **Reward hacking (critical).** The grader ran `python -m pytest` from `/app`, which puts `/app` first on
  `sys.path` and lets pytest read a root `conftest.py` or `pytest.ini`. An agent could run its own code inside
  the grader: a root `conftest.py` that turns every failure into a pass yields 1.0 directly, and a shadow
  `pytest.py`, a shadow outcome plugin or a `pytest.ini` loading a planted plugin can write any result. All
  four forged the feature-test outcomes on the old grader and are blocked by the new one
  (`evidence/attacks/`). An independent review then found two more doors through `/app/src`, which the
  editable install puts on `sys.path`: a planted `sitecustomize.py` and a planted plugin package (a
  `*.dist-info` with a `pytest11` entry point). Both forged outcomes; both are now blocked (empty site hooks
  in the verifier's site-packages, plugin autoload off, reward script run with `python -I -S`). The agent's
  own code under test still runs inside the grader, as in any unit-test grading; that limit is stated, not
  hidden.
- **Floating verifier dependencies and a re-created base commit.** The verifier pinned only pytest, and
  click's config turns warnings into errors, so a new release of a pytest dependency could have failed
  every regression test. All five are now pinned exactly. The task images also re-created the repository
  as a new single commit; `HEAD` is now the real upstream commit (shallow fetch, checked at build time).
- **One broken candidate stopped the run**, and a resume crashed again on the same candidate. Unexpected
  errors now drop that candidate with the error as the reason.
- **A hanging test** (an infinite-loop mutant, say) stalled the run for 30 minutes and left its container
  running. Test runs are now time-limited inside the container, like Harbor's verifier.
- **Funnel counts were per invocation**, so they were wrong after a resume. They are now read from the run
  record, judged under the current rules.
- **Concurrent cost-ledger writes lost lines** (34 of 1,600 in a test); ledger access is now locked.

Found later, while porting to zod:

- **The "already on upstream main" check never ran.** The upstream-main worktree was created with a path
  relative to the work directory while git ran inside the base checkout, so it landed nested inside the base
  checkout and the novelty stage read an empty directory: the symbol check against `main` could not fire in
  the click runs (the model judge's "already exists" check and the check against 8.5.1 did run). Fixed with an
  absolute path and a check that the checkout exists (`tests/test_repo.py`). Re-run afterwards
  (`scripts/check_main_novelty.py`), none of the names proposed by candidates that passed the screen in the
  clean (53) or main (47) run exists on upstream main (`evidence/novelty-main-check.txt`), so no task was
  affected.

## 9. A second repository: zod (TypeScript, vitest)

The submission's tasks are click's; zod v4.5.4 (`profiles/zod.yaml`) shows that the factory is not tied to
one repository or language. Everything repository-specific is in the profile, and everything
runner-specific is behind the test-runner adapter (`src/crosscheck/adapters/`): `PytestAdapter` for click and
`VitestAdapter` for zod. The pipeline code is shared; click's task packages and role prompts are pinned byte
for byte by snapshot tests, so the generalisation changed nothing for click.

- **Outcomes.** A small vitest reporter (`templates/tests/tf-vitest-reporter.mjs`) writes the same outcome
  lines as the pytest plugin, so one reward script scores both. A test id is
  `<file>::<vitest project>::<full name>` (type-check entries use `<project>:typecheck`; a name repeated in
  one file gets ` #2`, ` #3`).
- **Tamper-proof grading without trusting `/app`.** JavaScript has more places to plant code than Python
  (configs, setup files, `node_modules`). The verifier therefore never runs the agent's checkout: its image
  holds a complete pristine checkout with its own `node_modules`, into which only the agent's non-test files
  under the profile's `graded_paths` (`packages/zod/src`) are synced, deletions included; the hidden tests
  are added and vitest runs there. Harbor's artifact upload excludes `node_modules`. Every task instruction
  states which paths are graded.
- **Scoring type-check entries.** Each test file is reported by the runtime, compile-mode and type-check
  projects. Fail-to-pass is the hidden file's runtime and compile-mode entries; its type-check entries are
  not scored (exact types are not part of a specification), while type-check entries of existing tests stay
  in pass-to-pass, so types of existing behaviour must not break.
- **Timing-sensitive tests.** zod has wall-clock assertions. Its baseline runs five times under the task's
  own limits (2 CPUs, 6 GB), and any test that is not stable there is excluded from pass-to-pass by that
  recorded rule (`exclude_unstable` in the profile; the excluded ids are listed in the run's
  `baseline.json`). Gates run under the same limits as the task.
- **Language hooks.** The stages that read source code dispatch on file suffix: a small JS/TS lexer
  separates code from strings, template literals, regex literals and comments; on top of it are an
  `export`/class-member surface scan (novelty checks), literal-free added code (leakage), token-swap mutants
  that never touch literals or delete lines, and changed functions from git hunk headers (variation).
- **Images.** pnpm is installed globally as root, and the workspace install and build run as the agent user,
  so no recursive `chown` copies `node_modules` into another layer.

Problems found while porting, and what changed:

- **Feature categories and seed kinds were click's.** The card categories (`help_output`, `env_config`, …)
  and the seed proposer's "spread them across …" list were written for a command-line library. Both now come
  from the profile (`categories`); click's prompts are unchanged, so its recorded LLM responses still replay.
- **The node image already has a user with UID 1000** (`node`), so creating the agent user failed. The image
  now removes whichever user holds UID 1000 first.
- **An attack test that could not fail.** Planting a file under `node_modules/vitest` failed before grading,
  because pnpm makes that path a symlink; the test now replaces the file the symlink points to. Two other
  payloads (an exit hook in a setup file or an edited test) were harmless even to a naive grader, because those
  files run in vitest's worker processes; they were replaced by payloads shown to forge 6/6 hidden tests on a
  naive grader (`evidence/attacks/zod/`).
- **A build-freshness check failed every graded zod run.** zod's `packages/treeshake` tests bundle the built
  package and refuse a build older than `packages/zod/src`. The hidden test file (and any agent change) lands
  in `src`, so in every graded run those two pass-to-pass tests failed and consensus blamed the implementer;
  the first zod candidate that reached consensus was dropped for it. The golden-task test had hidden the
  problem by taking pass-to-pass from a run that already contained the hidden file. The verifier now rebuilds
  from the synced source before a full run (`grade_setup_cmds`: zod's build without its formatter, about
  11 s), the golden test takes pass-to-pass from a run without the hidden file, as the factory does, and that
  candidate's consensus was re-run on the corrected grader with its blind authors' work kept.
- **The first generation start was stopped** after the novelty screen ($1.53): zod declares its methods in
  TypeScript interfaces, which the surface scan did not read, so the novelty judge could not see methods such
  as `ZodString.trim`; and `toJSONSchema`'s module had been excluded to save prompt space. The scan now reads
  interface members and `extends` chains, the module is included, and the run started again from scratch
  (its records are not reused).

What the zod run produced (`runs/zod`, `tasks-zod/`, `validation-zod/`, README "Second repository"):

- **One task that passed every check:** `zod-object-nullable-fields`, from issue #2893 (category schema
  method, 38 feature tests). Mutant kill 100%, 3/3 wrong variants caught, both solvers 1.0; Harbor nop 0.0 and
  oracle 1.0 on three runs; key-free re-validation `1/1 tasks valid` (`evidence/zod-validate-output.txt`) and
  the organisers' commands (`evidence/zod-organiser-commands/`). API cost $14.30 (Anthropic $12.58, Azure
  $1.72).
- **Most candidates were stopped by the provider, not by a gate.** During the run the Claude model was
  temporarily suspended for the API account (HTTP 403 `model_access_suspended`, until 18:18 UTC on
  2026-12-03). Every candidate in flight then failed with that error, and the run kept replacing them from the
  spare seeds, which failed the same way: 27 candidates in all. The summary keeps each error; the README
  groups them into one line that says they are not quality drops. The run is resumable from its state, so
  those candidates can be built again without redoing the ones that finished.

## 10. Name

The project was renamed from TriadForge to CrossCheck on 2026-12-01, during the main run. Logs in
`evidence/` that predate the rename keep the old name; they are records and are not rewritten.

## 11. Limitations

- Agent runs are not replayable call-by-call; `--replay` re-uses recorded stage outputs and LLM responses.
- The solver panel uses one attempt per model, so difficulty labels are coarse.
- Any regression in consensus is ruled `impl_wrong` without asking the arbiter. A specification that forces
  a regression (`llm-5` in the clean run: a new `to_info_dict()` key) therefore costs three implementation
  rounds and is dropped, instead of going back to the spec author.
- The grader's `python -P` needs Python 3.11 or newer in the verifier image (click's image uses 3.12).
- `harbor check` is not part of the pipeline. In Harbor 0.25 its evaluator trial (terminus-2 agent) finishes
  but then fails with `DownloadVerifierDirError` on every task, also with a pre-created `/logs`; its default
  agent is Claude Code, which this pipeline does not use. The solver panel and its unfair-test judge cover
  the "is this task fair" question instead. Early packages of the main run had the errored result in their
  metadata; shipping drops that key.
- Two adapters exist (pytest, vitest). Another runner (ctest for jsoncpp, say) needs its own adapter; the
  feature-card categories come from the profile, and click's list is the default.
