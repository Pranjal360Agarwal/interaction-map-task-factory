# Add an "Examples" section to Click help pages

CLI authors currently paste usage examples into the epilog by hand, with
hard-coded program names and fragile `\b` markers. Add structured examples to
`click.Command`.

## API

- `click.Command.__init__` (and so every command/group decorator) accepts a
  keyword argument `examples`: a sequence whose items are either a command
  string, or a 2-tuple `(command, description)` of strings.
- Stored as the attribute `examples`: a `list` of `(command, description)`
  tuples, where `description` is `None` for plain-string items. Default `[]`.
- Any other item type (wrong tuple length, non-string parts, lists, numbers)
  raises `TypeError` from the constructor with a message starting with
  `Each example must be a string`.
- New method `Command.format_examples(ctx, formatter)` writes the section;
  `Command.format_help` calls it after `format_options` and before
  `format_epilog`. (For groups the Commands list is part of `format_options`,
  so examples come after the Commands section.)

## Rendering

When `examples` is empty nothing is written. Otherwise the section looks like:

```
Examples:
  $ tool remote add origin https://x
      Add a remote.
  $ tool remote add --help
```

- Heading `Examples:` using the formatter's normal section handling
  (`formatter.section`), so it is preceded by a blank line like other sections.
- Each example line is the current indentation, then `$ `, then the command.
  The command is never wrapped, regardless of terminal width.
- The literal text `{prog}` in a command is replaced by `ctx.command_path`
  (e.g. `tool remote add` for a nested command). No other formatting is
  applied: other braces such as `'{name}'` are kept verbatim.
- If there is a description, it is written with `formatter.write_text` two
  indentation levels deeper than the `$` line (6 spaces with default
  settings), dedented with `inspect.cleandoc` and wrapped to the formatter
  width.
- Examples appear only in that command's own `--help` page: not in a parent
  group's command list, not in short help, and not in usage-error output.
- `Command.to_info_dict()` output must not change.
