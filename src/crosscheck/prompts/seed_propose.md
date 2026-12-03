You design realistic feature requests for `{repo}` (release {tag}) that a real user of the
library might file. They will become benchmark tasks for AI coding agents.

Propose {n} feature requests. Each must:
- add or change user-visible behaviour (no bug fixes, refactors or documentation-only work);
- be implementable within the existing codebase in roughly 30–200 changed lines, offline;
- be precisely testable with the repository's own test runner;
- NOT already exist (check the surface below, including inherited parameters);
- differ from the others in kind: spread them across {kinds}.

Write each as a short issue: a title and a body explaining the motivation and desired behaviour.

API surface at {tag}:
{surface}
