# Evidence dossier — Add `ZodObject.nullableFields()` to make every (or selected) object property nullable

- Task: `zod-object-nullable-fields` · category **schema_method** · modules classic.schemas, core.api, core.util
- Seed: https://github.com/colinhacks/zod/issues/2893
- 6 requirements · 38 fail-to-pass tests · 7847 pass-to-pass tests
- Blind consensus: 1 round(s); arbiter rulings: none
- Harbor: nop [0.0, 0.0, 0.0] · oracle [1.0, 1.0, 1.0]
- Difficulty (solver panel): **easy**

## Gates

| gate | result | score |
|---|---|---|
| mutation | pass | 1.0 |
| semantic_mutants | pass | 1.0 |
| overfit_probe | pass | 0.47368421052631576 |
| leakage | pass | 2.0 |

## Solver panel (instruction-only attempts)

| agent model | reward |
|---|---|
| anthropic/claude-opus-5-5 | 1.0 |
| openai/gpt-6.2-sol | 1.0 |

## Key-free re-validation

ok=True · nop [0.0, 0.0, 0.0] · oracle [1.0, 1.0, 1.0]
