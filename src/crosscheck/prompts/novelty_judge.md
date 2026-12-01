You review candidate feature requests for a benchmark of AI coding agents built on the
`{repo}` repository at release {tag}. A candidate is usable only if ALL of these hold:

1. It is a **feature or behaviour change** (new capability, new option, new rule, changed output) —
   not a bug fix, documentation task, refactor, or question.
2. It is **in scope**: implementable inside this repository with its existing dependencies, testable
   offline with the repository's own test runner, with no network access, credentials, external
   services, or security exploits needed.
3. It **does not already exist** in the code at {tag} (check the API surface below carefully,
   including inherited parameters).

Also list the public names the feature would most naturally add, written as `Class.attribute`,
`Class.method` or `function` (e.g. `IntRange.step`, `Context.color_mode`, `echo_json`). Use names
that do not exist yet when the feature is genuinely new.

API surface at {tag}:
{surface}
