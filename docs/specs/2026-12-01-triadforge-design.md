# TriadForge — Consensus Coding-Task Factory (design)

*Innodata AI Hackathon 2026 · Track 1 "Coding Task Factory" · solo entry · design date 2026-12-01*
*Working name "TriadForge" (spec · tests · code must agree). Rename freely.*

## 1. Intent — what and why

Innodata wants a **reusable factory**, not hand-made tasks: point it at a real repository at a real release commit and it
produces realistic **feature-development** tasks for evaluating AI coding agents, each packaged in Harbor 0.25.x format
(`instruction.md`, `solution/`, `tests/`, `environment/`, `task.toml`) and provably valid (Harbor `nop` → 0.0,
`oracle` → 1.0).

The organisers named the industry's open problems: shallow variation ("Black-Friday banner vs Christmas banner"),
unclear or unfair tasks, weak tests, and contamination. Prior art confirms them — OpenAI discarded 68% of SWE-bench for
under-specified issues / unfair tests; ~29% of "passing" SWE-bench patches behave differently from the real fix;
feature benchmarks (FeatureBench, FeatBench, SWE-Dev, NoCode-bench) mine or mask *existing* code rather than synthesise
new, verified features.

**Core idea:** a task ships only when three artefacts written by **isolated authors from two model families**
(Claude via the Anthropic API, GPT via Azure OpenAI; separate sandboxes, each seeing only what it is allowed to)
agree — the spec (instruction), the hidden tests and the reference code — and then survive attacks designed to break
the tests. Every gate produces evidence. Variation is planned and *measured* in behaviour space, not wording.

Judging weights this design targets: working & repeatable 25% · validity & evidence 25% · meaningful variation 20% ·
originality/engineering 15% · impact & communication 15%.

## 2. Goals, non-goals, anti-goals

