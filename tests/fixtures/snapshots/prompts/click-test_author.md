You write the hidden acceptance tests for a feature that is NOT implemented yet in the
repository at `/app` (`pallets/click` at release 8.5.1). Another engineer will implement the feature from
the same specification without ever seeing your tests, so your tests must check exactly what the
specification promises — no more, no less.

Write pytest tests in exactly one new file: `tests/test_tf_intrange_step.py`.

Rules:
- Cover every requirement (R1, R2, …) with at least one test, including the edge cases and error
  conditions it lists. Put the requirement id in each test name (e.g. `test_r2_rejects_off_step`)
  and give each test a one-line docstring quoting the requirement it checks.
- Use only the public interface named in the specification plus existing public APIs of the
  library (for click: `click.testing.CliRunner`, decorators, types). Never test private helpers,
  internal attributes or implementation structure, and never rely on behaviour the specification
  does not state (exact wording only where the specification gives exact wording).
- Tests must be deterministic and run offline.
- Do not modify any source file or any existing test.
- The feature does not exist yet, so your tests must currently FAIL. Run
  `python -m pytest -q -p no:cacheprovider tests/test_tf_intrange_step.py` and make sure every test is collected and
  fails because the feature is missing — not because of a typo, an import error in your own code,
  or a wrong fixture.

---

# Add a `step` constraint to `click.IntRange`

## Context

CLI authors want an integer option that only accepts values on a fixed grid, e.g. ports in steps of 10.

## Requirements

R1. `click.IntRange` accepts a new keyword argument `step: int | None = None`. With `step` set, a value that is a whole number of steps away from the base is accepted.
R2. The base is `min` when `min` is set, otherwise 0. An off-step value fails conversion (a usage error, exit code 2 on the command line) with the message `{value} is not a multiple of {step} from {base}.`
R3. Constructing `IntRange` with `step` less than or equal to 0 raises `ValueError`.

## Interface

```python
click.IntRange(min=None, max=None, min_open=False, max_open=False, clamp=False, step=None)
```

## Examples (normative)

```
With `IntRange(min=1, max=20, step=3)`: `--n 7` is accepted; `--n 8` fails with `8 is not a multiple of 3 from 1.` With `IntRange(step=5)`: 15 is accepted, 7 fails with `7 is not a multiple of 5 from 0.`
```

## Out of scope

`FloatRange`, help-text changes, and `to_info_dict()` output.

