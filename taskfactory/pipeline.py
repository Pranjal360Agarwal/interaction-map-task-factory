"""End-to-end factory run.

    taskfactory run --target click --commit 8.5.1 --count 5 --source llm
    taskfactory run --target click --commit 8.5.1 --source seed --specs specs/click

Stages (every rejection is recorded in the run log):

 1. map        build the interaction map at the base commit
 2. propose    one spec per distinct surface (Claude generator, or seed bundles)
 3. shape      structural checks on the bundle
 4. novelty    new public symbols absent at base commit and upstream HEAD
 5. derive     run suite at baseline and under oracle -> fail_to_pass / pass_to_pass
 6. package    write the Harbor task directory
 7. validate   nop == 0.0 and oracle == 1.0 via the packaged grader
 8. mutation   diff-driven mutants; kill rate >= --min-mutation
 9. variation  batch-level surface / symbol / text diversity

In LLM mode a rejection at stages 3-8 is sent back to the model for repair
(up to --repairs times) before the surface is abandoned.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict
from pathlib import Path

from taskfactory import interaction_map, novelty, packager, repo, validate, variation
from taskfactory.spec import FeatureSpec, load_all


class Rejected(Exception):
    def __init__(self, stage: str, detail: str):
        super().__init__(f"[{stage}] {detail}")
        self.stage, self.detail = stage, detail


def gate(spec: FeatureSpec, ctx: dict) -> tuple[Path, dict]:
    target, clone, sha, ws = ctx["target"], ctx["clone"], ctx["sha"], ctx["ws"]
    print(f"\n-> {spec.id}  (surface: {spec.surface})", flush=True)
    if problems := spec.validate_shape():
        raise Rejected("shape", "; ".join(problems))
    print("   shape      ok", flush=True)

    nov = novelty.check(spec, clone, sha, target.source_dirs, target.test_dir, target.language)
    if not nov.ok:
        raise Rejected("novelty", f"already present upstream: {json.dumps(nov.hits)[:800]}")
    print(f"   novelty    ok  {spec.new_symbols} absent at {', '.join(r[:8] for r in nov.checked_refs)}", flush=True)

    try:
        derived = packager.derive_test_lists(spec, ws, target)
    except packager.SpecRejected as e:
        raise Rejected("derive", str(e))

    print(f"   derive     fail_to_pass={len(derived.fail_to_pass)} pass_to_pass={len(derived.pass_to_pass)}", flush=True)
    task = packager.write_task(spec, derived, target, sha, ctx["ref"], ctx["out"])
    print(f"   package    {task}", flush=True)
    report = validate.validate(task, ctx["work_dir"], ctx["evidence"], ctx["harbor"], ctx["mutants"])
    if not report["ok"]:
        raise Rejected("validate", json.dumps({k: v.get("reward") for k, v in report["matrix"].items()}))
    m = report["matrix"]
    print(f"   validate   nop={m['nop'].get('reward')} oracle={m['oracle'].get('reward')} ({report['mode']})", flush=True)
    mut = report.get("mutation")
    if mut:
        print(f"   mutation   {mut['killed']}/{mut['valid']} killed", flush=True)
    if mut and mut["score"] is not None and mut["score"] < ctx["min_mutation"]:
        survivors = [f"{m['file']}:{m['line']} {m['operator']}: `{m['original']}` -> `{m['mutated'].strip()}`"
                     for m in mut["mutants"] if m["status"] == "survived"]
        raise Rejected("mutation", f"kill rate {mut['score']} < {ctx['min_mutation']}. "
                       "Add tests that fail for these mutants:\n" + "\n".join(survivors))
    return task, report


def run(args) -> int:
    from taskfactory.cli import prepare

    t0 = time.time()
    target, clone, sha = prepare(args)
    repo.git(clone, "checkout", "--quiet", "--detach", sha)
    imap = interaction_map.build(clone, sha, target.source_dirs, target.test_dir)
    args.evidence.mkdir(parents=True, exist_ok=True)
    (args.evidence / "interaction-map.md").write_text(interaction_map.render_markdown(imap))

    ws = repo.Workspace.create(clone, sha, args.work_dir, target.pinned_test_deps)
    ctx = dict(target=target, clone=clone, sha=sha, ref=args.commit, ws=ws, out=args.out,
               work_dir=args.work_dir, evidence=args.evidence, harbor=args.harbor,
               mutants=args.mutants, min_mutation=args.min_mutation)
    log: list[dict] = []
    accepted: list[tuple[FeatureSpec, Path, dict]] = []

    def record(spec_id, surface, stage, ok, detail="", attempt=0):
        log.append(dict(spec=spec_id, surface=surface, stage=stage, ok=ok, detail=detail[:2000],
                        attempt=attempt, t=round(time.time() - t0, 1)))
        print(f"{'ACCEPT' if ok else 'reject'} {spec_id} [{stage}] {detail[:200]}")

    if args.source == "seed":
        for spec in load_all(args.specs)[: args.count]:
            try:
                task, report = gate(spec, ctx)
                accepted.append((spec, task, report))
                record(spec.id, spec.surface, "accepted", True)
            except Rejected as e:
                record(spec.id, spec.surface, e.stage, False, e.detail)
    else:
        from taskfactory import llm

        surfaces = [s for s in imap.surfaces if not s.id.startswith("misc:")]
        for surface in surfaces:
            if len(accepted) >= args.count:
                break
            gen = llm.Generator(imap, surface, clone, target.source_dirs,
                                [s.title for s, _, _ in accepted], model=args.model)
            try:
                text = gen.first()
            except RuntimeError as e:
                record("?", surface.id, "llm", False, str(e))
                continue
            for attempt in range(args.repairs + 1):
                spec_id = "?"
                try:
                    try:
                        spec = llm.bundle_to_spec(llm.parse_bundle(text), ws, target.source_dirs, surface.id)
                    except (ValueError, KeyError) as e:
                        raise Rejected("parse", str(e))
                    spec_id = spec.id
                    spec.save(args.generated / spec.id)
                    task, report = gate(spec, ctx)
                    accepted.append((spec, task, report))
                    record(spec.id, surface.id, "accepted", True, attempt=attempt)
                    break
                except Rejected as e:
                    record(spec_id, surface.id, e.stage, False, e.detail, attempt)
                    if attempt == args.repairs:
                        break
                    try:
                        text = gen.repair(f"Stage `{e.stage}` failed:\n{e.detail}")
                    except RuntimeError as err:
                        record(spec_id, surface.id, "llm", False, str(err), attempt)
                        break

    specs = [s for s, _, _ in accepted]
    var = variation.check(specs, imap)
    (args.evidence / "variation.md").write_text(variation.render_markdown(var))
    (args.evidence / "SUMMARY.md").write_text(
        f"# Factory run: {target.name} @ `{sha}` ({args.commit})\n\n"
        f"Source: `{args.source}`, accepted {len(accepted)}/{args.count}, "
        f"{round(time.time() - t0)}s.\n\n## Validation matrix\n\n"
        + validate.summary_markdown([r for _, _, r in accepted])
        + "\n## Variation\n\n" + variation.render_markdown(var))
    (args.evidence / "run-log.json").write_text(json.dumps(
        {"target": target.name, "base_commit": sha, "base_ref": args.commit, "source": args.source,
         "accepted": [s.id for s in specs], "variation_ok": var.ok,
         "variation": asdict(var), "events": log}, indent=2) + "\n")
    print(f"\naccepted {len(accepted)}/{args.count}; variation {'OK' if var.ok else 'FAILED'}")
    for p in var.problems:
        print(f"  - {p}")
    return 0 if len(accepted) >= args.count and var.ok else 1


def register(sub, add_common, prepare) -> None:
    p = sub.add_parser("run", help="full pipeline: map, propose, gate, package, validate")
    add_common(p)
    p.add_argument("--source", choices=["llm", "seed"], default="llm")
    p.add_argument("--specs", type=Path, default=Path("specs/click"), help="seed spec directory")
    p.add_argument("--generated", type=Path, default=Path("specs/generated"),
                   help="where LLM-generated spec bundles are saved")
    p.add_argument("--count", type=int, default=5)
    p.add_argument("--out", type=Path, default=Path("tasks"))
    p.add_argument("--evidence", type=Path, default=Path("evidence"))
    p.add_argument("--harbor", action="store_true")
    p.add_argument("--mutants", type=int, default=15)
    p.add_argument("--min-mutation", type=float, default=0.75)
    p.add_argument("--repairs", type=int, default=2)
    p.add_argument("--model", default=None)
    p.set_defaults(func=lambda a: run(_defaults(a)))


def _defaults(args):
    from taskfactory import llm

    args.model = args.model or llm.DEFAULT_MODEL
    return args
