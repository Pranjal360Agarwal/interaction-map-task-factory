# Add mutually exclusive options to Click: `conflicts_with`

Click CLIs often have options that make no sense together (`--json` vs `--csv`,
`--host` vs `--socket`). Today every application re-implements this check by
hand in its callback. Add first-class support to `click.Option`.

## API

`click.Option` (and therefore `@click.option(...)`) accepts a new keyword
argument `conflicts_with`:

- It accepts a single parameter name (`str`) or a sequence of names. Names are
  the *parameter names* (the Python identifier the value is stored under, i.e.
  `Parameter.name`), not option strings.
- The value is stored on the option as the attribute `conflicts_with`, always
  normalised to a `tuple[str, ...]`. When the argument is omitted the attribute
  is the empty tuple `()`.

## Behaviour

After all parameters of a command have been parsed and processed, and before
the command callback runs, Click must check every option that declares
`conflicts_with`:

1. A parameter counts as **given** only when its value came from the command
   line or from an environment variable (`ParameterSource.COMMANDLINE` or
   `ParameterSource.ENVIRONMENT`). Values from `default`, `default_map` or
   prompts never conflict.
2. If an option is given and any parameter named in its `conflicts_with` is
   also given, Click raises a `click.UsageError` (exit code 2, normal usage
   error output including the `Usage:` line) with exactly this message:

   `Option {A} cannot be used together with {B}.`

   where `{A}` is the declaring option's error hint and `{B}` the other
   parameter's error hint, both as returned by `Parameter.get_error_hint(ctx)`
   (e.g. `'--json'`, `'-o' / '--output'`, or `'[PATH]'` for an optional
   argument).
3. Declaring the conflict on one side is enough; it applies regardless of the
   order the options appear on the command line. The message always names the
   declaring option first.
4. When several conflicts exist, report the first one, scanning the command's
   parameters in declaration order and each option's `conflicts_with` in order.
5. The named parameter may be any parameter of the same command, including an
   argument or a boolean flag (a secondary `--no-x` flag counts as given).
6. Names that do not match any parameter of the command are ignored.
7. The check must not run during resilient parsing (e.g. shell completion).
8. It works the same in sub-commands of groups.

Existing behaviour of commands that do not use `conflicts_with` must not change,
and `Option.to_info_dict()` output must not change.

## Example

```python
@click.command()
@click.option("--json", "as_json", is_flag=True, conflicts_with="as_csv")
@click.option("--csv", "as_csv", is_flag=True)
def export(as_json, as_csv): ...
```

```
$ export --csv --json
Usage: export [OPTIONS]
Try 'export --help' for help.

Error: Option '--json' cannot be used together with '--csv'.
```
