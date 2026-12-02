# Design: CrossCheck on a second repository (colinhacks/zod)

## Why

The organisers' most repeated point: the factory must be reusable — "switch to a different repository and
deliver those tasks". CrossCheck has only ever run on pallets/click (Python, pytest). This proves reuse on the
TypeScript starter repository with the same pipeline, gates and grading guarantees, adding only a repository
profile, a test-runner adapter and language hooks.

Goal: ship 2–3 validated zod tasks from the unchanged pipeline. Non-goals: jsoncpp; changing any click task.
Anti-goal: a zod "port" that weakens a guarantee click has (tamper-proof grading, mutation, blind authoring).

## Facts established (trial on the VM, 2026-12-02)

- zod **v4.5.4** (`e8e206fa33ac5fe7ce20a2beb12d57b1cb3df653`, 2026-08-29) is the most recent release on
  **pnpm 10.12.1 / `vitest run`** — the organisers' stated zod commands (v4.6.x moved to a new tool, `nub`).
- In `node:24-slim`: `pnpm install --frozen-lockfile` 6 s, `pnpm build` 11 s, full `vitest run` 41 s, exit 0:
  **7,847 tests, all passing**. JSON reporter gives per-test results.
- Tests live beside the source in 5 places (`packages/zod/src/{v3,v4/classic,v4/mini,v4/core}/tests`, plus a
  few in other packages). Each test file is reported ~3 times (vitest projects: runtime, type-check, compile)
  with different names; 66 names repeat inside a file (generated tests).
- Harbor hands `/app` to the separate verifier by emptying the verifier's `/app` and uploading the agent's
  copy; artifacts accept `exclude` patterns.

## Design

1. **Profile** `profiles/zod.yaml`: repo, tag, commit, MIT, `node:24-slim` pinned by digest, install
   `corepack enable; pnpm install --frozen-lockfile; pnpm build`, feature-test directory
   `packages/zod/src/v4/classic/tests`, source roots limited to `packages/zod/src/v4/{core,classic}` (the v3
   copy and 40 locale files would only bloat prompts), `python3` in the images (reward script).
2. **Vitest adapter**: runs `vitest run --reporter=json`, converts the report to our outcomes file. Test id =
   `<repo path>::<vitest project entry>::<full name>[#n]` (n only for in-file repeats) so ids are unique and
   stable; the 3-run baseline rejects any that are not.
3. **Tamper-proof grading for JavaScript** (parity with click): `node_modules` is excluded from the agent's
   `/app` hand-over and restored from a pristine copy baked into the verifier image; all test files and test
   configs (`vitest.config.ts`, `vitest.compile.config.ts`, `vitest.root.mjs`, `tsconfig*.json`,
   `scripts/fail-on-console.ts`) are restored from pristine copies before the run. Attack tests mirror click's
   (planted `vitest.config`, setup file, modified `node_modules/vitest`, edited existing test).
4. **Language hooks** for the stages that are Python-only today, chosen by the adapter:
   source-file suffixes (leakage, semantic, overfit, spec source text); public-surface scan (regex over
   `export` declarations, for novelty symbol checks); changed-function measure (git hunk headers);
   feature-test naming (`tf-<slug>.test.ts`); prompts that name the language, test runner and file path;
   mechanical mutants (token-level operator and literal swaps on added lines — no line deletion, so every
   mutant still parses; Python keeps its AST mutator).
5. **Seeds**: snapshot of zod's open issues without a linked PR (existing snapshot code) plus model ideas.
6. **Run** `crosscheck generate --profile profiles/zod.yaml --seeds seeds/zod-issues.json --run-id zod
   --ship-dir tasks-zod --n 4 --ship 3`, then key-free `validate`, the organisers' exact commands, report.

Click stays as is: its packages are re-rendered and compared byte for byte, and every click test still passes.

## Approaches considered

- **zod (chosen)**: per-test results, 41 s suite, same packaging model.
- jsoncpp: ctest reports a handful of coarse tests, so pass/fail lists would be near useless; C++ build times.
- A second Python repository: easiest, but outside the three permitted repositories and proves no language
  independence.

## Risks

Type-checked vitest runs are slower (mutation testing may take ~10 min per task); `node_modules` restore adds
image size; zod's generated test names may make some ids unstable (the baseline will show it). Effort ~1.5–2
days; cost estimate $10–20.
