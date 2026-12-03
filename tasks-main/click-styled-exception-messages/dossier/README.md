# Evidence dossier — Configurable styling for Click exception error messages

- Task: `click-styled-exception-messages` · category **error_reporting** · modules click.core, click.exceptions
- Seed: https://github.com/pallets/click/issues/944
- 6 requirements · 29 fail-to-pass tests · 2434 pass-to-pass tests
- Blind consensus: 1 round(s); arbiter rulings: none
- Harbor: nop [0.0, 0.0, 0.0] · oracle [1.0, 1.0, 1.0]
- Difficulty (solver panel): **easy**

## Gates

| gate | result | score |
|---|---|---|
| mutation | pass | 1.0 |
| semantic_mutants | pass | 1.0 |
| overfit_probe | pass | 0.13793103448275862 |
| leakage | pass | 2.0 |

## Solver panel (instruction-only attempts)

| agent model | reward |
|---|---|
| anthropic/claude-opus-5-5 | 1.0 |
| openai/gpt-6.2-sol | 1.0 |

## Key-free re-validation

ok=True · nop [0.0, 0.0, 0.0] · oracle [1.0, 1.0, 1.0]
