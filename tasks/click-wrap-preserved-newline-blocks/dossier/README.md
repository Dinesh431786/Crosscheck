# Evidence dossier — Word-wrap \b (no-rewrap) help blocks to the available width while preserving their line breaks

- Task: `click-wrap-preserved-newline-blocks` · category **help_output** · modules click._textwrap, click.formatting
- Seed: https://github.com/pallets/click/issues/3016
- 6 requirements · 15 fail-to-pass tests · 2434 pass-to-pass tests
- Blind consensus: 2 round(s); arbiter rulings: test_wrong
- Harbor: nop [0.0, 0.0, 0.0] · oracle [1.0, 1.0, 1.0]
- Difficulty (solver panel): **easy**

## Gates

| gate | result | score |
|---|---|---|
| mutation | pass | 0.955 |
| semantic_mutants | pass | 1.0 |
| overfit_probe | pass | 0.06666666666666667 |
| leakage | pass | 2.0 |

## Solver panel (instruction-only attempts)

| agent model | reward |
|---|---|
| anthropic/claude-opus-5-5 | 1.0 |
| openai/gpt-6.2-sol | 1.0 |

## Key-free re-validation

ok=True · nop [0.0, 0.0, 0.0] · oracle [1.0, 1.0, 1.0]
