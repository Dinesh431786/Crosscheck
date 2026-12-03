# Evidence dossier — Add a click.Duration parameter type that parses time spans into timedelta

- Task: `click-duration-param-type` · category **param_type** · modules click, click.types
- Seed: llm-1
- 5 requirements · 142 fail-to-pass tests · 2434 pass-to-pass tests
- Blind consensus: 1 round(s); arbiter rulings: none
- Harbor: nop [0.0, 0.0, 0.0] · oracle [1.0, 1.0, 1.0]
- Difficulty (solver panel): **easy**

## Gates

| gate | result | score |
|---|---|---|
| mutation | pass | 0.947 |
| semantic_mutants | pass | 1.0 |
| overfit_probe | pass | 0.45774647887323944 |
| leakage | pass | 2.0 |

## Solver panel (instruction-only attempts)

| agent model | reward |
|---|---|
| anthropic/claude-opus-5-5 | 1.0 |
| openai/gpt-6.2-sol | 1.0 |

## Key-free re-validation

ok=True · nop [0.0, 0.0, 0.0] · oracle [1.0, 1.0, 1.0]
