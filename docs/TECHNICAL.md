# Technical explanation

## Goal and constraints

Track 1 asks for a *factory*: a repeatable pipeline that turns one real
repository commit into many feature-development tasks in Harbor 0.25 format,
where every task starts from an unmodified upstream commit whose tests pass,
and where the reference solution is a patch. Bug-fix tasks and tasks that
start from a modified repository are out of scope. The five tasks must
differ in behaviour, not just in wording.

## Choices

| decision | choice | why |
|---|---|---|
| target repo | `pallets/click` | Python, so the pipeline (also Python) can analyse it with `ast`. Rich, well-tested API with many independent subsystems. |
| base commit | tag `8.5.1`, `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` | Most recent release (2026-11-05). Full suite: 2433 passed, 25 skipped, 1 xfailed. |
| task image | `python:3.14-slim`, `pip install -e . pytest==9.2.0` | Same interpreter and pytest as the local validation run, so `pass_to_pass` lists are reproducible. |
| generator model | `claude-opus-5-5`, adaptive thinking, effort `high`, streaming, server-side refusal fallback | Strongest default model; spec generation is long-form code + prose. Overridable with `--model` / `TF_MODEL`. |
| solution format | model emits search/replace edits; pipeline produces `git diff` | LLM-written unified diffs are fragile. Exact-match edits fail loudly and get repaired. |
| test runner | the repo's own `pytest` config (stress tests stay deselected) | Tasks must run on the repository's own runner and dependencies. |

## Pipeline stages

1. **Interaction map** (`taskfactory/interaction_map.py`). The base commit is
   parsed with `ast` into symbols (qualified name, line range, constructor
   kwargs). Symbols are grouped into *surfaces* (subsystems such as
   `value-sources`, `param-constraints`, `command-dispatch`,
   `type-conversion`, `help-rendering`) by generic name rules. Each surface is
   ranked by how often the existing tests reference it. The map drives three
   things: which surface each task targets, which source excerpts the
   generator sees, and which symbols a patch touches.
2. **Propose**. For each surface in rank order the Claude generator
   (`taskfactory/llm.py`) gets: the surface description, ~900 lines of anchor
   source excerpts, every existing constructor kwarg (so it doesn't reinvent
   API), the titles already accepted in the batch, and the authoring rules
   (new feature, not a bug fix; no test edits; preserve existing behaviour;
   exhaustively specified instruction; 12-25 tests that all fail before and
   pass after). Seed mode reads spec bundles from `specs/click/` instead; they
   go through exactly the same gates.
3. **Shape gate** (`spec.py`). The patch must be a git diff that doesn't touch
   tests, the instruction must be non-empty, test functions must exist, and
   new public symbols must be declared.
4. **Novelty gate** (`novelty.py`). The declared symbols must not be API-level
   identifiers (defs, parameters, `self.` attributes) at the base commit *or*
   at the latest upstream `main`. This enforces "generated features must not
   exist upstream". The feature test filename must also be new.
5. **Derive** (`packager.py`). The suite runs twice in a clean worktree: base +
   feature tests, then base + solution + feature tests. `fail_to_pass` holds
   the feature tests that flip. `pass_to_pass` holds everything that passes
   in both runs. The spec is rejected if the solution breaks any passing test,
   if any feature test fails under the oracle, or if fewer than 5 tests flip.
6. **Package**. The packager writes `instruction.md`, `task.toml` (Harbor
   schema 1.4, `[metadata]` with repo, `base_commit`, license, counts),
   `environment/Dockerfile` (fetches exactly `base_commit` and removes the
   remote), `solution/solve.sh` + patch, and `tests/`.
7. **Validate** (`validate.py`). This replays Harbor's nop and oracle passes by
   running the *packaged* `tests/grade.py` against a clean worktree (local
   mode), or calls `harbor run ... -a nop|oracle -k 1 --no-delete -y`
   (`--harbor`). It requires nop = 0.0 and oracle = 1.0.
