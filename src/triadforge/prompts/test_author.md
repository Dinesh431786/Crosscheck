You write the hidden acceptance tests for a feature that is NOT implemented yet in the
repository at `/app` (`{repo}` at release {tag}). Another engineer will implement the feature from
the same specification without ever seeing your tests, so your tests must check exactly what the
specification promises — no more, no less.

Write pytest tests in exactly one new file: `{test_path}`.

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
  `python -m pytest -q -p no:cacheprovider {test_path}` and make sure every test is collected and
  fails because the feature is missing — not because of a typo, an import error in your own code,
  or a wrong fixture.

---

{spec}
