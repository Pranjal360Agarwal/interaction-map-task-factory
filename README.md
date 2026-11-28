# interaction-map-task-factory

**Innodata AI Hackathon, Track 1: Coding Task Factory.**

An automated pipeline that reads a real repository at a pinned release commit
and produces Harbor 0.25 **feature-development** task packages. Each package is
validated with the nop/oracle matrix and with mutation testing before it's
accepted.

- Target repository: [`pallets/click`](https://github.com/pallets/click) (Python, pytest)
- Base commit: `8.5.1` = `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` (2026-11-05 release; 2433 tests pass)
- Output: [`tasks/`](tasks/), 5 tasks, each on a different subsystem of click
- Evidence: [`evidence/SUMMARY.md`](evidence/SUMMARY.md), [`docs/VALIDATION.md`](docs/VALIDATION.md)
- Design: [`docs/TECHNICAL.md`](docs/TECHNICAL.md)

| task | surface | feature | f2p | nop | oracle | mutants killed |
|---|---|---|---:|---:|---:|---:|
| [`option-conflicts-with`](tasks/option-conflicts-with) | param-constraints | `Option(conflicts_with=...)` mutually exclusive options | 16 | 0.0 | 1.0 | 8/8 |
| [`group-command-aliases`](tasks/group-command-aliases) | command-dispatch | `Command(aliases=...)` resolved, listed and validated by groups | 22 | 0.0 | 1.0 | 12/12 |
| [`int-range-step`](tasks/int-range-step) | type-conversion | `IntRange(step=...)` with clamp-aware snapping | 24 | 0.0 | 1.0 | 15/15 |
| [`command-usage-examples`](tasks/command-usage-examples) | help-rendering | `Command(examples=...)` rendered as an *Examples* help section | 16 | 0.0 | 1.0 | 7/7 |
| [`envvar-file-secrets`](tasks/envvar-file-secrets) | value-sources | `Option(envvar_file=True)` reads `NAME_FILE` (Docker secrets) | 16 | 0.0 | 1.0 | 14/15 |

Every task keeps all **2433** existing click tests as `pass_to_pass`.

## How it works

```
repo @ commit ──► interaction map ──► propose (Claude | seed) ──► shape ──► novelty
                  (AST surfaces)        one spec per surface                 (base + upstream HEAD)
        ──► derive f2p/p2p ──► package (Harbor) ──► nop/oracle ──► mutation ──► variation
            (run suite twice)                       (packaged grader)  (diff-driven)  (batch)
```

A rejection at any gate is logged. In LLM mode the exact failure (patch didn't
apply, failing tests, novelty hit, surviving mutants) goes back to the model
for repair. See [`docs/TECHNICAL.md`](docs/TECHNICAL.md).

## Setup

Requirements: Python ≥ 3.11 and git. Docker and `harbor==0.25.*` are needed only for
`--harbor` validation. `ANTHROPIC_API_KEY` is needed only for `--source llm`.

```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[llm,dev]"        # add ,harbor for real Harbor runs
pytest                             # factory unit tests (offline)
```

## Run

```bash
# Full pipeline from the seed specs, validated locally (no Docker, no API key), ~5 min
taskfactory run --source seed --specs specs/click --count 5

# Full pipeline with Claude generating the specs (claude-opus-5-5)
export ANTHROPIC_API_KEY=...
taskfactory run --source llm --count 5 --generated specs/generated

# Validate packages with real Harbor + Docker (the official matrix)
taskfactory validate tasks/* --harbor
#   = harbor run -p tasks/<id> -a nop    -k 1 -o <out> --no-delete -y   -> 0.0
#   = harbor run -p tasks/<id> -a oracle -k 1 -o <out> --no-delete -y   -> 1.0

# Individual stages
taskfactory map --commit 8.5.1
taskfactory package --specs specs/click --out tasks
taskfactory validate tasks/* --mutants 15
```

Or in Docker: `docker build -t taskfactory . && docker run --rm taskfactory`.

Demo walkthrough: [`scripts/demo.sh`](scripts/demo.sh) and [`docs/DEMO.md`](docs/DEMO.md).

## Task package layout

```
tasks/<id>/
  instruction.md              requirement doc (the only file the agent sees)
  task.toml                   Harbor config; [metadata] repo, base_commit, license, counts
  environment/Dockerfile      python:3.14-slim, click checked out at base_commit, pip install -e .
  solution/solve.sh           oracle: git apply /solution/solution.patch
  solution/solution.patch     reference implementation (source only)
  tests/test.sh               verifier entry point -> /logs/verifier/reward.txt
  tests/grade.py              restores repo tests, installs feature tests, runs pytest, computes reward
  tests/tf_report.py          pytest plugin recording per-test outcomes
  tests/feature/test_<id>.py  new feature tests
  tests/fail_to_pass.json     feature tests that must flip
  tests/pass_to_pass.json     regression tests that must keep passing
  tests/meta.json             base commit + test dir for the grader
```

Reward: 0.0 if any `pass_to_pass` test fails, otherwise the share of passing
`fail_to_pass` tests. If the grader crashes it writes no reward, so Harbor reports null.

## Repository layout

```
taskfactory/      pipeline (map, spec, novelty, variation, packager, validate, mutation, llm, pipeline)
taskfactory/templates/  grader, pytest plugin, solve/test scripts, Dockerfile template
specs/click/      seed spec bundles (instruction, solution.patch, feature tests, metadata)
tasks/            generated Harbor task packages
evidence/         run log, validation matrix, mutation results, variation scores
tests/            factory unit tests
docs/             technical explanation, validation evidence, demo script
```
