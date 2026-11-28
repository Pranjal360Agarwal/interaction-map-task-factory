import pytest

import click


def make_cli(**kwargs):
    kwargs.setdefault("envvar", "APP_TOKEN")

    @click.command()
    @click.option("--token", envvar_file=True, **kwargs)
    @click.pass_context
    def cli(ctx, token):
        source = ctx.get_parameter_source("token")
        click.echo(f"token={token!r} source={source.name}")

    return cli


def test_reads_value_from_file(runner, tmp_path):
    secret = tmp_path / "token"
    secret.write_text("s3cr3t\n")
    result = runner.invoke(make_cli(), [], env={"APP_TOKEN_FILE": str(secret)})
    assert result.exit_code == 0, result.output
    assert "token='s3cr3t' source=ENVIRONMENT" in result.output


def test_only_one_trailing_newline_stripped(runner, tmp_path):
    secret = tmp_path / "token"
    secret.write_bytes(b"  multi\nline\n\n")
    result = runner.invoke(make_cli(), [], env={"APP_TOKEN_FILE": str(secret)})
    assert "token='  multi\\nline\\n'" in result.output


def test_crlf_stripped(runner, tmp_path):
    secret = tmp_path / "token"
    secret.write_bytes(b"abc\r\n")
    result = runner.invoke(make_cli(), [], env={"APP_TOKEN_FILE": str(secret)})
    assert "token='abc'" in result.output


def test_direct_envvar_wins_over_file(runner, tmp_path):
    secret = tmp_path / "token"
    secret.write_text("from-file")
    result = runner.invoke(
        make_cli(), [], env={"APP_TOKEN": "direct", "APP_TOKEN_FILE": str(secret)}
    )
    assert "token='direct'" in result.output


def test_command_line_wins_over_file(runner, tmp_path):
    secret = tmp_path / "token"
    secret.write_text("from-file")
    result = runner.invoke(
        make_cli(), ["--token", "cli"], env={"APP_TOKEN_FILE": str(secret)}
    )
    assert "token='cli' source=COMMANDLINE" in result.output


def test_disabled_by_default(runner, tmp_path):
    secret = tmp_path / "token"
    secret.write_text("from-file")

    @click.command()
    @click.option("--token", envvar="APP_TOKEN")
    def cli(token):
        click.echo(f"token={token!r}")

    result = runner.invoke(cli, [], env={"APP_TOKEN_FILE": str(secret)})
    assert "token=None" in result.output
    assert cli.params[0].envvar_file is False


def test_candidates_checked_in_order(runner, tmp_path):
    first = tmp_path / "first"
    first.write_text("first-file")
    cli = make_cli(envvar=["PRIMARY", "SECONDARY"])

    result = runner.invoke(
        cli, [], env={"PRIMARY_FILE": str(first), "SECONDARY": "second-direct"}
    )
    assert "token='first-file'" in result.output

    result = runner.invoke(cli, [], env={"SECONDARY": "second-direct"})
    assert "token='second-direct'" in result.output


def test_auto_envvar_prefix_supports_file(runner, tmp_path):
    secret = tmp_path / "pw"
    secret.write_text("hunter2\n")

    @click.command()
    @click.option("--password", envvar_file=True)
    def cli(password):
        click.echo(f"password={password}")

    result = runner.invoke(
        cli,
        [],
        auto_envvar_prefix="MYAPP",
        env={"MYAPP_PASSWORD_FILE": str(secret)},
    )
    assert result.output.strip() == "password=hunter2"


def test_missing_file_is_usage_error(runner, tmp_path):
    missing = tmp_path / "nope"
    result = runner.invoke(make_cli(), [], env={"APP_TOKEN_FILE": str(missing)})
    assert result.exit_code == 2
    assert f"Could not read file '{missing}' from environment variable APP_TOKEN_FILE" in (
        result.output
    )
    assert "Invalid value for '--token'" in result.output


def test_empty_file_treated_as_unset(runner, tmp_path):
    empty = tmp_path / "empty"
    empty.write_text("\n")
    result = runner.invoke(
        make_cli(envvar=["A", "B"], default="dflt"),
        [],
        env={"A_FILE": str(empty), "B": "from-b"},
    )
    assert "token='from-b'" in result.output

    result = runner.invoke(
        make_cli(default="dflt"), [], env={"APP_TOKEN_FILE": str(empty)}
    )
    assert "token='dflt' source=DEFAULT" in result.output


def test_value_goes_through_type_conversion(runner, tmp_path):
    f = tmp_path / "n"
    f.write_text("42\n")

    @click.command()
    @click.option("--n", type=int, envvar="N", envvar_file=True)
    def cli(n):
        click.echo(repr(n))

    assert runner.invoke(cli, [], env={"N_FILE": str(f)}).output.strip() == "42"


def test_multiple_values_split_from_file(runner, tmp_path):
    f = tmp_path / "hosts"
    f.write_text("a b c\n")

    @click.command()
    @click.option("--host", multiple=True, envvar="HOSTS", envvar_file=True)
    def cli(host):
        click.echo(",".join(host))

    assert runner.invoke(cli, [], env={"HOSTS_FILE": str(f)}).output.strip() == "a,b,c"


def test_help_lists_file_variables(runner):
    cli = make_cli(envvar=["A", "B"], show_envvar=True)
    out = runner.invoke(cli, ["--help"]).output
    assert "env var: A, A_FILE, B, B_FILE" in out


def test_flag_from_file(runner, tmp_path):
    f = tmp_path / "flag"
    f.write_text("true\n")

    @click.command()
    @click.option("--debug", is_flag=True, envvar="DEBUG", envvar_file=True)
    def cli(debug):
        click.echo(repr(debug))

    assert runner.invoke(cli, [], env={"DEBUG_FILE": str(f)}).output.strip() == "True"


def test_auto_envvar_file_respects_allow_from_autoenv(runner, tmp_path):
    secret = tmp_path / "pw"
    secret.write_text("hunter2\n")

    @click.command()
    @click.option("--password", envvar_file=True, allow_from_autoenv=False)
    def cli(password):
        click.echo(f"password={password}")

    result = runner.invoke(
        cli, [], auto_envvar_prefix="MYAPP", env={"MYAPP_PASSWORD_FILE": str(secret)}
    )
    assert result.output.strip() == "password=None"


def test_missing_file_reason_is_strerror(runner, tmp_path):
    missing = tmp_path / "nope"
    result = runner.invoke(make_cli(), [], env={"APP_TOKEN_FILE": str(missing)})
    assert (
        "from environment variable APP_TOKEN_FILE: No such file or directory\n"
        in result.output
    )
