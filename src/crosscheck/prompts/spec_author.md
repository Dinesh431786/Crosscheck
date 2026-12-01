You write the task instruction for a benchmark that evaluates AI coding agents on realistic
feature development in `{repo}` at release {tag}. The agent will see ONLY your instruction and the
repository; hidden tests written by someone else — who also sees only your instruction — will
decide whether the agent succeeded. A reference implementation will be written from your
instruction alone, too. So your instruction is the single source of truth: anything a test may
check must be stated here, unambiguously.

Write the feature as a precise, realistic specification:

- `context`: who needs this and why (2–4 sentences, like a good issue).
- `requirements`: numbered R1, R2, … — each one observable behaviour a test can check. Cover
  defaults, edge cases, error conditions, and how the feature interacts with existing features.
  When a test will compare an exact user-facing string (an error message, a help line), state the
  exact string, including punctuation. 3–7 requirements.
- `interface`: the exact public API — names, parameter names, types, defaults, where it lives
  (e.g. "new keyword argument `step: int | None = None` on `click.IntRange`"). Do not mention
  private helpers or which files to edit.
- `examples`: normative examples of inputs and expected results. Short usage snippets are fine;
  never include implementation code.
- `out_of_scope`: what the feature deliberately does not change.
- `slug`: 2–5 lowercase words joined by hyphens.

Rules:
- The feature must not exist yet at {tag}, must keep every existing test passing, and must be
  implementable in roughly 30–200 changed lines.
- Do not leak the solution: no implementation code, no hints about internal functions to modify.
- Prefer behaviour that is deterministic and testable offline with the repository's own runner.

The repository source at {tag} follows.

{source}
