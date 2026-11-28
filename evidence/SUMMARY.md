# Factory run: click @ `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` (8.5.1)

Source: `seed`, accepted 5/5, 224s.

## Validation matrix

| task | mode | nop reward | oracle reward | f2p | p2p | mutation score | status |
|---|---|---:|---:|---:|---:|---:|---|
| command-usage-examples | local | 0.0 | 1.0 | 16 | 2433 | 7/7 (1.0) | PASS |
| envvar-file-secrets | local | 0.0 | 1.0 | 16 | 2433 | 14/15 (0.933) | PASS |
| group-command-aliases | local | 0.0 | 1.0 | 22 | 2433 | 12/12 (1.0) | PASS |
| int-range-step | local | 0.0 | 1.0 | 24 | 2433 | 15/15 (1.0) | PASS |
| option-conflicts-with | local | 0.0 | 1.0 | 16 | 2433 | 8/8 (1.0) | PASS |

## Variation

| task A | task B | symbol Jaccard | text Jaccard |
|---|---|---:|---:|
| command-usage-examples | envvar-file-secrets | 0.0 | 0.148 |
| command-usage-examples | group-command-aliases | 0.25 | 0.201 |
| command-usage-examples | int-range-step | 0.0 | 0.106 |
| command-usage-examples | option-conflicts-with | 0.0 | 0.171 |
| envvar-file-secrets | group-command-aliases | 0.0 | 0.167 |
| envvar-file-secrets | int-range-step | 0.0 | 0.136 |
| envvar-file-secrets | option-conflicts-with | 0.167 | 0.207 |
| group-command-aliases | int-range-step | 0.0 | 0.124 |
| group-command-aliases | option-conflicts-with | 0.0 | 0.186 |
| int-range-step | option-conflicts-with | 0.0 | 0.133 |

Touched symbols per task:

- **command-usage-examples**: `Command`, `Command.__init__`, `Command.format_help`, `Command.to_info_dict`
- **envvar-file-secrets**: `Option.__init__`, `Option.get_help_extra`, `Option.resolve_envvar_value`, `Option.value_from_envvar`
- **group-command-aliases**: `Command.__init__`, `Command.to_info_dict`, `Group.add_command`, `Group.format_commands`, `Group.get_command`, `Group.resolve_command`
- **int-range-step**: `IntRange._clamp`
- **option-conflicts-with**: `Command.invoke`, `Command.parse_args`, `Option.__init__`
