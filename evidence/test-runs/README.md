# Test runs on the final code

## 2026-12-03 (final code, commit 4377cb1; later commits change docs, the deck and `crosscheck solve` only)

All on the AWS VM (Ubuntu 22.04, Docker 29.4.1) with real Docker, real Harbor 0.25 and the live Anthropic and
Azure APIs. Nothing here is mocked.

| Log | What ran | Result |
|---|---|---|
| `final-suite.log` | every test, all markers (unit, `docker`, `harbor`, live `llm`), except the zod integration file | 202 passed, 16 skipped (the 16 need a local click clone, below) |
| `final-suite-click-clone.log` | the three files holding those 16, after cloning click 8.5.1 into `research/repos/click` | 30 passed |
| `zod-integration.log` | `tests/test_zod_integration.py`: golden task on base and reference, 5-run baseline under task limits, attacks, deleted source file, Harbor nop/oracle | 9 passed, 1 failed: the `node_modules` attack test itself was broken (pnpm symlink), fixed and re-run below |
| `zod-attacks.log` | the five attack tests again, with payloads shown to work on a naive grader (`../attacks/zod/`) | 5 passed |
| `zod-baseline.json` | zod's suite five times under 2 CPUs / 6 GB | 7,847 stable, none excluded |
| `zod-golden-fixed.log` | after the build-freshness fix (`docs/technical.md` §9): the golden task with pass-to-pass taken from a run without the hidden file, and Harbor nop/oracle | 3 passed |

## 2026-12-02

All of these ran on the AWS VM (Ubuntu 22.04, Docker 29.4.1) against real Docker, real Harbor 0.25 and the live
Anthropic and Azure APIs. Nothing here is mocked.

| Log | What ran | Result |
|---|---|---|
| `full-suite.log` | `pytest -m ""` — every test, all markers: unit, `docker`, `harbor` and live `llm` | 158 passed, 16 skipped, 1 failed — the live Anthropic call was refused because Anthropic had temporarily suspended Opus 5.5 for the account ("suspended … until 2026-12-02T17:13:03Z. The suspension is temporary") |
| `live-llm-rerun.log` | the live LLM tests again after the suspension ended | 2 passed (Anthropic and Azure) |
| `container-validate.log` | the factory container from `Dockerfile`, exactly as the README tells judges: `docker run … crosscheck validate tasks/ --repeats 3` | 5/5 tasks valid: nop 0.0 ×3, oracle 1.0 ×3, mutation, leakage, harbor lint |

The 16 skipped tests need a local clone of click under `research/repos/` (absent on the VM); they ran and
passed on the development machine. Unit tests use small fakes for speed (an LLM that returns a fixed answer,
a pipeline factory with scripted stage results); each of those stages also ran for real in the submitted run
(`runs/clean/`, unattended, empty LLM cache), in the earlier main run (`runs/main/`) and in the one-task
end-to-end run (`runs/e2e/`).
