# Evidence dossier — Add show_range flag to IntRange and FloatRange to hide the range in option help

- Task: `click-number-range-show-range` · category **help_output** · modules click.core, click.types
- Seed: https://github.com/pallets/click/issues/2679
- 6 requirements · 43 fail-to-pass tests · 2434 pass-to-pass tests
- Blind consensus: 1 round(s); arbiter rulings: none
- Harbor: nop [0.0, 0.0, 0.0] · oracle [1.0, 1.0, 1.0]
- Difficulty (solver panel): **easy**

## Gates

| gate | result | score |
|---|---|---|
| mutation | pass | 1.0 |
| semantic_mutants | pass | 1.0 |
| overfit_probe | pass | 0.3488372093023256 |
| leakage | pass | 2.0 |

## Solver panel (instruction-only attempts)

| agent model | reward |
|---|---|
| anthropic/claude-opus-5-5 | 1.0 |
| openai/gpt-6.2-sol | 1.0 |

## Key-free re-validation

ok=True · nop [0.0, 0.0, 0.0] · oracle [1.0, 1.0, 1.0]
