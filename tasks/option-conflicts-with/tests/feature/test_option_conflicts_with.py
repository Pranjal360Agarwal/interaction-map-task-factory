import pytest

import click


def make_cli(**option_kwargs):
    @click.command()
    @click.option("--json", "as_json", is_flag=True, conflicts_with=["as_csv"])
    @click.option("--csv", "as_csv", is_flag=True)
    @click.option("--limit", type=int, default=10)
    def cli(as_json, as_csv, limit):
        click.echo(f"json={as_json} csv={as_csv} limit={limit}")

    return cli


def test_single_option_is_accepted(runner):
    result = runner.invoke(make_cli(), ["--json"])
    assert result.exit_code == 0, result.output
    assert "json=True csv=False" in result.output


def test_both_options_conflict(runner):
    result = runner.invoke(make_cli(), ["--json", "--csv"])
    assert result.exit_code == 2
    assert "Option '--json' cannot be used together with '--csv'." in result.output


def test_conflict_is_symmetric_regardless_of_order(runner):
    result = runner.invoke(make_cli(), ["--csv", "--json"])
    assert result.exit_code == 2
    assert "Option '--json' cannot be used together with '--csv'." in result.output


def test_conflicts_with_accepts_a_single_string(runner):
    @click.command()
    @click.option("--quiet", is_flag=True, conflicts_with="verbose")
    @click.option("--verbose", is_flag=True)
    def cli(quiet, verbose):
        click.echo("ok")

    result = runner.invoke(cli, ["--quiet", "--verbose"])
    assert result.exit_code == 2
    assert "Option '--quiet' cannot be used together with '--verbose'." in result.output
    assert cli.params[0].conflicts_with == ("verbose",)


def test_defaults_never_conflict(runner):
    @click.command()
    @click.option("--host", default="localhost", conflicts_with=["socket"])
    @click.option("--socket", default="/tmp/app.sock")
    def cli(host, socket):
        click.echo(f"{host} {socket}")

    result = runner.invoke(cli, [])
    assert result.exit_code == 0, result.output
    assert "localhost /tmp/app.sock" in result.output

    result = runner.invoke(cli, ["--socket", "/run/x.sock"])
    assert result.exit_code == 0, result.output


def test_default_map_never_conflicts(runner):
    @click.command(context_settings={"default_map": {"socket": "/run/y.sock"}})
    @click.option("--host", conflicts_with=["socket"])
    @click.option("--socket")
    def cli(host, socket):
        click.echo(f"{host} {socket}")

    result = runner.invoke(cli, ["--host", "example.org"])
    assert result.exit_code == 0, result.output
    assert "example.org /run/y.sock" in result.output


def test_environment_value_counts_as_given(runner):
    @click.command()
    @click.option("--host", conflicts_with=["socket"])
    @click.option("--socket", envvar="APP_SOCKET")
    def cli(host, socket):
        click.echo("ran")

    result = runner.invoke(
        cli, ["--host", "example.org"], env={"APP_SOCKET": "/run/z.sock"}
    )
    assert result.exit_code == 2
    assert "Option '--host' cannot be used together with '--socket'." in result.output


def test_error_hint_lists_all_option_strings(runner):
    @click.command()
    @click.option("-o", "--output", conflicts_with=["stdout"])
    @click.option("--stdout", is_flag=True)
    def cli(output, stdout):
        click.echo("ran")

    result = runner.invoke(cli, ["-o", "f.txt", "--stdout"])
    assert result.exit_code == 2
    assert (
        "Option '-o' / '--output' cannot be used together with '--stdout'."
        in result.output
    )


def test_negative_flag_counts_as_given(runner):
    @click.command()
    @click.option("--color/--no-color", default=True, conflicts_with=["plain"])
    @click.option("--plain", is_flag=True)
    def cli(color, plain):
        click.echo("ran")

    result = runner.invoke(cli, ["--no-color", "--plain"])
    assert result.exit_code == 2
    assert "cannot be used together with '--plain'" in result.output


def test_unknown_names_are_ignored(runner):
    @click.command()
    @click.option("--a", conflicts_with=["does_not_exist"])
    def cli(a):
        click.echo(f"a={a}")

    result = runner.invoke(cli, ["--a", "1"])
    assert result.exit_code == 0, result.output
    assert "a=1" in result.output


def test_callback_not_invoked_on_conflict(runner):
    calls = []

    @click.command()
    @click.option("--x", is_flag=True, conflicts_with=["y"])
    @click.option("--y", is_flag=True)
    def cli(x, y):
        calls.append((x, y))

    runner.invoke(cli, ["--x", "--y"])
    assert calls == []


def test_conflicts_with_argument(runner):
    @click.command()
    @click.option("--stdin", is_flag=True, conflicts_with=["path"])
    @click.argument("path", required=False)
    def cli(stdin, path):
        click.echo("ran")

    result = runner.invoke(cli, ["--stdin", "data.txt"])
    assert result.exit_code == 2
    assert "Option '--stdin' cannot be used together with '[PATH]'." in result.output

    assert runner.invoke(cli, ["--stdin"]).exit_code == 0
    assert runner.invoke(cli, ["data.txt"]).exit_code == 0


def test_default_attribute_is_empty_tuple():
    opt = click.Option(["--a"])
    assert opt.conflicts_with == ()


def test_conflict_in_subcommand(runner):
    @click.group()
    def cli():
        pass

    @cli.command()
    @click.option("--all", "all_", is_flag=True, conflicts_with=["name"])
    @click.option("--name")
    def rm(all_, name):
        click.echo("removed")

    result = runner.invoke(cli, ["rm", "--all", "--name", "x"])
    assert result.exit_code == 2
    assert "Usage: cli rm" in result.output
    assert "cannot be used together with '--name'" in result.output


def test_conflict_declared_on_later_option_is_found(runner):
    @click.command()
    @click.option("--a", is_flag=True, conflicts_with=["b"])
    @click.option("--b", is_flag=True)
    @click.option("--c", is_flag=True, conflicts_with=["d"])
    @click.option("--d", is_flag=True)
    def cli(a, b, c, d):
        click.echo("ran")

    result = runner.invoke(cli, ["--c", "--d"])
    assert result.exit_code == 2
    assert "Option '--c' cannot be used together with '--d'." in result.output


def test_unknown_name_does_not_hide_later_conflict(runner):
    @click.command()
    @click.option("--a", is_flag=True, conflicts_with=["nope", "b"])
    @click.option("--b", is_flag=True)
    def cli(a, b):
        click.echo("ran")

    result = runner.invoke(cli, ["--a", "--b"])
    assert result.exit_code == 2
    assert "Option '--a' cannot be used together with '--b'." in result.output
