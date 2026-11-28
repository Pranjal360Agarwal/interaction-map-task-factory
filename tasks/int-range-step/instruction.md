# Add a `step` constraint to `click.IntRange`

Some integer options only accept values on a grid: ports in tens, sizes in
multiples of 8, percentages in steps of 5. Extend `click.IntRange` with an
optional `step`.

## API

`click.IntRange(min=None, max=None, min_open=False, max_open=False, clamp=False, step=None)`

- `step` must be `None` or a positive `int` (`bool` is not accepted). Anything
  else (0, negatives, floats, strings, `True`) raises
  `ValueError("'step' must be a positive integer.")` from the constructor.
- The value is available as the attribute `step` (`None` when not set).
- `click.FloatRange` is unchanged.

## Validation

- The **anchor** of the grid is `min` when `min` is set, otherwise `0`.
  A value is aligned when `(value - anchor) % step == 0`. (Open bounds do not
  move the anchor.)
- The existing range check runs first and keeps its message, so an
  out-of-range value without `clamp` fails with
  `"{value} is not in the range {range}."` (where `{range}` is the new
  description below).
- A value that is in range but not aligned fails (as a normal `BadParameter`,
  exit code 2 from the CLI) with exactly:
  `"{value} is not aligned to step {step} starting at {anchor}."`
- With `clamp=True`, an out-of-range value is clamped to the nearest *aligned*
  value inside the range: below the range it snaps up to the first aligned
  value that is `>= min` (or `> min` when `min_open`); above the range it snaps
  down to the last aligned value `<= max` (or `< max` when `max_open`).
  Example: `IntRange(0, 100, step=7, clamp=True)` converts `150` to `98` and
  `-4` to `0`. Clamping never "fixes" an in-range misaligned value; that still
  fails.
- Values from the environment and each value of `multiple=True` options are
  validated the same way.

## Description, repr, info dict

- `_describe_range()` (used for the `[...]` range hint in `--help` and in
  the out-of-range error) appends `, step={step}` when a step is set:
  `0<=x<=100, step=5`. With no bounds at all it returns just `step=3`.
  Without a step it is unchanged.
- `repr()` uses that description: `<IntRange 0<=x<=100, step=5>`, and
  `<IntRange 0<=x<=100, step=5 clamped>` with `clamp=True`.
- `to_info_dict()` includes a `"step"` key only when a step is set.
  Without a step, the info dict is unchanged.

Help example for `@click.option("--size", type=click.IntRange(0, 64, step=8), default=16, show_default=True)`:

```
  --size INTEGER RANGE  [default: 16; 0<=x<=64, step=8]
```
