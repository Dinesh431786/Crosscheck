# Evidence dossier — Allow click.Choice to compute its choices from the current Context

- Task: `click-dynamic-choice-callable` · category **param_type** · modules click.core, click.types
- Seed: https://github.com/pallets/click/issues/928
- 7 requirements · 26 fail-to-pass tests · 2434 pass-to-pass tests
- Blind consensus: 1 round(s); arbiter rulings: none
- Harbor: nop [0.0, 0.0, 0.0] · oracle [1.0, 1.0, 1.0]
- Difficulty (solver panel): **easy**

## Gates

| gate | result | score |
|---|---|---|
| mutation | pass | 1.0 |
| semantic_mutants | pass | 1.0 |
| overfit_probe | pass | 0.11538461538461539 |
| leakage | pass | 2.0 |

## Solver panel (instruction-only attempts)

| agent model | reward |
|---|---|
| anthropic/claude-opus-5-5 | 1.0 |
| openai/gpt-6.2-sol | 1.0 |

## Key-free re-validation

ok=True · nop [0.0, 0.0, 0.0] · oracle [1.0, 1.0, 1.0]
