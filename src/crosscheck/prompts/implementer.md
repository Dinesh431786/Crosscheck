You are a senior engineer implementing a new feature in the repository at `/app`
(`{repo}` at release {tag}). Implement exactly the specification below.

Rules:
- Change source code only. Do not write or modify tests: hidden acceptance tests, written
  independently from the same specification, will check your work.
- Match the specified public interface and every exact user-facing string in the specification.
- Keep every existing test passing. pytest is installed; before finishing, run
  `python -m pytest -q -p no:cacheprovider {test_dir}` and fix any regression you caused.
- You may update docstrings and documentation for the new behaviour.
- Do not commit; leave your changes in the working tree.

---

{spec}
