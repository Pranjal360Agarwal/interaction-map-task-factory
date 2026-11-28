import pytest

import click


@pytest.mark.parametrize("value", ["0", "5", "50", "100"])
def test_aligned_values_accepted(value):
    t = click.IntRange(0, 100, step=5)
    assert t.convert(value, None, None) == int(value)


def test_misaligned_value_rejected(runner):
    @click.command()
    @click.option("--port", type=click.IntRange(8000, 8100, step=10))
    def cli(port):
        click.echo(port)

    result = runner.invoke(cli, ["--port", "8015"])
    assert result.exit_code == 2
    assert "8015 is not aligned to step 10 starting at 8000." in result.output

    result = runner.invoke(cli, ["--port", "8020"])
    assert result.exit_code == 0, result.output
    assert result.output.strip() == "8020"


def test_anchor_is_min():
    t = click.IntRange(3, 30, step=4)
    assert t.convert("7", None, None) == 7
    with pytest.raises(click.BadParameter, match="8 is not aligned to step 4 starting at 3."):
        t.convert("8", None, None)


def test_anchor_defaults_to_zero_without_min():
    t = click.IntRange(max=50, step=25)
    assert t.convert("-25", None, None) == -25
    with pytest.raises(click.BadParameter, match="starting at 0"):
        t.convert("10", None, None)


def test_step_without_bounds():
    t = click.IntRange(step=3)
    assert t.convert("-9", None, None) == -9
    with pytest.raises(click.BadParameter):
        t.convert("4", None, None)
    assert t._describe_range() == "step=3"


def test_out_of_range_message_takes_precedence():
    t = click.IntRange(0, 10, step=5)
    with pytest.raises(click.BadParameter, match=r"12 is not in the range 0<=x<=10, step=5\."):
        t.convert("12", None, None)


def test_clamp_snaps_to_last_aligned_value():
    t = click.IntRange(0, 100, step=7, clamp=True)
    assert t.convert("150", None, None) == 98
    assert t.convert("-4", None, None) == 0


def test_clamp_with_open_bounds():
    t = click.IntRange(0, 20, min_open=True, max_open=True, step=5, clamp=True)
    assert t.convert("-10", None, None) == 5
    assert t.convert("99", None, None) == 15


def test_clamp_does_not_fix_misaligned_in_range_values():
    t = click.IntRange(0, 100, step=7, clamp=True)
    with pytest.raises(click.BadParameter, match="not aligned to step 7"):
        t.convert("8", None, None)


@pytest.mark.parametrize("step", [0, -2, 1.5, True, "3"])
def test_invalid_step_raises(step):
    with pytest.raises(ValueError, match="'step' must be a positive integer."):
        click.IntRange(0, 10, step=step)


def test_step_one_accepts_everything_in_range():
    t = click.IntRange(0, 3, step=1)
    assert [t.convert(str(v), None, None) for v in range(4)] == [0, 1, 2, 3]


def test_describe_and_repr():
    t = click.IntRange(0, 100, step=5)
    assert t._describe_range() == "0<=x<=100, step=5"
    assert repr(t) == "<IntRange 0<=x<=100, step=5>"
    assert repr(click.IntRange(0, 100, step=5, clamp=True)) == (
        "<IntRange 0<=x<=100, step=5 clamped>"
    )


def test_describe_without_step_unchanged():
    assert click.IntRange(0, 100)._describe_range() == "0<=x<=100"
    assert click.IntRange(0, 100).step is None


def test_help_shows_step(runner):
    @click.command()
    @click.option("--size", type=click.IntRange(0, 64, step=8), show_default=True, default=16)
    def cli(size):
        pass

    result = runner.invoke(cli, ["--help"])
    assert "[default: 16; 0<=x<=64, step=8]" in result.output


def test_info_dict_includes_step_only_when_set():
    assert click.IntRange(0, 10, step=2).to_info_dict()["step"] == 2
    assert "step" not in click.IntRange(0, 10).to_info_dict()


def test_multiple_values_each_checked(runner):
    @click.command()
    @click.option("--n", type=click.IntRange(0, step=2), multiple=True)
    def cli(n):
        click.echo(",".join(map(str, n)))

    assert runner.invoke(cli, ["--n", "2", "--n", "4"]).output.strip() == "2,4"
    result = runner.invoke(cli, ["--n", "2", "--n", "3"])
    assert result.exit_code == 2
    assert "3 is not aligned to step 2 starting at 0." in result.output


def test_envvar_value_checked(runner):
    @click.command()
    @click.option("--workers", type=click.IntRange(1, 9, step=2), envvar="WORKERS")
    def cli(workers):
        click.echo(workers)

    assert runner.invoke(cli, [], env={"WORKERS": "5"}).output.strip() == "5"
    result = runner.invoke(cli, [], env={"WORKERS": "4"})
    assert result.exit_code == 2
    assert "4 is not aligned to step 2 starting at 1." in result.output
