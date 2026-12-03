# Grader attacks: before and after hardening

An agent's work reaches the grader as the contents of `/app`. These attacks leave files there that try to
change what the grader records. The golden task's feature is **not** implemented in any of them, so an honest
grader must record its four feature tests as failed.

| Attack (files left in `/app`) | Old grader (commit 77d1fbe) | Hardened grader |
|---|---|---|
| `conftest.py` whose hook turns every test report into a pass | forged: feature tests recorded as passed | blocked |
| `pytest.py` that writes its own outcomes file (shadows pytest) | forged | blocked |
| `tf_reportlog.py` that writes its own outcomes (shadows our plugin) | forged | blocked |
| `pytest.ini` loading a planted plugin `forged.py` | forged (all 4 feature tests "passed") | blocked |
| `src/sitecustomize.py` (on `sys.path` through the editable install) | forged — also on the first hardened grader (3aeb0a7) | blocked |
| `src/*.dist-info` declaring a `pytest11` plugin | forged — also on the first hardened grader (3aeb0a7) | blocked |

- `old-grader-attacks.log` — the first three attacks against the old grader (`pytest -rA`): each fails the
  check "the feature tests failed", i.e. the forgery worked.
- `old-grader-pytest-ini-attack.txt` — the `pytest.ini` attack against the old grader, run with click's stress
  tests excluded (the planted `pytest.ini` replaces click's own config, which otherwise deselects them).
- `hardened-grader-docker-tests.log` — the full Docker test suite on the hardened grader: all four attacks
  blocked, click's 2,434 regression tests still found and passing, golden nop/oracle correct, a hanging test
  cut off.

The last two were found by an independent review after the first hardening; `first-hardened-grader-new-attacks.log`
shows them forging outcomes on that grader, and `../test-runs/docker-harbor-hardened-2.log` the current grader
blocking all six.

The root `conftest.py` attack yields a perfect reward directly (every failure becomes a pass). The other three
run the attacker's code inside the grading process, which is enough to forge any result. The hardened command
is `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -P -m pytest -c /opt/pristine/pyproject.toml --rootdir=/app
--confcutdir=/app/tests`, with empty `sitecustomize.py`/`usercustomize.py` in the verifier's site-packages:
`-P` keeps `/app` off `sys.path`, `-c` reads only the pristine config, and `--confcutdir` stops `conftest.py`
discovery at the restored test directory.

## zod (TypeScript, vitest)

The zod verifier never runs the agent's checkout: only its non-test files under `packages/zod/src` are synced
(deletions included) into a pristine checkout with its own configs, setup files, tests and `node_modules`,
and vitest runs there. The golden zod task's feature (`z.string().squish()`) is not implemented in any attack.

| Attack (left in the agent's `/app`) | Naive grader (vitest run in `/app`) | CrossCheck verifier |
|---|---|---|
| `vitest.config.ts` that rewrites the outcomes file when the run exits | forged: 6/6 hidden tests "passed" | blocked (6/6 failed) |
| setup file `scripts/fail-on-console.ts` that adds the missing method at runtime | forged: 6/6 "passed" | blocked (6/6 failed) |
| replaced `node_modules/vitest` entry point (through pnpm's symlink) | runs the agent's code as the test runner | blocked |
| edited existing test file | the edited file runs | not run; the pristine file runs |
| own copy of the hidden test file | the agent's copy runs | not run; the real hidden tests run |
| deleted source file | — | deletion reaches the graded checkout |

- `zod/naive-vs-crosscheck.log` — the first two attacks against a naive grader and against CrossCheck's
  verifier in the same image (`zod/control.sh`, payloads `zod/forged-config.ts` and `zod/setup.ts`).
- `../test-runs/zod-integration.log` and `../test-runs/zod-attacks.log` — the Docker tests
  (`tests/test_zod_integration.py`) for all six.

"6/6" counts the hidden file's runtime and compile-mode entries (its type-check entries are not scored).
