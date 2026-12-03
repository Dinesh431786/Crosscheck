# Evidence dossier — Add per-parameter envvar_list_splitter for multi-value environment variables

- Task: `click-per-param-envvar-list-splitter` · category **env_config** · modules click.core, click.types
- Seed: llm-5
- 6 requirements · 47 fail-to-pass tests · 2434 pass-to-pass tests
- Blind consensus: 2 round(s); arbiter rulings: test_wrong
- Harbor: nop [0.0, 0.0, 0.0] · oracle [1.0, 1.0, 1.0]
- Difficulty (solver panel): **easy**

## Gates

| gate | result | score |
|---|---|---|
| mutation | pass | 0.941 |
| semantic_mutants | pass | 1.0 |
| overfit_probe | pass | 0.40425531914893614 |
| leakage | pass | 3.0 |

## Solver panel (instruction-only attempts)

| agent model | reward |
|---|---|
| anthropic/claude-opus-5-5 | 1.0 |
| openai/gpt-6.2-sol | 1.0 |

## Key-free re-validation

ok=True · nop [0.0, 0.0, 0.0] · oracle [1.0, 1.0, 1.0]
