# Submission texts (Innodata AI Hackathon · Track 1)

## Challenge
Coding Task Factory

## Prototype brief (≤ 1024 characters)

TriadForge is a factory that turns pallets/click 8.5.1 into validated Harbor feature-development tasks.
It harvests real open feature requests (no linked PR), checks they don't exist at 8.5.1 or on main, and
picks a maximally diverse set. For each, Claude writes the spec; then Claude writes the reference code
and GPT writes the hidden tests BLIND, in separate sandboxes, from the spec alone. A task ships only when
the two model families agree (an arbiter resolves conflicts and sharpens the spec), the tests survive
mechanical + semantic mutants and an example-only cheater, all 2,434 click tests stay green, and Harbor
gives nop=0.0 / oracle=1.0 on 3 runs. Two solver agents calibrate difficulty. Variation is measured on
real patches. Everything is resumable, recorded, and re-validatable with no API keys.

## Technology stack (≤ 1024 characters)

Python 3.12, uv, Typer, Jinja2; Harbor 0.25 (task format, nop/oracle/terminus-2 agents, lint, check);
Docker; pytest 9.0.2 with a custom outcome plugin; Anthropic API (Claude Opus 5.5: spec author, arbiter,
judges, reference implementer, solver); Azure OpenAI (gpt-6.2-sol: blind test author, solver, semantic
mutants, cheater); LiteLLM (inside Harbor); AWS EC2 (Ubuntu 22.04) for Docker runs. Claude Code was the
development assistant (not part of the pipeline).

## GitHub repository
https://github.com/<account>/triadforge   ← fill in after publishing

## Demo video script (≈ 4–5 minutes)

1. **The problem (30 s).** Benchmarks need fresh, realistic, *verified* coding tasks. Hand-made tasks are
   slow; generated ones are vague, weakly tested, or all the same. Show the organisers' rubric.
2. **The idea (40 s).** One slide: the triad — instruction, hidden tests, reference code — written by
   independent authors from two model families; ship only on agreement, then attack the tests.
3. **Live factory (90 s).** Terminal on the VM: `triadforge generate --run-id demo --n 1` (or show the
   recorded run): seed → spec → blind roles in Harbor → consensus → gates → Harbor nop/oracle.
   Point at a real arbiter ruling and a surviving-mutant repair if the run had one.
4. **Proof (60 s).** `triadforge validate tasks/` (no API keys): nop 0.0 ×3, oracle 1.0 ×3, mutation
   score, leakage, lint. Then run the organisers' exact `harbor run ... -a oracle` command on one task.
5. **Evidence (45 s).** Open `reports/factory-report.html`: funnel with drop reasons, gate table,
   diversity matrix, solver-panel difficulty, cost.
6. **Close (15 s).** Repo profile + adapter → next repository; everything resumable and replayable.
