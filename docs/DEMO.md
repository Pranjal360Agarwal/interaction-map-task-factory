# Walkthrough demo script (≈6 minutes)

Recording: terminal + editor. Run `scripts/demo.sh` (or the steps by hand).

1. **Problem (30 s).** Show `README.md`: one repo commit in, five validated
   Harbor feature tasks out. Show the base commit hash and that the click
   suite is green at that commit.
2. **Interaction map (45 s).** `taskfactory map --commit 8.5.1`: the
   ranked surfaces table. Explain: one task per surface is how variation is
   enforced.
3. **Generation (60 s).** Open `taskfactory/llm.py`: the prompt contents,
   search/replace edits and the repair loop. With a key:
   `taskfactory run --source llm --count 5`. Without one: `--source seed`
   (same gates).
4. **Gates live (90 s).** Watch the run log: shape → novelty → derive →
   package → nop/oracle → mutation → variation. Open `evidence/run-log.json`
   to show a rejection from an earlier run (novelty false positive, mutation
   survivors) and the fix.
5. **A task package (60 s).** `tasks/option-conflicts-with/`: the
   instruction, `task.toml` with `base_commit`, Dockerfile, `solve.sh`,
   `test.sh`/`grade.py`, `fail_to_pass.json` (16) / `pass_to_pass.json` (2433).
6. **Validation evidence (60 s).** `evidence/SUMMARY.md` matrix and mutation
   scores, then the variation table. If Docker is available:
   `taskfactory validate tasks/option-conflicts-with --harbor` to show the
   official `harbor run -a nop` (0.0) and `-a oracle` (1.0).
7. **Wrap-up (30 s).** Limitations (docs/TECHNICAL.md) and how to add a
   target.
