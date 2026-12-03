# Submission texts (Innodata AI Hackathon · Track 1)

## Challenge
Coding Task Factory

## Prototype brief (≤ 1024 characters; this one is 968)

CrossCheck is a factory that turns pallets/click 8.5.1 into validated Harbor feature-development tasks. It
harvests real open feature requests (no linked PR), checks they don't exist at 8.5.1 or on main, and picks a
diverse set. Claude writes each spec; then Claude writes the reference code and GPT the hidden tests BLIND, in
separate sandboxes, from the spec alone. A task ships only when the two families agree (an arbiter resolves
conflicts), its tests catch mechanical and GPT-written wrong variants, an example-only cheat earns at most
half the reward, all 2,434 click tests stay green, Harbor gives nop=0.0 / oracle=1.0 on 3 runs, and two
solver agents find the tests fair. Weak tests are repaired, drops replaced; the grader resists planted-file
forgeries. Submitted run, unattended, empty cache: 40 seeds -> 7 valid -> 5 shipped (4 from real issues),
$15.54. Not tied to click: the same pipeline grades zod (TypeScript, vitest). Re-validates without API keys.

## Technology stack (≤ 1024 characters; this one is 584)

Python 3.12, uv, Typer, Jinja2; Harbor 0.25 (task format, nop/oracle/terminus-2 agents, lint); Docker; pytest
9.0.2 with a custom outcome plugin (click); vitest 4.1.5 with a custom reporter, Node 24 and pnpm 10.12.1 (zod,
second repository); Anthropic API (Claude Opus 5.5: spec author, arbiter, judges, reference implementer,
solver; Claude Haiku 5.5: extra solver); Azure OpenAI (gpt-6.2-sol: blind test author, solver, semantic
mutants, cheater); LiteLLM (inside Harbor); AWS EC2 (Ubuntu 22.04) for Docker runs. Claude Code was the
development assistant (not part of the pipeline).

## GitHub repository
https://github.com/Dinesh431786/Crosscheck

## Demo video script (≈ 4–5 minutes)

Everything shown is a real command on the VM with real output. Start step 0 first, because generation takes
over half an hour; on Windows, if the `crosscheck` launcher is blocked, `uv run python -m crosscheck ...`
does the same.

0. **Live run, started on camera (15 s).** `uv run crosscheck generate --n 1 --ship 1 --run-id demo --cache
   .work/cache-demo --ship-dir tasks-demo` (empty cache, so every model call is live). Come back to
   `runs/demo/manifest.jsonl` at step 6 to show the stages it has completed by then.
1. **The problem (30 s).** Benchmarks need fresh, realistic, *verified* coding tasks. Hand-made tasks are
   slow; generated ones are vague, weakly tested, or all the same. Show the organisers' rubric.
2. **The idea (40 s).** Deck slide 2: the triad (instruction, hidden tests, reference code) written by
   independent authors from two model families; ship only on agreement, then attack the tests.
3. **The factory (90 s).** Deck slide 5, then the submitted run's record: `runs/clean/manifest.jsonl` (every
   stage, in order) and `runs/clean/summary.json` (40 seeds → 7 valid → 5 shipped, every drop reason). Show
   one arbiter ruling (`wrap-preserved-newline-blocks`: test_wrong) and one repair (`duration-param-type`: an
   example-only cheat passed 57 of 67 tests; after repair 65 of 142).
4. **Proof (60 s).** `crosscheck validate tasks/` (no API keys): nop 0.0 ×3, oracle 1.0 ×3, mutation, leakage,
   lint, 5/5 valid. Then the organisers' exact `harbor run -p tasks/click-duration-param-type -a oracle -k 1
   -o out --no-delete -y` → 1.0.
5. **Tamper-proof grading (30 s).** `pytest -m docker -k agent_files tests/test_sandbox.py`: six ways an agent
   could forge a perfect score, all blocked (`evidence/attacks/` shows them working on the old grader).
6. **Evidence (30 s).** `reports/factory-report.html`: funnel, gates, diversity, solver panel, cost ($15.54).
   Then the live run's manifest from step 0.
7. **Close (15 s).** `profiles/zod.yaml`: the same factory grading a TypeScript repository (vitest adapter,
   `evidence/attacks/README.md` zod section); resumable and recorded.
