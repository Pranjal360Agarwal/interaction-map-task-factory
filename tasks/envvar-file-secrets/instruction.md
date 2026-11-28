# Support `<NAME>_FILE` environment variables for Click options

Container platforms (Docker/Kubernetes secrets) pass secrets as files and
expose the path in a `<NAME>_FILE` environment variable, e.g.
`DB_PASSWORD_FILE=/run/secrets/db_password`. Add opt-in support for this
convention to `click.Option`.

## API

`click.Option` accepts a new keyword argument `envvar_file: bool = False`,
stored as the attribute `envvar_file`. When it is false, behaviour is exactly
as today (a `<NAME>_FILE` variable is ignored).

## Resolution when `envvar_file=True`

1. Build the list of candidate variable names in order: the option's `envvar`
   (a string or each item of a list), followed by the automatic name
   `{auto_envvar_prefix}_{NAME}` when `auto_envvar_prefix` is set and
   `allow_from_autoenv` is true (the same name Click already uses).
2. For each candidate `NAME`, in order:
   - if `NAME` is set to a non-empty value, use it;
   - else if `NAME_FILE` is set to a non-empty path, read that file as UTF-8
     text, remove exactly one trailing line ending (`"\r\n"` or `"\n"`, nothing
     else is stripped), and use the content if it is non-empty;
   - an empty file (after removing the line ending) counts as unset, so the
     search continues with the next candidate.
   So `PRIMARY_FILE` is preferred over `SECONDARY` when the list is
   `["PRIMARY", "SECONDARY"]`.
3. If no candidate yields a value, the option falls back to its default as
   usual.
4. A value obtained from a file is treated exactly like an environment value:
   `ctx.get_parameter_source(name)` is `ParameterSource.ENVIRONMENT`; command
   line values still win; the value goes through normal type conversion,
   `multiple`/`nargs` splitting and flag interpretation (`"true"` enables a
   boolean flag).
5. If the file cannot be read, fail with a `click.BadParameter` for this option
   (exit code 2, the usual `Invalid value for '--opt': ...` output) whose
   message is:
   `Could not read file '{path}' from environment variable {NAME}_FILE: {reason}`
   where `{reason}` is the OS error's `strerror`.

## Help

With `show_envvar=True`, the `env var:` hint in `--help` lists each candidate
followed by its file variant: `env var: A, A_FILE, B, B_FILE`. Without
`envvar_file`, the hint is unchanged. `Option.to_info_dict()` output must not
change.
