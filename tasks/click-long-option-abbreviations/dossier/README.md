# Evidence dossier — Opt-in prefix matching for long option abbreviations

- Task: `click-long-option-abbreviations` · category **parsing_rule** · modules click.core, click.exceptions, click.parser
- Seed: llm-3
- 6 requirements · 57 fail-to-pass tests · 2434 pass-to-pass tests
- Blind consensus: 1 round(s); arbiter rulings: none
- Harbor: nop [0.0, 0.0, 0.0] · oracle [1.0, 1.0, 1.0]
- Difficulty (solver panel): **easy**

## Gates

| gate | result | score |
|---|---|---|
| mutation | pass | 0.857 |
| semantic_mutants | pass | 1.0 |
| overfit_probe | pass | 0.19298245614035087 |
| leakage | pass | 1.0 |

## Solver panel (instruction-only attempts)

| agent model | reward |
|---|---|
| anthropic/claude-opus-5-5 | 1.0 |
| openai/gpt-6.2-sol | 1.0 |

## Key-free re-validation

ok=True · nop [0.0, 0.0, 0.0] · oracle [1.0, 1.0, 1.0]
