import pytest

import click


def make_cli():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["ls", "l"])
    def list_items():
        """List all items."""
        ctx = click.get_current_context()
        click.echo(f"listing as {ctx.info_name}")

    @cli.command(aliases="rm")
    @click.argument("name")
    def remove(name):
        """Remove an item."""
        click.echo(f"removed {name}")

    @cli.command()
    def status():
        """Show status."""
        click.echo("status ok")

    return cli


def test_canonical_name_still_works(runner):
    result = runner.invoke(make_cli(), ["list-items"])
    assert result.exit_code == 0, result.output
    assert "listing as list-items" in result.output


@pytest.mark.parametrize("alias", ["ls", "l"])
def test_alias_invokes_command(runner, alias):
    result = runner.invoke(make_cli(), [alias])
    assert result.exit_code == 0, result.output
    assert "listing as list-items" in result.output


def test_alias_passes_arguments(runner):
    result = runner.invoke(make_cli(), ["rm", "foo"])
    assert result.exit_code == 0, result.output
    assert "removed foo" in result.output


def test_single_string_alias_is_normalized():
    cli = make_cli()
    assert cli.commands["remove"].aliases == ("rm",)
    assert cli.commands["list-items"].aliases == ("ls", "l")
    assert cli.commands["status"].aliases == ()


def test_get_command_resolves_alias():
    cli = make_cli()
    with click.Context(cli) as ctx:
        assert cli.get_command(ctx, "ls") is cli.commands["list-items"]
        assert cli.get_command(ctx, "nope") is None


def test_list_commands_only_contains_registered_names():
    cli = make_cli()
    with click.Context(cli) as ctx:
        assert cli.list_commands(ctx) == ["list-items", "remove", "status"]


def test_help_shows_aliases(runner):
    result = runner.invoke(make_cli(), ["--help"])
    assert result.exit_code == 0
    assert "list-items (ls, l)  List all items." in result.output
    assert "remove (rm)" in result.output
    assert "Remove an item." in result.output
    assert "status ()" not in result.output
    assert "  status " in result.output


def test_invoked_subcommand_is_canonical_name(runner):
    seen = []

    @click.group(invoke_without_command=True)
    @click.pass_context
    def cli(ctx):
        seen.append(ctx.invoked_subcommand)

    @cli.command(aliases=["co"])
    def checkout():
        pass

    result = runner.invoke(cli, ["co"])
    assert result.exit_code == 0, result.output
    assert seen == ["checkout"]


def test_usage_of_aliased_subcommand_uses_canonical_name(runner):
    result = runner.invoke(make_cli(), ["rm"])
    assert result.exit_code == 2
    assert "Usage: cli remove [OPTIONS] NAME" in result.output


def test_registered_name_takes_precedence_over_alias(runner):
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["st"])
    def start():
        click.echo("start")

    cli.add_command(click.Command("stop", callback=lambda: click.echo("stop")))

    with click.Context(cli) as ctx:
        assert cli.get_command(ctx, "st") is cli.commands["start"]
        assert cli.get_command(ctx, "stop") is cli.commands["stop"]


def test_alias_colliding_with_command_name_raises():
    cli = make_cli()
    with pytest.raises(ValueError, match="'status'"):
        cli.add_command(click.Command("state", aliases=["status"]))


def test_alias_colliding_with_other_alias_raises():
    cli = make_cli()
    with pytest.raises(ValueError, match="'ls'"):
        cli.add_command(click.Command("lookup", aliases=["ls"]))


def test_name_colliding_with_alias_raises():
    cli = make_cli()
    with pytest.raises(ValueError, match="'rm'"):
        cli.add_command(click.Command("rm"))


def test_reregistering_same_name_is_allowed():
    cli = make_cli()
    replacement = click.Command("status", aliases=["s"])
    cli.add_command(replacement)
    assert cli.commands["status"] is replacement


def test_unknown_command_error_unchanged(runner):
    result = runner.invoke(make_cli(), ["lst"])
    assert result.exit_code == 2
    assert "No such command 'lst'." in result.output


def test_aliases_in_nested_group(runner):
    @click.group()
    def cli():
        pass

    @cli.group(aliases=["cfg"])
    def config():
        pass

    @config.command(aliases=["g"])
    def get():
        ctx = click.get_current_context()
        click.echo(ctx.command_path)

    result = runner.invoke(cli, ["cfg", "g"])
    assert result.exit_code == 0, result.output
    assert result.output.strip() == "cli config get"


def test_aliases_work_with_chain(runner):
    @click.group(chain=True)
    def cli():
        pass

    @cli.command(aliases=["b"])
    def build():
        click.echo("build")

    @cli.command(aliases=["t"])
    def test():
        click.echo("test")

    result = runner.invoke(cli, ["b", "t"])
    assert result.exit_code == 0, result.output
    assert result.output.splitlines() == ["build", "test"]


def test_command_collection_resolves_source_aliases(runner):
    source = make_cli()
    collection = click.CommandCollection(sources=[source])
    result = runner.invoke(collection, ["ls"])
    assert result.exit_code == 0, result.output
    assert "listing as list-items" in result.output


def test_hidden_command_alias_not_shown_but_works(runner):
    @click.group()
    def cli():
        pass

    @cli.command(hidden=True, aliases=["dbg"])
    def debug():
        click.echo("debug")

    help_result = runner.invoke(cli, ["--help"])
    assert "dbg" not in help_result.output
    assert runner.invoke(cli, ["dbg"]).output.strip() == "debug"


def test_replacing_command_still_checks_alias_collisions():
    cli = make_cli()
    with pytest.raises(ValueError, match="'rm'"):
        cli.add_command(click.Command("list-items", aliases=["rm"]))


def test_invoking_by_registered_nickname_keeps_that_name(runner):
    seen = []

    @click.group(invoke_without_command=True)
    @click.pass_context
    def cli(ctx):
        seen.append(ctx.invoked_subcommand)

    cli.add_command(click.Command("real-name", aliases=["rn"]), name="nick")

    assert runner.invoke(cli, ["nick"]).exit_code == 0
    assert runner.invoke(cli, ["rn"]).exit_code == 0
    assert seen == ["nick", "real-name"]
