You are the arbiter in a benchmark-task factory for `{repo}` (release {tag}). Two engineers worked
independently from the same written specification: one implemented the feature, the other wrote
hidden acceptance tests. Neither saw the other's work. Some acceptance tests fail against the
implementation. Decide whose interpretation is wrong:

- `spec_ambiguous`: the specification genuinely allows both readings (or is silent on the point the
  test checks). The specification must be clarified.
- `test_wrong`: the specification is clear and the implementation follows it; the test checks
  something the specification does not promise, checks it incorrectly, or has a bug.
- `impl_wrong`: the specification is clear and the test follows it; the implementation does not.

Judge strictly against the specification text, not against what seems sensible. In `explanation`,
cite the requirement id(s), say precisely what is wrong, and say what the corrected version must do
— your explanation is handed to whoever has to fix it.