**Goals**
- G1 One command turns a *repo profile* into N Harbor task packages: `triadforge generate --profile click --n 8`.
- G2 ≥5 shipped, substantively different feature tasks on **pallets/click 8.5.1**
  (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`), each passing the organisers' exact commands:
  `harbor run -p <task> -a nop -k 1 -o <out> --no-delete -y` → 0.0 and `-a oracle` → 1.0.
- G3 Evidence: a per-task dossier and a factory report (funnel, gate results, mutation scores, solver results,
  diversity matrix, manual-fix log).
- G4 Repeatable two ways: (a) `triadforge validate tasks/` re-checks every shipped task with **no LLM calls**;
  (b) `triadforge generate --replay` regenerates the same packages offline from recorded LLM transcripts.
- G5 Reusability shown by a repo-profile/adapter boundary; stretch: one task on colinhacks/zod (vitest).

**Non-goals:** bug-fix tasks; jsoncpp support; a live web dashboard (static HTML report only); large-scale data
generation; upstream PRs.

**Anti-goals (failure even if it "works")**
- Tests that check implementation details (private names, internal structure) instead of specified behaviour.
- Features that already exist upstream (at the tag *or* later on `main`) — contamination.
- Silent manual edits to generated tasks. Any human fix is logged with reason, or the task is dropped.
- Tasks needing network access or credentials at test time; anything creating/exploiting vulnerabilities.
- Five tasks that are the same change in different words.

## 3. Constraints

- Deadline **2026-12-06 23:55 IST** (team formation closes 16:06 IST that day). Solo developer + Claude.
- Harbor **0.25.x** (`pip install "harbor==0.25.*"`), Docker on a **user-provided Linux VM**. The Windows dev box has
  no Docker/WSL; all Harbor runs happen on the VM.
- click 8.5.1: Python ≥3.10, pytest, flit build, BSD-3-Clause, ~12.7k LOC in `src/click`, ~575 test functions.
- Models: the factory calls **Claude through the Anthropic API directly** (Anthropic Python SDK, API-key credits) and
  **GPT through Azure OpenAI**. **Claude Code is not used inside the pipeline** (user's instruction); agentic roles use
  Harbor's own `terminus-2` agent, which calls either API directly via LiteLLM. The user's Claude Max plan powers only
  the Claude Code session that *builds* the factory. All models and tools — including Claude Code as the development
  assistant — are declared in the technical doc.
- Submission: public GitHub repo, sample task packages, validation evidence, technical explanation, demo video,
  PDF deck on the organisers' mandatory 11-slide template, 1024-char brief.

## 4. Approaches considered

| # | Approach | Trade-off | Verdict |
|---|---|---|---|
| 1 | One agent per task writes spec + code + tests and self-validates | Fastest to build; tests mirror the implementation (the exact flaw we target); no originality story | Rejected |
| 2 | Scripted pipeline of plain API calls with hand-picked context | Most deterministic/cheap; model cannot explore or iterate, so many patches fail | Rejected |
| 3 | **Python orchestrator + role-separated sandboxed authors (Claude API ↔ Azure GPT), Harbor as both output format and test bench** | Most engineering and tokens; only option producing the evidence the rubric rewards | **Chosen** (Claude's call; user handed over the how) |

Also ruled out: "feature removal" (delete an existing click feature, ask to re-add it) — cheap and reliable but violates
"generated features must not exist upstream" and invites memorisation.

## 5. Design

### 5.1 Pipeline overview

```
repo profile ─► S0 Baseline ─► S1 Seeds ─► S2 Variation planner ─► S3 Spec author (Claude)
                                                                     │
                                  ┌──────────────────────────────────┴───────────────┐
                                  ▼ (blind: sees spec only)                           ▼ (blind: sees spec only)
                     S4a Reference implementer (Claude)               S4b Test author (GPT)
                                  └──────────────┬───────────────────────────────────┘
                                                 ▼
                     S5 Consensus loop (arbiter) ─► S6 Attack gates ─► S7 Package ─► S8 Harbor matrix ─► S9 Evidence
```

Every stage writes its inputs, outputs, prompts, model IDs and hashes into `runs/<run-id>/manifest.jsonl`.
Stages are resumable; a failed task never blocks the others.

### 5.2 Repo profile and adapter (the reusability boundary)

`profiles/click.yaml` declares: upstream URL, tag, commit, license, language, Docker base image (pinned by digest),
install commands, test command, how to run a list of test IDs, test-ID format, result parser (JUnit XML), source
roots, files the agent must not touch, env needed for stable tests (e.g. `COLUMNS=80`, `TERM=dumb`, `NO_COLOR` unset).
A small `Adapter` interface (`install`, `run_tests(ids) -> results`, `list_tests`, `mutation_operators`) has a pytest
implementation; a vitest implementation is the stretch goal. The orchestrator never hard-codes click.

### 5.3 S0 Baseline (deterministic)

Build the base image from the profile, check out the base commit, run the full suite **3×**. The rules require that
"every task starts from a real commit where **all existing tests pass**", so the gate is a **100% pass in the task's own
Docker image**; an environment-caused failure is fixed in the environment (env vars, locale, terminal width), never by
silently excluding the test. Only genuinely nondeterministic tests may be left out of the P2P list, and each one is
named with evidence in the report. Tests passing in all 3 runs form the **pass-to-pass (P2P) pool**. Build a **surface map** by AST scan:
public API (`__all__`, decorators, `Parameter`/`Option`/`Argument` kwargs, `ParamType` subclasses, env-var handling,
help formatting, termui, testing utilities, shell completion) tagged by subsystem/module.

### 5.4 S1 Seeds and novelty guard

Seed sources:
1. **Real open feature requests** from the upstream issue tracker, snapshotted to `seeds/click-issues.json` so re-runs
   never need the network. Candidates seen on 2026-12-01 include #3022 NO_COLOR/FORCE_COLOR, #3036 `set`/`frozenset`
   types, #2771 delimiter-separated multi-value options, #2676 negative-number arguments, #2740 PEP 678 exception notes,
   #2679 hide range bounds in help, #1428 Path "must not exist", #3652 metavar ellipsis for `multiple=True`,
   #2992 usage in `get_info_dict()`, #2683 `command_path` substitution in help/epilog, #373 option help sections.
2. **LLM-proposed ideas** grounded in the surface map (fills categories the issue tracker under-covers).

Novelty guard drops a seed if: the behaviour already exists at the base commit (LLM judge with code evidence + symbol
grep), it exists on upstream `main` after the tag (`git log -S`/grep on `origin/main`), or **any PR (open or merged)**
references the issue — public PR code is both "upstream" and likely training data. Seeds that need network, credentials, or are security-exploit shaped are dropped.

### 5.5 S2 Variation planner — variation as a measured number

Each surviving seed becomes a **feature card**: behaviour category
{new param type · new option/argument attribute · parsing rule · help/usage output · environment/config ·
error reporting · introspection API · cross-feature interaction}, subsystems/modules touched, existing features it
interacts with, estimated size. Selection is greedy max-min diversity: repeatedly pick the feasible card farthest
(Jaccard over category + modules + interacting features) from those already picked. Plan **8 candidates** to ship
**≥5**.

After implementation, diversity is **re-measured on the real artefacts**: overlap of changed files/functions, overlap of
test coverage footprints, and spec-text similarity. The report shows the pairwise matrix; a pair counts as "too similar"
if it shares category *and* changed-function Jaccard > 0.5, and the lower-scoring task of such a pair is dropped.

### 5.6 S3 Spec author (Claude, direct API call)

Input: feature card, seed text, surface map, full `src/click` (fits in context) and docs excerpts. Output
`instruction.md` in a fixed template: context/user story, **numbered requirements R1..Rn**, the exact public interface
(names, signatures, defaults), normative examples (explicitly marked normative), exact user-facing strings where tests
will check them, explicit out-of-scope. Rules: no implementation code, no file-path hints beyond public API, everything
a test will check must be stated.

### 5.7 S4 Blind authoring (isolation enforced by the filesystem, not by prompt)

Both authors run as **Harbor-hosted agents inside throwaway "draft task" containers** built from the base image, so the
factory reuses Harbor's sandboxing; their output is pulled back via Harbor artifacts (`/app`) and diffed on the host.
- **S4a Reference implementer — Claude** (Harbor `terminus-2` agent with an `anthropic/…` model via the Anthropic
  API; no Claude Code). Container holds base repo + `instruction.md`;
  no new tests exist. It may run the existing suite. Output: `solution.patch` (source changes only; test files
  stripped; docs/CHANGES edits allowed).
- **S4b Test author — GPT via Azure** (Harbor `terminus-2` with an `azure/…` model, or `codex` with
  `OPENAI_BASE_URL` = Azure v1 endpoint). Container holds base repo + `instruction.md`; **no implementation**. Output: new test file(s)
  `tests/test_tf_<slug>.py`, behaviour-only, each test tagged with the requirement it checks (`R3` in name/docstring).
  Requirement coverage must be 100%.
If Harbor-hosted agents prove unworkable for authoring, the fallback is a small provider-agnostic tool-use loop
(read/grep/write/run-tests inside a `docker run` sandbox) with the same isolation rules.

### 5.8 S5 Consensus loop

Run the new tests against base (all must fail — any that pass on base are deleted as not testing the feature) and
against the reference (all must pass) plus the P2P pool. On disagreement an **arbiter (Claude)** sees spec + failing
test + reference diff + output and rules one of: *spec ambiguous* → spec revised and **both** authors re-run against the
new spec; *test wrong* → test author fixes; *implementation wrong* → implementer fixes. Max 3 rounds, else drop.
Every ruling is logged — the ambiguity log is itself evidence that instructions were sharpened.

### 5.9 S6 Attack gates (each yields a number in the dossier)

| Gate | What it proves | Pass rule (tunable) |
|---|---|---|
| G-mut-mech: mechanical mutants on lines the reference patch added (compare/bool/constant/return/statement-delete operators, custom AST mutator) | Tests detect broken implementations (organisers "strongly recommend" mutation testing) | kill rate ≥ 0.8 after excluding mutants the arbiter marks equivalent |
| G-mut-sem: 3 GPT-written "plausible but wrong" variants (off-by-one, missed edge case, wrong message) | Tests catch realistic mistakes, not just syntax flips | all killed |
| G-overfit: GPT "cheater" special-cases exactly the examples in `instruction.md` | Tests go beyond the spec's examples | cheater reward < 1.0 |
| G-solvers: real agents solve from `instruction.md` only — Claude Code and GPT/Codex via Harbor, k=1–2 each | Difficulty calibration; a failure the arbiter judges spec-compliant exposes an unfair test | not trivially solved by every run with zero effort; unfair-test findings fixed; difficulty label recorded |
| G-leak: n-gram overlap between `instruction.md` and added solution code | Spec does not leak the answer | no shared run of ≥ 8 tokens beyond public API names |
| G-flaky: oracle and nop each run 3× in Harbor | Stable rewards | 1.0/1.0/1.0 and 0.0/0.0/0.0 |
| G-lint / G-check: `harbor lint` and `harbor check` (Harbor's 11-criterion LLM rubric) | Meets Harbor's own quality bar (judges may run these) | lint clean or documented; rubric all PASS |

Surviving mutants and gate failures feed back into the test author (max 2 repair rounds) before the task is dropped.

### 5.10 S7 Package format (Harbor 0.25 — verified against the 0.25.0 source)

```
tasks/click-<slug>/
  instruction.md                 # only file the solving agent sees
  task.toml
  environment/Dockerfile         # base image + repo at base_commit, no future history
  solution/solve.sh              # applies solution.patch with `git apply`
  solution/solution.patch
  tests/Dockerfile               # separate verifier image, pinned pytest
  tests/test.sh                  # runs F2P+P2P by ID, computes reward, writes /logs/verifier/reward.txt
  tests/compute_reward.py
  tests/fail_to_pass.json        # new feature test IDs
  tests/pass_to_pass.json        # existing regression test IDs
  tests/test_tf_<slug>.py        # the feature tests (copied into the repo by test.sh)
  dossier/                       # evidence for judges (not used by Harbor)
```

- `task.toml`: `schema_version = "1.4"`; top-level `artifacts = ["/app"]`; `[metadata]` holds `repo`, `base_tag`,
  `base_commit` (40 chars), `license = "BSD-3-Clause"`, `seed_issue`, `category`, `modules`, `difficulty`,
  `factory_version`, gate scores; `[verifier] environment_mode = "separate"`, timeouts; `[agent]` timeout and a
  non-root user that owns `/app`; `[environment]` build timeout, cpus, memory.
- Anti-cheat: the repo in the image is materialised from the base commit **without later history** (no remote, no
  future refs); tests and solution never enter the agent image; test-only dependencies live only in `tests/Dockerfile`.
- Reward (organisers' rule): any P2P failure → 0.0; else passing F2P ÷ total F2P (1.0 when all pass). Collection errors
  count as failures. A missing reward means an environment crash (null).
- Fallback: if separate-verifier artifact transfer misbehaves on the VM, switch to shared mode and record the lint
  finding as a documented exception.

### 5.11 S8 Harbor matrix and S9 evidence

Run the organisers' exact `nop` and `oracle` commands for every task, keep `result.json` and logs. Produce
`reports/factory-report.html` (static): seed→shipped funnel with drop reasons, per-task gate table, mutation scores,
solver outcomes and difficulty, consensus/ambiguity log, diversity matrix, manual-fix log, model/tool declaration,
token cost. Each task's `dossier/` holds its JSON + markdown slice.

### 5.12 Repeatability

- Every LLM call goes through one client that records prompt, model, parameters and response, keyed by prompt hash
  (`cache/llm/`). `--replay` serves only from the cache, so generation is reproducible offline.
- `triadforge validate` rebuilds images and reruns nop/oracle, mechanical mutation, leakage and diversity — no LLM,
  no network beyond image pulls.
- Pinned: Harbor 0.25.x, Python, pytest, base-image digests, model IDs. Temperature 0 where the API allows.

### 5.13 Models and roles (declared)

Direct calls use the **Anthropic Python SDK** (Claude) and the **OpenAI Python SDK against the Azure v1 endpoint**
(GPT). Agentic roles run as Harbor's **`terminus-2`** agent inside sandboxes, calling the same APIs through LiteLLM.
**No Claude Code anywhere in the pipeline.**

| Role | Family | Kind |
|---|---|---|
| Spec author, arbiter, novelty judge, planner/classifier | Claude | direct API call, structured JSON |
| Reference implementer, solver-panel agent A | Claude | `terminus-2` (`anthropic/…`) |
| Test author, solver-panel agent B | GPT | `terminus-2` (`azure/…`) or `codex` → Azure |
| Semantic mutants, overfit cheater | GPT | direct API call |
| `harbor check` rubric | Claude | `harbor check -a terminus-2 -m anthropic/…` |

Independence between authors comes from **isolation** (separate containers, filtered inputs, no shared context)
**and** different model families. **Claude Code (Claude Max plan) is the development assistant that built the
factory**; it is declared but is not called by the pipeline.

## 6. Delivery plan (solo + Claude)

Compressed on 2026-12-01 at the user's request: **build in 2 days, then 3 days for experiments and testing.**

| Day | Outcome |
|---|---|
| Dec 1 (eve) | Design approved; plan written; scaffold, VM sync, reward computation, packager |
| Dec 2 | **Golden task passes nop=0 / oracle=1 first**; baseline; LLM client; seeds + novelty; planner; spec author; blind authors; consensus loop |
| Dec 3 | Gates; `generate`, `validate`, report; first full run; factory container + docs |
| Dec 4–5 | Experiments: more runs, tuning, solver-panel studies, extra tasks, stretch (zod); hardening |
| Dec 6 | Demo video, deck PDF, brief; create a solo team before 16:06 IST; submit with buffer before 23:55 |

## 7. Risks

| Risk | Mitigation |
|---|---|
| VM/Docker late | Golden task first on Dec 2; everything else is Python that can be written before the VM exists |
| Harbor-hosted agents awkward for authoring (install, network, artifacts) | Fallback tool-use loop in plain `docker run` sandboxes |
| Azure not accepted by Harbor `codex` | `terminus-2` via LiteLLM Azure provider |
| LLM spend | Per-task token budget, caching, Sonnet-class models for bulk roles |
| click tests sensitive to terminal width / env (issue #1997) | Fixed env in profile; 3× baseline flake filter |
| Too few tasks survive gates | Plan 8 candidates; gates repair before dropping; report the funnel honestly |

## 8. Left to the builder

Prompt wording; exact thresholds (start from the table above); mutation-operator details; diversity distance details;
report styling; CLI ergonomics; directory names beyond the package format.

## 9. Calls made during review (Claude's, check these)

- **Model defaults:** **Claude Opus 5.5 (`claude-opus-5-5`) for every Claude role** (adaptive thinking, explicit
  `effort`, prompt caching of the repo context, `fallbacks: "default"` for refusals). Switching the agentic roles
  (reference implementer, solver A, `harbor check`) to Claude Sonnet 5.5 (`claude-sonnet-5-5`) halves their cost — the
  user's call, not made by default. The user's strongest Azure GPT deployment serves the test author and solver B.
- **Anthropic budget:** $392.55 of API credit available (2026-12-01). Estimated pipeline spend with Opus everywhere:
  ≈ $220–260 (agentic coding runs dominate at roughly $5–8 each); with Sonnet for agentic roles ≈ $130–150.
  A hard stop in the LLM client halts generation at **$300 cumulative**, keeping ≈ $90 for re-runs and the demo.
  Spend is computed from each response's `usage` and shown in the report.
- **Azure budget:** the user has a similar credit on Azure (≈ $400). Same rule: a separate hard stop at $300.
- **Decision (2026-12-01):** with ≈ $400 per provider, **Option A — Opus 5.5 for every Claude role** — is used.
- **Factory language:** Python 3.12, packaged as `triadforge` with a Typer CLI; dependencies pinned with `uv`.
- **Docs/CHANGES edits** are allowed in reference patches (realistic PRs touch docs); tests may not depend on them.
- **Draft-task containers have internet** during authoring (agent installs); final tasks' verifier needs none.
- **Cost is tracked** per call and per task and shown in the report; a hard per-run budget stops generation early.
- **Seeds closed upstream as "won't fix"** are allowed (the feature still does not exist); merged-and-shipped ones are not.

## 10. Owner questions (answers change the plan)

1. VM access over SSH from the Windows box (host, user, key), OS, CPU/RAM, internet, and when it is ready.
2. ~~Budget~~ — answered: ≈ $400 credit on each of Anthropic and Azure; hard stop at $300 each; Opus everywhere.
3. Azure details: the list of deployments (model names) and whether the endpoint is the OpenAI-compatible v1 API
   (`https://<resource>.openai.azure.com/openai/v1/`). Keys (Anthropic + Azure) go in a `.env` on the VM, never in
   chat.

## 11. Compliance check against the organisers' requirements (re-verified 2026-12-01)

| Requirement (source) | Where the design meets it |
|---|---|
| Automated factory, not hand-crafted tasks; reusable across repos (guide, explainer) | §5.1 pipeline, §5.2 profile/adapter, stretch zod |
| Feature development / behaviour change only; no bug fixes (guide) | §5.4 seeds are feature requests; novelty guard |
| Start from a real, unmodified commit where all existing tests pass (guide) | §5.3 100%-pass baseline gate in the task image |
| 5 substantively different tasks from one repo; rewording doesn't count (guide, explainer) | §5.5 planned + measured behaviour diversity, 8 → ≥5 |
| Release tag, full 40-char hash in `task.toml` as `base_commit`; features not upstream (guide) | §5.10 `[metadata].base_commit`; §5.4 novelty guard incl. `main` and PRs |
| Tasks use the repo's own language, deps and test runner (guide) | §5.2 profile; pytest in task images |
| Five components incl. `fail_to_pass.json` / `pass_to_pass.json` (guide) | §5.10 package format |
| nop → 0.0, oracle → 1.0 with the exact commands; reward rule; null = crash (guide) | §5.10 reward, §5.11 matrix, G-flaky |
| "Implementations satisfy the requirements" (challenge text) | Consensus loop §5.8 + oracle |
| "Feature tests detect missing **or incorrect** behaviour" (challenge text) | nop (missing) + mechanical/semantic mutants + overfit cheater (incorrect) |
| "Regression checks protect existing functionality" (challenge text) | Full P2P pool gate (§5.3, §5.8) |
| Evidence: logs, metrics, failure cases, documented manual fixes, mutation testing (guide) | §5.11 report: funnel with drop reasons, manual-fix log, mutation scores |
| Technical explanation: decisions, assumptions, reused components, models, variation strategy (guide) | `docs/technical.md` generated from §5 + declared models §5.13 + reused components (Harbor, pytest, LiteLLM) |
| Judges execute in a standardized Docker environment; reliability over manual fixes (guide) | §12 factory container + key-free `validate` and `--replay` |
| No network/credentials in tests; no exploit tasks; declare all AI tools (guide) | §2 anti-goals; §5.13 declaration |
| Walkthrough demo video; mandatory 11-slide deck template; 1024-char brief (portal, explainer) | §6 Dec 6 |

## 12. Judge-facing packaging

- **Factory container:** `Dockerfile` for TriadForge itself, run with the host Docker socket mounted
  (`-v /var/run/docker.sock:/var/run/docker.sock`) so Harbor inside it can start task containers; native `uv` install
  documented as the alternative.
- **Three commands judges can run without API keys:** `triadforge validate tasks/` (re-check every shipped task),
  `triadforge generate --replay` (regenerate from recorded transcripts), `triadforge report` (rebuild the HTML report).
  `generate` with live keys is documented for full reproduction.
- **AI pre-screen:** submissions get an AI evaluation score, so the README, brief, technical doc and deck use the
  rubric's own words as section headings (Working implementation · Accuracy & validation · Meaningful variation ·
  Originality & engineering · Practical impact) and link evidence under each.
- **Impact story:** Innodata sells RL environments and automated testing of agent-written code; the factory produces
  exactly that, and the solver-panel results show the tasks separate stronger from weaker agents.

## 13. MVP cut line (always have a submittable entry)

- **Must ship (by end of Dec 4):** S0 baseline, S1 seeds + novelty guard, S3 spec, S4 blind authors, S5 consensus,
  S7 package, S8 nop/oracle matrix, mechanical mutation, flakiness reruns, `validate`, a basic report, ≥5 tasks.
- **Should ship (Dec 5):** semantic mutants, overfit cheater, solver panel, leakage check, `harbor lint`/`check`,
  measured diversity matrix, `--replay`, factory container.
- **Stretch:** zod adapter with one task; difficulty-balanced selection.
If the schedule slips, cut from the bottom up; never ship a task that fails nop/oracle.
