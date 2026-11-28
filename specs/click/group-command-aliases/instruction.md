# Add sub-command aliases to Click groups

Users want short names for sub-commands (`tool ls` for `tool list-items`,
`git co` for `git checkout`). Add alias support to `click.Command` and
`click.Group`.

## API

- `click.Command.__init__` accepts a new keyword argument `aliases`: a single
  string or a sequence of strings. It is stored as the attribute `aliases`,
  normalised to a `tuple[str, ...]`; the default is `()`.
- Because the decorators forward keyword arguments, `@click.command(aliases=...)`,
  `@click.group(aliases=...)`, `@group.command(aliases=...)` and
  `@group.group(aliases=...)` all work.

## Resolution

- `Group.get_command(ctx, name)` returns the registered command whose
  registered name equals `name`; if there is none, it returns the first
  registered command (in registration order) that lists `name` in its
  `aliases`; otherwise `None`. A registered name always wins over an alias.
- `Group.list_commands(ctx)` is unchanged: it lists only registered names.
- Invoking a sub-command through an alias behaves exactly like invoking it by
  its name. In particular `ctx.invoked_subcommand` and the sub-context's
  `info_name` are the command's `name`, not the alias, so usage lines and
  `ctx.command_path` show the real name (e.g. `Usage: cli remove [OPTIONS] NAME`).
- Invoking by a registered name is unchanged: if a command was registered under
  a different name (`group.add_command(cmd, name="nick")`), invoking `nick`
  keeps `nick` as `ctx.invoked_subcommand`; only alias lookups map to `cmd.name`.
- Aliases work in nested groups, in chained groups (`chain=True`), and through
  `click.CommandCollection` sources.
- Unknown names still raise the existing `No such command '...'.` error.

## Registration rules

`Group.add_command(cmd, name=None)` must raise `ValueError` (and not register
the command) when:

- one of `cmd.aliases` equals the registered name of another command in the
  group, or equals an alias of another command in the group, or
- the name being registered equals an alias of another command in the group.

The error message must include the conflicting name quoted with `repr()`
(e.g. `'ls'`). Re-registering a command under the same name it already has
(replacing it) is allowed.

## Help output

In a group's `Commands:` section, a command with aliases is listed as
`name (alias1, alias2)` followed by its short help, e.g.

```
Commands:
  list-items (ls, l)  List all items.
  remove (rm)         Remove an item.
  status              Show status.
```

Commands without aliases are listed exactly as before. Hidden commands remain
hidden (their aliases still resolve). Aliases are not offered by shell
completion, and `Command.to_info_dict()` output must not change.
