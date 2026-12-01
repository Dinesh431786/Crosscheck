# TriadForge Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
> **This project:** the user asked for no subagents — execute natively with superpowers:executing-plans.

**Goal:** A reusable factory that turns `pallets/click@8.5.1` into ≥5 validated, substantively different Harbor 0.25 feature-development task packages, with evidence that every task is valid.

**Architecture:** A Python 3.12 package `triadforge` (Typer CLI) orchestrates stages S0–S9 from the spec. Deterministic parts (packaging, reward, mutation, leakage, diversity, validation) run without LLMs; LLM roles go through one recording/replaying, budget-capped client (Claude via the Anthropic SDK, GPT via Azure OpenAI v1). Agentic roles run as Harbor's `terminus-2` agent inside throwaway draft tasks; fast gates run in a plain Docker sandbox built from the same images as the tasks.

**Tech Stack:** Python 3.12, uv, Typer, Jinja2, PyYAML, `anthropic`, `openai`, pytest, Docker 29 (VM), Harbor `0.25.*`.

**Spec:** `docs/specs/2026-12-01-triadforge-design.md`

## Global Constraints

- Repo under test: `https://github.com/pallets/click`, tag `8.5.1`, base_commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, license `BSD-3-Clause`, Python ≥3.10 (task images use `python:3.12-slim`, pinned by digest at build), test runner pytest `9.0.2` (click's `uv.lock`).
- Harbor `0.25.*` (`pip install "harbor==0.25.*"`, needs Python ≥3.12). Organisers' exact commands: `harbor run -p <task_dir> -a nop -k 1 -o <out_dir> --no-delete -y` → 0.0 and `-a oracle` → 1.0.
- Reward: any pass-to-pass (P2P) failure → 0.0; else passing fail-to-pass (F2P) ÷ total F2P; a missing/erroring/skipped F2P counts as failing; null only on environment crash.
- Task package layout exactly as spec §5.10; `task.toml` `schema_version = "1.4"`, `[metadata].base_commit` = 40-char hash, `[verifier] environment_mode = "separate"`, top-level `artifacts = ["/app"]`.
- Feature tests live in `tests/test_tf_<slug>.py`; tests reference requirement IDs (`R1`…) in names or docstrings; behaviour only.
- Claude: `claude-opus-5-5` for every Claude role, adaptive thinking, explicit `effort`, `fallbacks: "default"` (beta `server-side-fallback-2026-07-01`). Follow the claude-api skill's `python/claude-api/README.md` for exact SDK calls. **No Claude Code anywhere in the pipeline.**
- GPT: Azure AI Foundry OpenAI v1 endpoint, deployment `gpt-6.2-sol`, OpenAI Python SDK with API-key auth.
- Every LLM call goes through `LLMClient` (record/replay + cost ledger). Hard stop at **$300 per provider**.
- Secrets only in `.env` (gitignored); never print or commit keys. Generated shell scripts are written with LF line endings.
- Development on Windows (`d:\Innodata AI Hackathon`), Docker/Harbor work on the VM (`ssh tfvm`, AWS i-01c298adea1085a30, m6i.2xlarge, Ubuntu 22.04). Stop the VM when idle.
- Deadline 2026-12-06 23:55 IST; follow spec §13 MVP cut line — never ship a task that fails nop/oracle.

## Schedule (user decision 2026-12-01: build in 2 days, then 3 days of experiments)

| Window | Tasks |
|---|---|
| Dec 1 evening | 1–4 (scaffold + VM sync, reward, packager) |
| Dec 2 | 5 (golden task through Harbor — first), 6–12 (baseline, LLM client, seeds, planner, spec, blind roles, consensus) |
| Dec 3 | 13–17 (gates, generate, validate, report), 18 first full run, 19 container + docs |
| Dec 4–5 | Experiments: more/larger runs, prompt and threshold tuning, solver-panel studies, extra tasks, stretch (zod, coverage footprint), hardening from failures |
| Dec 6 | 20 submission (team before 16:06 IST, submit well before 23:55) |

## Review Focus

1. **CRLF in generated scripts** (dev box is Windows): a `test.sh`/`solve.sh` with `\r` dies in the container with `$'\r': command not found` → reward null. Pinned in Task 4.
2. **Agent tampers with existing tests** (deletes or skips regression tests in `/app/tests`): the regression check must still run the pristine suite. Pinned in Task 5.
3. **Reference patch no longer applies** (context drift after edits): oracle must fail loudly, not pass on an unpatched repo. Pinned in Task 4.
4. **LLM returns malformed JSON or a refusal**: the candidate is dropped with a recorded reason; the run continues. Pinned in Task 7.
5. **Run interrupted** (budget stop, SSH drop, VM IP change): rerunning resumes from completed stages and the report still renders from partial results. Pinned in Task 15.

---

### Task 1: Scaffold, environment and VM sync

**Files:**
- Create: `pyproject.toml`, `src/triadforge/__init__.py`, `src/triadforge/cli.py`, `tests/test_cli.py`, `.env.example`, `.gitattributes`, `README.md` (stub)
- Modify: `.env` → dotenv format; original kept as `.env.original` (gitignored by `.env.*`)

**Interfaces:**
- Produces: console script `triadforge`; `triadforge.__version__ = "0.1.0"`; `cli.app: typer.Typer`; env vars `ANTHROPIC_API_KEY`, `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_DEPLOYMENT`.

- [ ] **Step 1:** `pip install uv` locally; `git init` at repo root; `.gitattributes` with `* text=auto eol=lf` and `*.sh text eol=lf`.
- [ ] **Step 2: Write the failing test** `tests/test_cli.py::test_version` — `CliRunner().invoke(app, ["--version"])` exit 0 and output contains `0.1.0`.
- [ ] **Step 3:** Run `uv run pytest tests/test_cli.py -v` → FAIL (no package).
- [ ] **Step 4:** `pyproject.toml` (hatchling, `requires-python = ">=3.12"`, deps typer, jinja2, pyyaml, anthropic, openai, python-dotenv; dev group pytest; pytest markers `docker`, `harbor`, `llm`), Typer app with `--version` callback.
- [ ] **Step 5:** Run → PASS.
- [ ] **Step 6:** Rewrite `.env` into the four variables above (values copied from the original, never echoed); `.env.example` with placeholders.
- [ ] **Step 7: VM setup.** Add `Host tfvm` (HostName = current public IP, User ubuntu, IdentityFile `~/.ssh/hackthons-vm-key`) to `~/.ssh/config`. On VM: install uv, `uv python install 3.12`, `uv tool install "harbor==0.25.*"`; create bare repo `~/triadforge.git` with a `post-receive` hook that checks out `main` into `~/triadforge`; `git remote add vm tfvm:triadforge.git`; `scp .env tfvm:triadforge/.env`.
- [ ] **Step 8: Verify** `ssh tfvm 'harbor --version && docker run --rm hello-world && cd ~/triadforge && uv run triadforge --version'` → `0.25.x`, hello-world output, `0.1.0`.
- [ ] **Step 9: Commit** `feat: scaffold triadforge package and VM sync`; `git push vm main`.

### Task 2: Domain models and repo profile

**Files:**
- Create: `src/triadforge/models.py`, `src/triadforge/profile.py`, `profiles/click.yaml`, `tests/test_profile.py`

**Interfaces:**
- Produces (`models.py`, dataclasses): `RepoProfile(name, url, tag, commit, license, language, base_image, install_cmds: list[str], test_dir: str, src_roots: list[str], env: dict[str,str])`; `Seed(seed_id, source: Literal["issue","llm"], title, body, url: str|None, issue_number: int|None)`; `Category = Literal["param_type","param_attribute","parsing_rule","help_output","env_config","error_reporting","introspection","interaction"]`; `FeatureCard(card_id, seed_id, title, summary, category: Category, modules: frozenset[str], interacts_with: frozenset[str], size: Literal["S","M","L"])`; `Requirement(rid, text)`; `SpecDoc(slug, title, context, requirements: list[Requirement], interface, examples, out_of_scope)` with `render() -> str`; `TaskBundle(slug, card, spec, solution_patch: str, test_files: dict[str,str], f2p: list[str], p2p: list[str], metadata: dict)`; `GateResult(gate, passed: bool, score: float|None, details: dict)`.
- Produces (`profile.py`): `load_profile(path: Path) -> RepoProfile` raising `ProfileError`. `RepoProfile` also has `adapter: str = "pytest"` (used by Task 5).

- [ ] **Step 1: Failing tests:** `test_load_click_profile` (commit == `"cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"`, tag `"8.5.1"`, license `"BSD-3-Clause"`, `env["COLUMNS"] == "80"`); `test_rejects_short_commit` (39-char hash → `ProfileError`); `test_specdoc_render_has_numbered_requirements` (render contains `"R1."` and the `## Interface` heading).
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement models, loader (validate 40-hex commit, required keys), `profiles/click.yaml` (`base_image: python:3.12-slim`, `install_cmds: ["pip install -e ."]`, `test_dir: tests`, `src_roots: [src/click]`, `env: {COLUMNS: "80", TERM: "dumb", PYTHONHASHSEED: "0"}`). `SpecDoc.render()` emits sections: Context, Requirements (`R1. …`), Interface, Examples (labelled normative), Out of scope.
- [ ] **Step 4:** Run → PASS. **Step 5: Commit** `feat: domain models and repo profile`.

### Task 3: In-container reward computation

**Files:**
- Create: `src/triadforge/templates/tests/compute_reward.py`, `src/triadforge/templates/tests/tf_reportlog.py`, `tests/test_reward.py`

**Interfaces:**
- Produces (`compute_reward.py`, stdlib only, importable by path): `load_outcomes(path: Path) -> dict[str, str]` (nodeid → `"passed"|"failed"|"error"|"skipped"`); `compute_reward(outcomes, f2p: list[str], p2p: list[str]) -> dict` with keys `reward: float`, `f2p_passed: int`, `f2p_total: int`, `p2p_failed: list[str]`; `main(argv)` writes `<out>/reward.txt` and `<out>/reward_details.json`.
- Produces (`tf_reportlog.py`, pytest plugin loaded with `-p tf_reportlog`): writes one JSON line `{"nodeid","outcome"}` per test (setup error → `"error"`, call phase result otherwise) and per failed collection (`"error"` for the file) to `$TF_REPORT` (default `/logs/verifier/outcomes.jsonl`).

- [ ] **Step 1: Failing tests** (`tests/test_reward.py`):
```python
def test_all_pass(): assert compute_reward({"a":"passed","b":"passed","p":"passed"}, ["a","b"], ["p"])["reward"] == 1.0
def test_regression_failure_zeroes(): assert compute_reward({"a":"passed","p":"failed"}, ["a"], ["p"])["reward"] == 0.0
def test_partial(): assert compute_reward({"a":"passed","b":"failed","p":"passed"}, ["a","b"], ["p"])["reward"] == 0.5
def test_missing_f2p_counts_failed(): assert compute_reward({"p":"passed"}, ["a"], ["p"])["reward"] == 0.0
def test_skipped_p2p_counts_failed(): assert compute_reward({"a":"passed","p":"skipped"}, ["a"], ["p"])["reward"] == 0.0
def test_empty_f2p_rejected(): with pytest.raises(ValueError): compute_reward({}, [], ["p"])
```
plus `test_plugin_writes_jsonl` — run `pytest -p tf_reportlog` (via `pytester` or subprocess with `PYTHONPATH`) on a temp file with one pass, one fail, one import-error file; assert outcomes `passed`, `failed`, `error`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement both files. **Step 4:** Run → PASS. **Step 5: Commit** `feat: in-container reward computation and outcome plugin`.

### Task 4: Task packager

**Files:**
- Create: `src/triadforge/package.py`, `src/triadforge/templates/task.toml.j2`, `templates/environment/Dockerfile.j2`, `templates/tests/Dockerfile.j2`, `templates/tests/test.sh.j2`, `templates/solution/solve.sh`, `tests/test_package.py`

**Interfaces:**
- Consumes: `RepoProfile`, `TaskBundle` (Task 2); template files from Task 3.
- Produces: `write_task(bundle: TaskBundle, profile: RepoProfile, out_root: Path) -> Path` (returns `out_root/"click-<slug>"`).

Image recipe (both Dockerfiles): base image pinned by digest; `apt-get install -y git`; clone at `profile.commit`; **remove `.git`, re-init, single commit `base`, tag `base`** (no future history); `pip install -e .`; user `agent` (uid 1000) owns `/app`. Verifier Dockerfile adds `pytest==9.0.2`, copies a pristine `tests/` to `/opt/pristine/tests` (root-owned, read-only), copies task `tests/` to `/tests`. `test.sh`: `set -euo pipefail`; replace `/app/tests` with `/opt/pristine/tests`; copy `/tests/feature/*.py` into `/app/tests/`; run `python -m pytest -p tf_reportlog /app/tests` with `PYTHONPATH=/tests`, profile env, `|| true`; then `python /tests/compute_reward.py …` → `/logs/verifier/reward.txt`. `solve.sh`: `set -euo pipefail; cd /app; git apply --check /solution/solution.patch; git apply /solution/solution.patch`. `task.toml`: values from Global Constraints plus `[metadata]` repo, base_tag, base_commit, license, seed_issue, category, modules, difficulty, factory_version, gates; `[agent] user = "agent"`, `timeout_sec = 1800`; `[verifier] environment_mode = "separate"`, `network_mode = "no-network"`, `timeout_sec = 600`; `[environment] build_timeout_sec = 900`, `cpus = 2`, `memory_mb = 4096`.

- [ ] **Step 1: Failing tests:** `test_task_toml_fields` (tomllib: `metadata.base_commit` == click commit, `verifier.environment_mode == "separate"`, `artifacts == ["/app"]`); `test_validates_with_harbor_model` (`harbor.models.task.config.TaskConfig.model_validate(tomllib.load(...))` succeeds); `test_scripts_have_no_crlf` (no `b"\r"` in any `*.sh` bytes); `test_solve_checks_patch_first` (`"git apply --check"` precedes `"git apply /solution"` in solve.sh, and `set -euo pipefail` present); `test_f2p_p2p_json` (lists round-trip); `test_tests_and_solution_not_in_agent_image` (environment Dockerfile has no `COPY` of `tests`/`solution`).
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement `write_task` + templates (write files with `newline="\n"`). **Step 4:** Run → PASS; also `uv run harbor lint <generated task>` → no findings. **Step 5: Commit** `feat: Harbor task packager`.

### Task 5: Golden task, Docker sandbox and Harbor runner (first end-to-end proof)

**Files:**
- Create: `src/triadforge/adapters/base.py`, `src/triadforge/adapters/pytest_adapter.py`, `src/triadforge/sandbox.py`, `src/triadforge/harbor_runner.py`, `tests/fixtures/golden/` (`instruction.md`, `solution.patch`, `test_tf_intrange_step.py`, `bundle.json`), `tests/test_sandbox.py`, `tests/test_harbor_runner.py`

Golden feature (hand-written fixture, **not** a shipped task): `click.IntRange(..., step: int | None = None)`; with `step` set, a value is valid only if `(value - base) % step == 0`, `base = min if min is not None else 0`; otherwise the conversion fails with `"{value} is not a multiple of {step} from {base}."`; `step <= 0` raises `ValueError` at construction. 4 F2P tests (R1–R3). Confirm `step` absent on upstream `main` before use.

**Interfaces:**
- Consumes: `write_task` (Task 4), `compute_reward` (Task 3).
- Produces: `adapters/base.py` `Adapter` protocol — `test_command(test_dir: str) -> str`, `support_files() -> dict[str, str]` (files copied into the task's `tests/`), `outcomes_path() -> str` — and `adapters/pytest_adapter.py` `PytestAdapter` (uses `tf_reportlog`); `profile.adapter: str = "pytest"` selects it, so a vitest adapter can be added without touching stages. `Sandbox(profile, workdir)` with `ensure_images() -> tuple[str, str]` (env tag, verifier tag; built from the Task 4 Dockerfiles) and `run_tests(*, patch: str | None, test_files: dict[str, str], overlay: dict[str, str] | None = None, runs: int = 1, extra_shell: str = "") -> list[dict[str, str]]` (outcomes per run, via the same `test.sh` logic; `overlay` files are written over the repo after the patch — used for mutants); `HarborRun(agent, rewards: list[float | None], job_dir: Path, trial_dirs: list[Path])`; `run_harbor(task_dir, agent, out_dir, k=1, model=None, env=None) -> HarborRun` (invokes the organisers' command, adds `-m` when `model` is set, parses each trial's `result.json` → `verifier_result.rewards.reward`).

- [ ] **Step 1:** Write the fixture; verify `step` not in click `main` (`git -C research/repos/click fetch origin main && git grep -n "step" origin/main -- src/click/types.py`).
- [ ] **Step 2: Failing tests** (marked `docker`/`harbor`, run on VM): `test_golden_oracle_outcomes` (sandbox with golden patch → all 4 F2P `passed`, ≥575 P2P `passed`); `test_golden_nop_outcomes` (no patch → all F2P not passed); `test_tampered_tests_still_checked` (`extra_shell="rm -rf /app/tests/test_options.py"` before test.sh → P2P from `test_options.py` still reported `passed`); `test_harbor_nop_zero` and `test_harbor_oracle_one` (`run_harbor(..., "nop")`.rewards == [0.0]; `"oracle"` → [1.0]); `test_harbor_oracle_fails_on_bad_patch` (corrupted patch → reward not 1.0).
- [ ] **Step 3:** Push; run on VM → FAIL. **Step 4:** Implement sandbox + runner. **Step 5:** Run on VM → PASS. Save the two Harbor output dirs under `evidence/golden/`. **Step 6: Commit** `feat: sandbox, harbor runner, golden task passes nop/oracle`.

### Task 6: S0 baseline

**Files:** Create `src/triadforge/stages/baseline.py`, `tests/test_baseline.py`

**Interfaces:**
- Produces: `classify_runs(runs: list[dict[str, str]]) -> BaselineReport` and `run_baseline(sandbox, runs=3) -> BaselineReport`, where `BaselineReport(all_passed: bool, p2p: list[str], flaky: list[str], failures: list[str])`; CLI `triadforge baseline --profile profiles/click.yaml` writes `runs/baseline.json`.

- [ ] **Step 1: Failing tests:** `test_classify_stable` (3 identical passing runs → in `p2p`); `test_classify_flaky` (pass/fail/pass → in `flaky`, not `p2p`); `test_classify_failure` (fail ×3 → `failures`, `all_passed False`); skipped-in-all-runs tests appear in none of the lists; `test_click_baseline_all_pass` (VM, `docker`: `all_passed` is True, `len(p2p) >= 575`, `flaky == []`).
- [ ] **Step 2–4:** FAIL → implement → PASS. If the click run has failures, fix the image env (locale/terminal) — never exclude. **Step 5: Commit** `feat: S0 baseline with 100%-pass gate`.

### Task 7: LLM client (record/replay, cost, budget)

**Files:** Create `src/triadforge/llm/client.py`, `src/triadforge/llm/providers.py`, `src/triadforge/llm/pricing.py`, `tests/test_llm_client.py`

**Interfaces:**
- Produces: `LLMClient(cache_dir: Path, ledger_path: Path, budgets_usd: dict[str, float], replay: bool, providers: dict[str, Provider])`; `LLMClient.complete(*, role: str, provider: Literal["anthropic","azure"], model: str, system: str, user: str, schema: dict | None = None, effort: str = "high", max_tokens: int = 16000) -> LLMResponse`; `LLMResponse(text: str, data: dict | None, input_tokens: int, output_tokens: int, cost_usd: float, from_cache: bool)`; exceptions `BudgetExceeded`, `LLMOutputError`, `ReplayMiss`; `Provider` protocol `call(model, system, user, schema, effort, max_tokens) -> (text, input_tokens, output_tokens, cache_read_tokens)`; `AnthropicProvider` (claude-api skill patterns: streaming + `get_final_message()`, adaptive thinking, `output_config` effort/format, refusal fallback) and `AzureProvider` (OpenAI SDK, `base_url=AZURE_OPENAI_ENDPOINT`, Responses API with JSON-schema format). `pricing.PRICES` = `claude-opus-5-5`: input 4.00, output 20.00, cache read 0.20 (USD/MTok); Azure price read from `.env` `AZURE_PRICE_IN`/`AZURE_PRICE_OUT` (default 0 with a warning).

- [ ] **Step 1: Failing tests** (fake provider): `test_cache_hit_skips_provider` (2nd identical call → `from_cache True`, provider called once); `test_replay_miss_raises`; `test_cost_opus` (1,000,000 input + 0 output → `cost_usd == 4.0`); `test_budget_blocks_before_call` (ledger at 300.0 → `BudgetExceeded`, provider not called); `test_malformed_json_retries_then_raises` (provider returns non-JSON twice → `LLMOutputError` after exactly 2 attempts); `test_refusal_raises_output_error`.
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Live smoke (marked `llm`, ~$0.05):** one tiny JSON call per provider succeeds and is recorded in `cache/llm/`. **Step 6: Commit** `feat: budgeted record/replay LLM client`.

### Task 8: Surface map, seeds and novelty guard (S1)

**Files:** Create `src/triadforge/stages/surface.py`, `src/triadforge/stages/seeds.py`, `src/triadforge/stages/novelty.py`, `seeds/click-issues.json`, `prompts/seed_propose.md`, `prompts/novelty_judge.md`, `tests/test_surface.py`, `tests/test_seeds.py`

**Interfaces:**
- Produces: `build_surface_map(repo_dir: Path, src_roots: list[str]) -> SurfaceMap` (`SurfaceMap.entries: list[SurfaceEntry(module, qualname, kind, params: list[str])]`, `to_prompt() -> str`); `snapshot_issues(slug: str, out: Path) -> list[Seed]` (open issues + any PR, open or merged, mentioning the issue number → stored flag `has_pr`); `load_seeds(path) -> list[Seed]`; `propose_seeds(llm, surface, n: int) -> list[Seed]`; `check_novelty(seed, base_dir: Path, main_dir: Path, llm) -> NoveltyVerdict(novel: bool, reasons: list[str], proposed_names: list[str])` — also rejects seeds that need network access or credentials at test time, or are exploit-shaped (judge field `scope_ok: bool`).

- [ ] **Step 1: Failing tests:** `test_surface_has_intrange` (click checkout → entry `("click.types","IntRange","class")`); `test_surface_option_params` (`Option.__init__` params include `"multiple"`); `test_seeds_offline` (`load_seeds` reads the snapshot without network); `test_issue_with_pr_dropped`; `test_novelty_rejects_existing_symbol` (fake LLM proposing name `IntRange.clamp` → `novel False`, reason mentions existing symbol); `test_rejects_out_of_scope_seed` (fake judge `scope_ok False` → `novel False`).
- [ ] **Step 2–4:** FAIL → implement → PASS. Snapshot click issues once and commit `seeds/click-issues.json`. **Step 5: Commit** `feat: surface map, seed harvesting, novelty guard`.

### Task 9: Variation planner and diversity measurement (S2)

**Files:** Create `src/triadforge/stages/planner.py`, `src/triadforge/diversity.py`, `prompts/card_classify.md`, `tests/test_planner.py`, `tests/test_diversity.py`

**Interfaces:**
- Produces: `make_card(seed, surface, llm) -> FeatureCard`; `select_diverse(cards: list[FeatureCard], n: int) -> list[FeatureCard]` (greedy max-min Jaccard over `{category} ∪ modules ∪ interacts_with`, ties → lower `card_id`); `changed_functions(repo_dir: Path, patch: str) -> set[str]`; `measure(bundles: list[TaskBundle], repo_dir: Path) -> DiversityMatrix(pairs: dict[tuple[str,str], dict], too_similar: list[tuple[str,str]])` — per pair: same_category, changed-function Jaccard, spec token Jaccard; `too_similar` when same category **and** function Jaccard > 0.5.

- [ ] **Step 1: Failing tests:** `test_select_prefers_different_category` (A=(help_output,{formatting}), B=(help_output,{formatting}), C=(param_type,{types}); n=2 → [A, C]); `test_changed_functions` (patch editing `IntRange._describe_range` → `{"click.types.IntRange._describe_range"}`); `test_too_similar_flagged`; `test_distinct_not_flagged`.
- [ ] **Step 2–4:** FAIL → implement → PASS. (Test-coverage footprint is a stretch item: add only after Task 18.) **Step 5: Commit** `feat: diversity planner and measurement`.

### Task 10: Spec author (S3)

**Files:** Create `src/triadforge/stages/spec.py`, `prompts/spec_author.md`, `tests/test_spec.py`

**Interfaces:**
- Consumes: `LLMClient`, `FeatureCard`, `Seed`, `SurfaceMap`.
- Produces: `write_spec(card, seed, surface, src_text: str, llm) -> SpecDoc` (Claude, JSON schema → `SpecDoc`; `src_text` = concatenated `src/click/*.py`, cached prompt prefix); `revise_spec(spec, ruling: str, llm) -> SpecDoc`.

- [ ] **Step 1: Failing tests** (fake LLM): `test_spec_parsed` (requirements `R1..R3` contiguous, `render()` contains interface text); `test_rejects_noncontiguous_ids` (`R1, R3` → `LLMOutputError`); `test_rejects_implementation_code` (an `examples` block containing a `def ` body longer than 3 lines → `LLMOutputError`).
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5:** Live: spec for the NO_COLOR seed (#3022) reads well (manual look, saved to `evidence/`). **Step 6: Commit** `feat: spec author`.

### Task 11: Blind authoring via Harbor draft tasks (S4)

**Files:** Create `src/triadforge/stages/authoring.py`, `templates/draft/` (task.toml.j2, test.sh capturing the diff), `prompts/implementer.md`, `prompts/test_author.md`, `tests/test_authoring.py`

**Interfaces:**
- Consumes: `write_task` image recipe (Task 4), `run_harbor` (Task 5).
- Produces: `split_patch(diff: str, test_dir: str) -> tuple[str, dict[str, str]]` (source patch without test changes; new `test_tf_*.py` files only); `run_role(role: Literal["implementer","test_author"], spec: SpecDoc, profile, model: str, work: Path) -> RoleOutput(patch: str, test_files: dict[str,str], trial_dir: Path)`. Draft task: shared verifier; `test.sh` runs `git -C /app add -A && git -C /app diff --cached base > /logs/verifier/agent.patch` and writes reward 1. Models: implementer `anthropic/claude-opus-5-5`, test author = Azure model string chosen in Step 5.

- [ ] **Step 1: Failing tests:** `test_split_patch_separates_tests`; `test_split_patch_ignores_edits_to_existing_tests`; `test_draft_has_no_tests_or_solution` (implementer draft dir has no `tests/test_tf_*`, test-author draft has no source patch).
- [ ] **Step 2–4:** FAIL → implement → PASS.
- [ ] **Step 5: Live smoke on VM (~$5–8):** `terminus-2` runs with `anthropic/claude-opus-5-5`; then with Azure (try `azure/gpt-6.2-sol`; if LiteLLM rejects the v1 endpoint, `openai/gpt-6.2-sol` with `OPENAI_BASE_URL`). Record the working string in `profiles/models.yaml`. If neither works within 1 hour, implement the spec §5.7 fallback tool loop. **Step 6: Commit** `feat: blind authoring roles in Harbor draft tasks`.

### Task 12: Consensus loop (S5)

**Files:** Create `src/triadforge/stages/consensus.py`, `prompts/arbiter.md`, `tests/test_consensus.py`

**Interfaces:**
- Consumes: `Sandbox.run_tests`, `run_role`, `revise_spec`, `LLMClient`.
- Produces: `run_consensus(spec, impl: RoleOutput, tests: RoleOutput, ctx: Ctx, max_rounds: int = 3) -> ConsensusResult(status: Literal["agreed","dropped"], rounds: int, rulings: list[dict], spec, solution_patch: str, test_files: dict[str,str], f2p: list[str])`; `Ctx` bundles sandbox, llm, profile, p2p list, role runner (injectable for tests).

Behaviour: tests passing on base are removed (and logged); if none remain → re-run test author once, then drop. Failing on reference or any P2P failure → arbiter ruling ∈ {`spec_ambiguous`, `test_wrong`, `impl_wrong`} → `spec_ambiguous` revises spec and re-runs both roles; others re-run one role.

- [ ] **Step 1: Failing tests** (fakes): `test_agree_first_round`; `test_test_wrong_rerun_then_agree` (rulings == [`test_wrong`], rounds == 2); `test_drop_after_max_rounds`; `test_base_passing_tests_removed`.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat: consensus loop with arbiter`.

### Task 13: Deterministic gates — mechanical mutation, leakage

**Files:** Create `src/triadforge/gates/mutation.py`, `src/triadforge/gates/leakage.py`, `tests/test_mutation.py`, `tests/test_leakage.py`

**Interfaces:**
- Produces: `added_lines(patch: str) -> dict[str, set[int]]`; `mechanical_mutants(patched_dir: Path, patch: str, limit: int = 40) -> list[Mutant(file, line, operator, new_text)]` — operators: compare swap (`<`↔`<=`, `>`↔`>=`, `==`↔`!=`), `True`↔`False`, int constant +1, string constant → `"__mut__"`, `return <expr>` → `return None`, simple statement → `pass`, `+`↔`-`; edits only on added lines, located by AST node offsets; `mutation_gate(bundle, sandbox, patched_dir) -> GateResult` (killed = any F2P not passed; pass if kill rate ≥ 0.8); `max_shared_run(instruction: str, patch: str, allowed: set[str]) -> int`; `leakage_gate(bundle) -> GateResult` (fail if ≥ 8 tokens shared beyond names in the spec's interface section).

- [ ] **Step 1: Failing tests:** `test_added_lines_from_hunks`; `test_mutants_only_on_added_lines`; `test_compare_swap` (`if x > 0:` → `if x >= 0:`); `test_return_none`; `test_leakage_detects_copied_code`; `test_leakage_allows_interface_names`; `test_mutation_gate_golden` (VM: golden bundle kill rate ≥ 0.8).
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat: mechanical mutation and leakage gates`.

### Task 14: LLM gates — semantic mutants, overfit cheater, solver panel, Harbor quality checks

**Files:** Create `src/triadforge/gates/semantic.py`, `gates/overfit.py`, `gates/solvers.py`, `gates/harbor_checks.py`, `prompts/semantic_mutants.md`, `prompts/overfit_cheater.md`, `prompts/equivalence.md`, `tests/test_llm_gates.py`

**Interfaces:**
- Produces: `semantic_gate(bundle, sandbox, llm) -> GateResult` (GPT writes 3 wrong variants as search/replace edits on the reference; all must be killed); `equivalence_filter(survivors, bundle, llm) -> list[Mutant]` (Claude marks equivalent mutants, excluded from Task 13 rate); `overfit_gate(bundle, sandbox, llm) -> GateResult` (GPT patch special-casing only the spec examples; pass if F2P not all passed); `solver_gate(task_dir, models: list[str]) -> GateResult` (terminus-2 per model, k=1; `details["difficulty"]` = `easy` (all solve) / `medium` / `hard` (none); each failed run → arbiter ruling `solver_wrong` | `test_overspecified`, the latter fails the gate); `lint_gate(task_dir)` and `check_gate(task_dir)` (`harbor lint`; `harbor check <task_dir> -a terminus-2 -m anthropic/claude-opus-5-5`; parse per-criterion PASS/FAIL — capture one real output first and assert the parser against it).
- [ ] **Step 1: Failing tests** (fakes + captured outputs): `test_semantic_all_killed_passes`; `test_overfit_detected_fails_gate`; `test_difficulty_labels`; `test_overspecified_ruling_fails_gate`; `test_parse_harbor_check_output`.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat: LLM-based gates`.

### Task 15: Orchestrator, manifest and resume (`generate`)

**Files:** Create `src/triadforge/pipeline.py`, `src/triadforge/manifest.py`; modify `src/triadforge/cli.py`; `tests/test_pipeline.py`

**Interfaces:**
- Produces: `generate(profile, n_candidates: int, n_ship: int, run_id: str, replay: bool) -> RunSummary(shipped: list[str], dropped: dict[str, str], funnel: dict[str, int], cost: dict[str, float])`; `Manifest(run_dir)` with `done(candidate, stage) -> bool`, `record(candidate, stage, payload)`, append-only `manifest.jsonl` + `state.json`; CLI `triadforge generate --profile PATH --n 8 --ship 5 [--run-id ID] [--replay]`. Stage order: baseline → seeds/novelty → cards/select → per candidate (spec → roles → consensus → gates → package → harbor nop/oracle ×3) → diversity measure/drop too-similar → ship (copy to `tasks/`).
- [ ] **Step 1: Failing tests** (all fakes): `test_funnel_counts` (8 candidates, 2 fail consensus, 1 fails mutation → shipped 5, `dropped` reasons recorded); `test_resume_skips_done_stages` (second run calls no completed stage); `test_budget_stop_keeps_partial_results` (`BudgetExceeded` mid-run → summary written, already-shipped tasks kept); `test_llm_error_drops_candidate_not_run`.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat: orchestrated generate with resume`.

### Task 16: `validate` command (no LLM)

**Files:** Create `src/triadforge/validate.py`; modify `cli.py`; `tests/test_validate.py`

**Interfaces:**
- Produces: `validate_task(task_dir, out_dir, repeats=3) -> ValidationReport(task, nop: list[float|None], oracle: list[float|None], mutation: GateResult, leakage: GateResult, lint: GateResult, ok: bool)`; CLI `triadforge validate tasks/ [--repeats 3]` writes `validation/<task>.json`, prints a table, exit 1 if any `ok` is False.
- [ ] **Step 1: Failing tests:** `test_ok_requires_all_zero_and_one` (pure logic on fake reports); `test_validate_golden` (VM, harbor: golden `ok` True).
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat: key-free validate command`.

### Task 17: Evidence dossiers and factory report

**Files:** Create `src/triadforge/report.py`, `templates/report.html.j2`; modify `cli.py`; `tests/test_report.py`

**Interfaces:**
- Produces: `write_dossier(task_dir, bundle, gates: list[GateResult], consensus: ConsensusResult, validation: ValidationReport)` → `task_dir/dossier/{dossier.json,README.md}`; `render_report(run_dir, tasks_dir, out: Path)` → static HTML (inline CSS, no JS libraries) with sections titled **Working implementation**, **Accuracy & validation**, **Meaningful variation**, **Originality & engineering**, **Practical impact**: funnel, per-task gate table, mutation scores, solver results/difficulty, consensus rulings, diversity matrix, manual-fix log (`manual_fixes.jsonl`, "none" if empty), models/tools declared, cost per provider. CLI `triadforge report`.
- [ ] **Step 1: Failing tests:** `test_report_has_rubric_sections`; `test_report_renders_with_partial_run` (missing validation files → page still renders with "not run"); `test_dossier_written`.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat: evidence dossiers and HTML report`.

### Task 18: Full factory run on click

**Files:** Create `tasks/click-*/` (shipped), `evidence/run-<id>/`, `reports/factory-report.html`, `manual_fixes.jsonl`

- [ ] **Step 1:** On VM: `uv run triadforge generate --profile profiles/click.yaml --n 8 --ship 5 --run-id main`.
- [ ] **Step 2:** If fewer than 5 ship, read the funnel, fix the failing stage (prompt or gate bug, never by hand-editing tasks), rerun with resume. Any unavoidable manual edit is logged in `manual_fixes.jsonl` with reason.
- [ ] **Step 3: Verify** `uv run triadforge validate tasks/` → every task `ok`; and for each task run the organisers' two commands verbatim, saving outputs to `evidence/organiser-commands/`.
- [ ] **Step 4:** `uv run triadforge report`; open and check every section has data.
- [ ] **Step 5:** Re-run `generate --replay --run-id replay-check` → byte-identical `instruction.md`/`solution.patch`/tests for shipped tasks (diff empty).
- [ ] **Step 6: Commit** `feat: shipped click tasks with evidence` (stop the VM afterwards if idle).

### Task 19: Factory container and documentation

**Files:** Create `Dockerfile`, `docs/technical.md`; modify `README.md`

- [ ] **Step 1:** `Dockerfile` (python:3.12-slim, docker CLI, uv, harbor 0.25.*, the package). **Verify on VM:** `docker build -t triadforge . && docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v $PWD:/work -w /work triadforge validate tasks/` → all ok.
- [ ] **Step 2:** `README.md` sections in rubric words + quickstart (native and container), the three key-free commands, how to run `generate` live. `docs/technical.md`: design decisions, assumptions, reused components (Harbor, pytest, LiteLLM, Anthropic/OpenAI SDKs), model declaration incl. Claude Code as development assistant, variation strategy, known limitations.
- [ ] **Step 3: Commit** `docs: factory container, README and technical explanation`.

### Task 20: Submission package

- [ ] **Step 1:** Create the public GitHub repo (user's account) and push; confirm `.env` absent from history (`git log --all -- .env` empty).
- [ ] **Step 2:** Deck: download the organisers' template as PPTX, fill all 11 slides (diagram from spec §5.1, rubric-mapped evidence, technologies, cost), export PDF ≤ 5 MB.
- [ ] **Step 3:** Write the 1024-char brief and tech-stack text (`docs/submission.md`); demo-video script (≤ 5 min: problem → one live `generate` stage → `validate` → report walkthrough).
- [ ] **Step 4:** User creates the solo team before 2026-12-06 16:06 IST, records the video, submits the form; Claude checks the form fields via Playwright before the user clicks Submit.
- [ ] **Stretch (only if time remains):** zod adapter with one task; test-coverage footprint in diversity.