8. **Mutation** (`mutation.py`). Mutants come only from lines the solution
   adds. Docstrings and message text are skipped using AST string ranges. One
   operator per line (comparison flips, boolean operator swaps, negated
   conditions, `continue`→`break`, `return None`, off-by-one, slice shifts).
   Each mutant must compile and is killed if any feature test fails. The kill
   rate must be ≥ 0.75. In LLM mode, survivors go back to the model as
   "add tests that fail for these mutants".
9. **Variation** (`variation.py`). Across the batch: a unique primary surface
   per task, pairwise Jaccard of *touched symbols* (patch hunks mapped onto the
   interaction map) ≤ 0.34, and pairwise Jaccard of instruction content words
   ≤ 0.30.

## Grading inside the container

`tests/test.sh` → `tests/grade.py`:

1. `git checkout <base_commit> -- tests`, which undoes any agent edits to
   existing tests (an agent can't pass by deleting a regression test);
2. it copies `tests/feature/*.py` into the repo's `tests/`;
3. it runs pytest once over the whole suite with the `tf_report` plugin;
4. reward = 0.0 if any `pass_to_pass` test failed or is missing (skips are
   tolerated), else passed/total over `fail_to_pass`;
5. it writes `reward.txt` and `grading.json`. If pytest produced no report the
   script exits non-zero *without* a reward, so Harbor records null (an
   environment crash) instead of a misleading 0.

## Task variation strategy

Variation is enforced by construction: **one task per interaction surface**.
It's also checked by measurement: the code each patch touches and the
requirement text must both be dissimilar. The five click tasks exercise five
different mechanisms:

| task | mechanism | interaction it tests |
|---|---|---|
| option-conflicts-with | post-parse cross-parameter validation | value *source* (CLI/env vs default/default_map) × error hints × sub-commands |
| group-command-aliases | sub-command resolution and registration | lookup precedence × help listing × chain/nested/CommandCollection × `invoked_subcommand` |
| int-range-step | type conversion | range check order × clamp snapping × open bounds × help/repr/info_dict |
| command-usage-examples | help rendering | formatter indentation/wrapping × `{prog}` → command path × section order |
| envvar-file-secrets | value-source resolution | candidate order × file I/O errors × auto-envvar prefix × flags/multiple × help |

Measured pairwise similarity is in [`evidence/variation.md`](../evidence/variation.md)
(max symbol Jaccard 0.25, max text Jaccard 0.207).

## Reused components

- Harbor 0.25 conventions, taken from the 0.25.0 wheel source: `tests/test.sh`
  and `/logs/verifier/reward.txt`, oracle uploads `solution/` to `/solution`
  and runs `solve.sh`, `task.toml` `[metadata]` is free-form, `schema_version = "1.4"`.
- SWE-bench `fail_to_pass` / `pass_to_pass` lists.
- click's own `runner` fixture and pytest configuration.
- Anthropic Python SDK (`client.beta.messages.stream`).

## Assumptions and limitations

- The seed specs in `specs/click/` were written with AI assistance (Claude
  Code) during development and then run through every gate. The Claude
  generator path (`--source llm`) is implemented and its parser,
  edit-application and repair plumbing are unit-tested offline. It was **not
  exercised against the live API** in the development environment (no API key
  there), so the shipped tasks come from the seed path.
- Local validation reproduces the grader exactly but not the container
  build. The Harbor/Docker matrix (`--harbor`) couldn't run on the
  development machine (no Docker). See [`VALIDATION.md`](VALIDATION.md).
- The novelty gate checks API identifiers, not semantics. A feature that
  exists upstream under a different name would pass it.
- Surfaces come from generic regex rules over qualified names. For zod or
  jsoncpp the rules and the AST extractor need language-specific versions
  (the target table already lists them; only click is wired end to end).
