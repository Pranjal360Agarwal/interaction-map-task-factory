# Validation evidence

Run: `taskfactory run --source seed --specs specs/click --count 5`
(local mode, macOS, Python 3.14, pytest 9.2.0). Base: click `8.5.1` =
`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`. Upstream HEAD checked for novelty:
`08b803cf32ce`.

## Matrix

| task | nop reward | oracle reward | fail_to_pass | pass_to_pass | p2p failures | mutants killed |
|---|---:|---:|---:|---:|---:|---:|
| command-usage-examples | 0.0 | 1.0 | 16 | 2433 | 0 / 0 | 7/7 (1.00) |
| envvar-file-secrets | 0.0 | 1.0 | 16 | 2433 | 0 / 0 | 14/15 (0.93) |
| group-command-aliases | 0.0 | 1.0 | 22 | 2433 | 0 / 0 | 12/12 (1.00) |
| int-range-step | 0.0 | 1.0 | 24 | 2433 | 0 / 0 | 15/15 (1.00) |
| option-conflicts-with | 0.0 | 1.0 | 16 | 2433 | 0 / 0 | 8/8 (1.00) |

For nop, every feature test fails and every regression test passes, so the
reward is 0.0 because the feature is missing, not because something broke.
Raw files are in `evidence/<task>/`: `validation.json` (matrix + every mutant
with its status), `nop/` and `oracle/` (`grading.json`, `pytest.log`,
per-test outcomes, `reward.txt`). Batch artefacts are in `evidence/run-log.json`
(every gate event with timing), `evidence/variation.md` and
`evidence/interaction-map.md`. The factory's own unit tests (`pytest`, 7
tests) cover the reward rule, test-tampering protection, bundle parsing and
the mutation generator.

## Not verified here

- **Harbor + Docker runs.** The development machine had no Docker, so
  `harbor run -a nop/-a oracle` wasn't executed. To reproduce:
  `pip install "harbor==0.25.*" && taskfactory validate tasks/* --harbor`.
  That runs the official commands and writes `evidence/SUMMARY-harbor.md`.
  The container runs the same `grade.py` that the local mode ran, against a
  checkout of the same commit with the same Python/pytest versions. The
  remaining risk is image build (`python:3.14-slim`, `git fetch` of the SHA).
- **Live LLM generation.** See TECHNICAL.md, "Assumptions and limitations".

## Failure cases found and how they were fixed

These came up while building and running the pipeline, in order. Pipeline
fixes are automated; spec fixes are the documented manual corrections.

| # | stage | symptom | cause | fix |
|---|---|---|---|---|
| 1 | authoring | 1 of 14 conflict tests failed | test expected `'PATH'`; click's error hint for an optional argument is `'[PATH]'` | test corrected; the instruction defines the hint as `get_error_hint(ctx)` |
| 2 | package | `pip install -e` failed | relative workspace path | `Workspace.create` resolves paths and uses an install marker so a broken venv is rebuilt |
| 3 | validate | reward `null` for every task | `grade.py` put a relative `PYTHONPATH` before `cd` into the repo, so the plugin couldn't be imported | `grade.py` resolves all paths. This is the crash → null path working as designed |
| 4 | mutation | survivors in prose; invalid `for x not in` mutants | docstring lines mutated; `in` operator applied to `for` loops | AST string-range filter; `in→not in` skipped on `for` lines |
| 5 | novelty | `int-range-step` and `command-usage-examples` rejected | word grep matched local variable `step` and the word "examples" in a docstring | novelty compares API-level identifiers via AST (control check: `show_envvar`, `envvar` are still caught) |
| 6 | mutation | 6 real survivors | missing tests: conflict on a later option, unknown name before a real one, alias collision on replace, nickname registration, `allow_from_autoenv=False`, exact `strerror` | 6 tests added to the seed specs. One instruction sentence added (registered nickname keeps its name) so the new test is fully specified |

## Remaining surviving mutant (equivalent)

`envvar-file-secrets`, `content = content[:-2]` → `content[:-12]` (the
`"\r\n"` branch). The file is opened in text mode, and Python's universal
newlines already turn `\r\n` into `\n`, so this branch never runs and the
mutant is equivalent. The test `test_crlf_stripped` still pins the observable
behaviour (`abc\r\n` → `abc`).
