import pytest

import click


def test_examples_section_rendered(runner):
    @click.command(
        examples=[
            ("{prog} --dry-run", "Preview what would be synced."),
            "{prog} --force",
        ]
    )
    @click.option("--dry-run", is_flag=True)
    @click.option("--force", is_flag=True)
    def sync(dry_run, force):
        """Synchronize files."""

    result = runner.invoke(sync, ["--help"])
    assert result.exit_code == 0
    assert (
        "Examples:\n"
        "  $ sync --dry-run\n"
        "      Preview what would be synced.\n"
        "  $ sync --force\n"
    ) in result.output


def test_examples_after_options_before_epilog(runner):
    @click.command(examples=["{prog} go"], epilog="See the docs.")
    @click.option("--x")
    def cli(x):
        """Main help."""

    out = runner.invoke(cli, ["--help"]).output
    assert out.index("Options:") < out.index("Examples:") < out.index("See the docs.")
    assert out.index("Main help.") < out.index("Examples:")


def test_no_section_without_examples(runner):
    @click.command()
    def cli():
        pass

    assert "Examples" not in runner.invoke(cli, ["--help"]).output
    assert cli.examples == []


def test_empty_list_renders_nothing(runner):
    @click.command(examples=[])
    def cli():
        pass

    assert "Examples" not in runner.invoke(cli, ["--help"]).output


def test_prog_uses_full_command_path(runner):
    @click.group()
    def tool():
        pass

    @tool.group()
    def remote():
        pass

    @remote.command(examples=[("{prog} origin https://x", "Add a remote.")])
    @click.argument("name")
    @click.argument("url")
    def add(name, url):
        pass

    out = runner.invoke(tool, ["remote", "add", "--help"]).output
    assert "  $ tool remote add origin https://x\n" in out


def test_group_examples_after_commands(runner):
    @click.group(examples=["{prog} init", ("{prog} build --release", "Build it.")])
    def cli():
        pass

    @cli.command()
    def init():
        pass

    out = runner.invoke(cli, ["--help"]).output
    assert out.index("Commands:") < out.index("Examples:")
    assert "  $ cli init\n  $ cli build --release\n      Build it.\n" in out


def test_long_command_not_wrapped(runner):
    long_cmd = "{prog} " + " ".join(f"--opt{i} value{i}" for i in range(15))

    @click.command(examples=[long_cmd])
    def cli():
        pass

    out = runner.invoke(cli, ["--help"], terminal_width=40).output
    assert "  $ " + long_cmd.replace("{prog}", "cli") + "\n" in out


def test_long_description_wrapped_and_indented(runner):
    desc = " ".join(["word"] * 30)

    @click.command(examples=[("{prog}", desc)])
    def cli():
        pass

    formatter = click.HelpFormatter(width=40)
    with click.Context(cli, info_name="cli") as ctx:
        cli.format_examples(ctx, formatter)
    lines = formatter.getvalue().splitlines()
    assert lines[0] == "Examples:"
    assert lines[1] == "  $ cli"
    body = lines[2:]
    assert len(body) > 1
    assert all(line.startswith("      word") for line in body)
    assert all(len(line) <= 40 for line in body)


def test_examples_attribute_normalized():
    cmd = click.Command("c", examples=["a", ("b", "desc")])
    assert cmd.examples == [("a", None), ("b", "desc")]


@pytest.mark.parametrize(
    "bad", [[("only-one",)], [("a", "b", "c")], [123], [("a", 5)], [["a", "b"]]]
)
def test_invalid_examples_raise(bad):
    with pytest.raises(TypeError, match="Each example must be a string"):
        click.Command("c", examples=bad)


def test_literal_braces_preserved(runner):
    @click.command(examples=["{prog} --fmt '{name}'"])
    def cli():
        pass

    assert "$ cli --fmt '{name}'" in runner.invoke(cli, ["--help"]).output


def test_examples_not_shown_in_short_help_or_usage_errors(runner):
    @click.group()
    def cli():
        pass

    @cli.command(examples=["{prog} --n 1"])
    @click.option("--n", type=int, required=True)
    def run(n):
        """Run things."""

    top = runner.invoke(cli, ["--help"]).output
    assert "Examples" not in top
    err = runner.invoke(cli, ["run"]).output
    assert "Examples" not in err
