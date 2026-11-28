# Interaction map @ `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`

| surface | test refs | LOC | anchors |
|---|---:|---:|---|
| `command-dispatch` | 220 | 644 | `CliRunner.invoke`, `Group.invoke`, `Group.__init__`, `Context.invoke`, `Group.result_callback` |
| `type-conversion` | 132 | 906 | `Path.convert`, `File.convert`, `convert_type`, `_NumberRangeBase.convert`, `Path.__init__` |
| `help-rendering` | 59 | 756 | `Option.get_help_extra`, `HelpFormatter.write_usage`, `HelpFormatter.write_dl`, `format_filename`, `MissingParameter.format_message` |
| `testing-utils` | 42 | 385 | `CliRunner.isolation`, `CliRunner.isolated_filesystem`, `CliRunner.isolation._patched_pdb_init`, `CliRunner.__init__`, `Result.__init__` |
| `prompting` | 18 | 402 | `prompt`, `confirm`, `Option.prompt_for_value`, `pause`, `getchar` |
| `param-constraints` | 10 | 255 | `Parameter.handle_parse_result`, `Parameter.process_value`, `Command.parse_args`, `iter_params_for_processing`, `_OptionParser.parse_args` |
| `value-sources` | 7 | 478 | `Option.consume_value`, `Parameter.consume_value`, `Option.value_from_envvar`, `Parameter.resolve_envvar_value`, `_OptionParser._get_value_from_state` |
| `shell-completion` | 0 | 266 | `Command.shell_complete`, `_resolve_incomplete`, `shell_complete`, `Command._main_shell_completion`, `_is_incomplete_option` |
