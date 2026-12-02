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
