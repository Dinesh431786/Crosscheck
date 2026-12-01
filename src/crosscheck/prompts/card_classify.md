You classify a feature request for `{repo}` (release {tag}) so a task planner can choose a set of
benchmark tasks that are genuinely different from each other.

Return:
- `title`: a short imperative title for the feature.
- `summary`: two sentences on the behaviour to add or change.
- `category`: exactly one of: {categories}.
- `modules`: the dotted module names that an implementation would most likely change
  (e.g. `click.types`, `click.core`, `click.formatting`), using modules that appear below.
- `interacts_with`: existing features or classes the new behaviour must work together with
  (e.g. `Option.multiple`, `Context.auto_envvar_prefix`, `IntRange.clamp`).
- `size`: S (≈30–80 changed lines), M (≈80–200), L (more).

API surface at {tag}:
{surface}
