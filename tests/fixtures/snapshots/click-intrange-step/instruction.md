# Add a `step` constraint to `click.IntRange`

## Context

CLI authors want an integer option that only accepts values on a fixed grid, e.g. ports in steps of 10.

## Requirements

R1. `click.IntRange` accepts a new keyword argument `step: int | None = None`. With `step` set, a value that is a whole number of steps away from the base is accepted.
R2. The base is `min` when `min` is set, otherwise 0. An off-step value fails conversion (a usage error, exit code 2 on the command line) with the message `{value} is not a multiple of {step} from {base}.`
R3. Constructing `IntRange` with `step` less than or equal to 0 raises `ValueError`.

## Interface

```python
click.IntRange(min=None, max=None, min_open=False, max_open=False, clamp=False, step=None)
```

## Examples (normative)

```
With `IntRange(min=1, max=20, step=3)`: `--n 7` is accepted; `--n 8` fails with `8 is not a multiple of 3 from 1.` With `IntRange(step=5)`: 15 is accepted, 7 fails with `7 is not a multiple of 5 from 0.`
```

## Out of scope

`FloatRange`, help-text changes, and `to_info_dict()` output.
