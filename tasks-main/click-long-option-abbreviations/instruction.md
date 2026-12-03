# Opt-in prefix matching for long option abbreviations

## Context

Users coming from argparse expect `--verb` to be accepted as `--verbose`, but Click rejects any non-exact long option with `No such option`. CLI authors want an opt-in context setting that resolves unambiguous prefixes of long options to the full option. Ambiguous prefixes should give a clear usage error, and nothing should change for apps that don't enable the setting.

## Requirements

R1. `Context` gains an `allow_option_abbreviations` setting. It can be passed to the `Context` constructor or set through `Command.context_settings` / `@click.command(context_settings={...})`. If not given (`None`), a child context inherits the parent's value, and a root context uses `False`. An explicit `True`/`False` on a child overrides the inherited value. The resolved value is exposed as the `bool` attribute `ctx.allow_option_abbreviations`. When the setting is `False`, parsing behaves exactly as before. In particular, an abbreviated token still produces the existing `NoSuchOption` error, with its existing message and suggestions.
R2. When enabled, prefix matching applies only to command-line tokens that start with `--` and have at least one character after the `--`. The bare `--` end-of-options marker is unchanged. A token's option-name part is the whole token, or the text before the first `=` for the `--name=value` form. That part is first normalized with `Context.token_normalize_func`, if one is set, as it already is today. If the normalized name exactly equals a registered option name, that option is used, and no prefix matching happens. An exact match always wins over prefix matches. For example, with both `--name` and `--names` registered, `--name` resolves to `--name`.
R3. If there is no exact match, the normalized name is compared against every long option name registered on the command currently being parsed. A long option name is any declared name starting with `--`. This includes secondary boolean-flag names such as `--no-color`, every alias of an option, and the automatic help option's names. If exactly one such name starts with the given prefix, the token is treated exactly as if that full name had been typed. This applies to both the plain form (`--verb`) and the `--verb=value` form (`--vers=x`). Taking a following value, `nargs`, flag constants, `count`, `multiple` and error messages all behave as for the full name. For example, an abbreviated flag given `=value` fails with `Option '--verbose' does not take a value.`, using the resolved full name.
R4. If two or more registered long option names start with the prefix, parsing fails with a `click.BadOptionUsage`. This happens even when the names belong to the same option, such as aliases `--color` and `--colour`. The exception's `option_name` is the normalized option-name part of the token. Its message is exactly `Option '<name>' is ambiguous (possible options: <candidates>).`. `<candidates>` lists the matching full names, de-duplicated, sorted alphabetically and joined by `, `. In standalone mode this is a usage error: exit code 2, and the last output line is `Error: Option '--ver' is ambiguous (possible options: --verbose, --version).`. This error is raised even when `ignore_unknown_options` is enabled. Like other usage errors, it is suppressed during resilient parsing.
R5. If no registered long option name starts with the prefix, the existing behaviour is unchanged. This means `NoSuchOption` with its current message and suggestions, or, with `ignore_unknown_options` enabled, the token is kept in the leftover args as today.
R6. Short options (e.g. `-v`, `-vx`, `-ofile`) are never prefix-matched. Tokens that do not start with `--` (e.g. single-dash words like `-verb`, or custom prefixes like `+w`, `/debug`, `++foo`) are never prefix-matched. Registered option names that do not start with `--` are never offered as candidates. Prefix matching only considers options of the command whose arguments are being parsed. Options of a parent group are not candidates for a subcommand's tokens, and subcommand name resolution is unaffected.

## Interface

```
New keyword argument on `click.Context.__init__`: `allow_option_abbreviations: bool | None = None`, which is also accepted as a `context_settings` key. New instance attribute `click.Context.allow_option_abbreviations: bool`. It is inherited from the parent context when not given, and is `False` for a root context. Ambiguity errors are raised as the existing `click.BadOptionUsage` (a `UsageError`, exit code 2). No other public API changes.
```

## Examples (normative)

```
@click.command(context_settings={"allow_option_abbreviations": True})
@click.option("--verbose", is_flag=True)
@click.option("--version-file")
@click.option("--name")
@click.option("--names")
@click.option("--color/--no-color", default=True)
def cli(verbose, version_file, name, names, color): ...

- `cli --verb` -> verbose=True
- `cli --vers=a.txt` -> version_file='a.txt'
- `cli --version a.txt` -> version_file='a.txt' (only `--version-file` starts with `--version`)
- `cli --no` -> color=False (resolves to `--no-color`)
- `cli --name x` -> name='x' (exact match wins over `--names`)
- `cli --nam x` -> exit code 2, last line `Error: Option '--nam' is ambiguous (possible options: --name, --names).`
- `cli --ver` -> exit code 2, last line `Error: Option '--ver' is ambiguous (possible options: --verbose, --version-file).`
- `cli --verb=1` -> exit code 2, error `Option '--verbose' does not take a value.`
- `cli --zzz` -> unchanged `No such option` error
- `cli --he` -> prints help (resolves to `--help`)
- With `token_normalize_func=str.lower` also set, `cli --VERB` -> verbose=True
- Same command without the setting: `cli --verb` -> unchanged `No such option` error, exit code 2

Inheritance: for a `@click.group(context_settings={"allow_option_abbreviations": True})` with a subcommand that has `--force`, `group sub --fo` resolves to `--force`.
```

## Out of scope

No prefix matching for short options, single-dash long options, or custom-prefix options. No abbreviation of subcommand names or `Choice` values. No changes to help output, shell completion, `Context.to_info_dict`, or the existing `NoSuchOption` messages and suggestions. No change in behaviour when the setting is disabled, which is the default.
