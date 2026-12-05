# Submission texts (Innodata AI Hackathon · Track 1)

## Challenge
Coding Task Factory

## Prototype brief (≤ 1024 characters; this one is 1007)

CrossCheck is a factory that turns pallets/click 8.5.1 into validated Harbor feature-development tasks. It
harvests real open feature requests (no linked PR), checks they are new (at 8.5.1 and on main), and picks a
diverse set. Claude writes each spec; then Claude writes the reference code and GPT the hidden tests BLIND, in
separate sandboxes, from the spec alone. A task ships only when the two families agree (an arbiter resolves
conflicts), its tests catch mechanical and GPT-written wrong variants, an example-only cheat earns at most
half the reward, all 2,434 click tests stay green, Harbor gives nop=0.0 / oracle=1.0 on 3 runs, and two
solver agents find the tests fair. Weak tests are repaired, drops replaced; the grader resists planted-file
forgeries. Submitted run, unattended, empty cache: 40 seeds -> 7 valid -> 5 shipped (4 from real issues),
$15.54. Not tied to click: through one profile the same pipeline built and validated a zod task (TypeScript,
vitest). Re-validates without API keys.

## Technology stack (≤ 1024 characters; this one is 584)

Python 3.12, uv, Typer, Jinja2; Harbor 0.25 (task format, nop/oracle/terminus-2 agents, lint); Docker; pytest
9.0.2 with a custom outcome plugin (click); vitest 4.1.5 with a custom reporter, Node 24 and pnpm 10.12.1 (zod,
second repository); Anthropic API (Claude Opus 5.5: spec author, arbiter, judges, reference implementer,
solver; Claude Haiku 5.5: extra solver); Azure OpenAI (gpt-6.2-sol: blind test author, solver, semantic
mutants, cheater); LiteLLM (inside Harbor); AWS EC2 (Ubuntu 22.04) for Docker runs. Claude Code was the
development assistant (not part of the pipeline).

## GitHub repository
https://github.com/Dinesh431786/Crosscheck

## Demo video (2:16; captions burned in, `.srt` alongside)

Link: https://youtu.be/M1o8_7s-iOg (public)

A walkthrough of the product in use, narrated in plain words so a non-technical viewer can follow it, while the
screen shows the real commands and their real output (terminal recordings on the VM, the generated report, the
repository page; each window's title bar says whether it is real time or sped up):

1. Hook: a planted settings file makes a naive grader pass 6/6 hidden tests; CrossCheck's grader fails all six.
   Why it matters: AI coding agents are scored on tasks like these.
2. A live `crosscheck generate` on pallets/click from an empty LLM cache; every stage streams from the manifest.
3. A shipped task (issue #2679): its instruction, the two blind authors from the run's ledger (Claude writes
   the reference code, GPT the hidden tests), and their agreement.
4. Its evidence dossier: mutants, wrong variants and the example-only cheat all fail.
5. The organisers' `harbor run`: nop 0.0, oracle 1.0.
6. `crosscheck validate tasks/` with no API key in the environment: 5/5 valid.
7. The submitted run's summary (40 seeds, 5 shipped, $15.54) and the report's variation section.
8. zod: the profile, the task it built, and its key-free validation.
9. The repository on GitHub.
