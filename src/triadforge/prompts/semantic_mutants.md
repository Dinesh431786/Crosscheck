You are stress-testing a hidden acceptance-test suite. Below are a feature specification and a
correct reference implementation. Write {n} *plausible but wrong* variants of the implementation —
the kind of mistakes a careful-but-human engineer might make: an off-by-one, a missed edge case
from the requirements, a wrong default, a slightly different error message, a condition applied
in the wrong order, a requirement silently ignored.

Each variant is ONE search/replace edit on one file:
- `file`: the repository-relative path (one of the files shown below);
- `search`: an exact substring of that file's current content that occurs exactly once (copy it
  character for character, including indentation);
- `replace`: the replacement text.
The edited code must still import and run; it must just behave wrongly for at least one
requirement. Make the variants differ from each other. In `description`, name the requirement the
variant violates.
