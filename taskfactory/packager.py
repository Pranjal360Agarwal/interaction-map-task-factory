"""Turn a validated FeatureSpec into a Harbor 0.25 task directory.

The packager *derives* the SWE-bench style test lists by running the suite
in a clean workspace rather than trusting the spec:

* baseline (base commit + feature tests)  -> outcomes B
* oracle   (base + solution + feature tests) -> outcomes O
* fail_to_pass = feature tests with B != passed and O == passed
* pass_to_pass = every test with B == passed and O == passed
  (includes feature tests that already pass at baseline, e.g. "behaviour
  unchanged when the feature is unused")
A spec is rejected if any baseline-passing test fails under the oracle, if a
feature test fails under the oracle, or if fewer than MIN_F2P tests flip.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from taskfactory import __version__, repo
from taskfactory.spec import FeatureSpec
from taskfactory.targets import Target

TEMPLATES = Path(__file__).parent / "templates"
MIN_F2P = 5


class SpecRejected(Exception):
    pass


@dataclass
class Derived:
    fail_to_pass: list[str]
    pass_to_pass: list[str]
    baseline_feature: dict[str, str]
    oracle_feature: dict[str, str]


def derive_test_lists(spec: FeatureSpec, ws: repo.Workspace, target: Target) -> Derived:
    test_rel = f"{target.test_dir}/{spec.test_filename}"

    ws.reset()
    (ws.root / test_rel).write_text(spec.feature_test)
    base = ws.collect_outcomes()

    ws.reset()
    if not ws.apply_patch(spec.solution_patch, check=False):
        raise SpecRejected("solution.patch does not apply to the base commit")
    (ws.root / test_rel).write_text(spec.feature_test)
    oracle = ws.collect_outcomes()
    ws.reset()

    feature_ids = sorted(t for t in oracle if t.startswith(test_rel))
    if not feature_ids:
        raise SpecRejected("no feature tests were collected")

    broken = sorted(t for t, o in base.items() if o == "passed" and oracle.get(t) != "passed")
    if broken:
        raise SpecRejected(f"solution breaks {len(broken)} passing tests, e.g. {broken[:3]}")
    failing = [t for t in feature_ids if oracle[t] != "passed"]
    if failing:
        raise SpecRejected(f"{len(failing)} feature tests fail with the solution: {failing[:3]}")

    f2p = [t for t in feature_ids if base.get(t) != "passed"]
    if len(f2p) < MIN_F2P:
        raise SpecRejected(f"only {len(f2p)} feature tests fail before the solution")
    p2p = sorted(t for t, o in base.items() if o == "passed" and oracle.get(t) == "passed")
    return Derived(f2p, p2p,
                   {t: base.get(t, "missing") for t in feature_ids},
                   {t: oracle[t] for t in feature_ids})


def write_task(spec: FeatureSpec, derived: Derived, target: Target, base_commit: str,
               base_ref: str, out_root: Path) -> Path:
    task = out_root / spec.id
    if task.exists():
        shutil.rmtree(task)
    (task / "environment").mkdir(parents=True)
    (task / "solution").mkdir()
    (task / "tests" / "feature").mkdir(parents=True)

    (task / "instruction.md").write_text(spec.instruction.rstrip() + "\n")

    dockerfile = (TEMPLATES / f"Dockerfile.{target.language}").read_text().format(
        docker_base=target.docker_base, repo_url=target.url, base_commit=base_commit,
        install_cmd=target.install_cmd, test_deps=" ".join(target.pinned_test_deps),
    )
    (task / "environment" / "Dockerfile").write_text(dockerfile)

    (task / "solution" / "solution.patch").write_text(spec.solution_patch)
    _copy_exec(TEMPLATES / "solve.sh", task / "solution" / "solve.sh")

    tests = task / "tests"
    _copy_exec(TEMPLATES / "test.sh", tests / "test.sh")
    shutil.copy(TEMPLATES / "grade.py", tests / "grade.py")
    shutil.copy(TEMPLATES / "tf_report.py", tests / "tf_report.py")
    (tests / "feature" / spec.test_filename).write_text(spec.feature_test)
    (tests / "fail_to_pass.json").write_text(json.dumps(derived.fail_to_pass, indent=2) + "\n")
    (tests / "pass_to_pass.json").write_text(json.dumps(derived.pass_to_pass, indent=2) + "\n")
    (tests / "meta.json").write_text(json.dumps(
        {"base_commit": base_commit, "test_dir": target.test_dir}, indent=2) + "\n")

    repo_slug = target.url.removeprefix("https://github.com/").removesuffix(".git")
    tags = ", ".join(f'"{t}"' for t in ["feature", target.language, spec.surface, *spec.tags])
    (task / "task.toml").write_text(f'''schema_version = "1.4"

[metadata]
task_id = "{spec.id}"
title = "{spec.title}"
category = "feature-development"
difficulty = "{spec.difficulty}"
tags = [{tags}]
repo = "{repo_slug}"
repo_url = "{target.url.removesuffix('.git')}"
base_ref = "{base_ref}"
base_commit = "{base_commit}"
license = "{target.license}"
language = "{target.language}"
test_runner = "{target.test_runner}"
interaction_surface = "{spec.surface}"
fail_to_pass_count = {len(derived.fail_to_pass)}
pass_to_pass_count = {len(derived.pass_to_pass)}
generator = "interaction-map-task-factory {__version__}"
spec_origin = "{spec.origin}"

[verifier]
timeout_sec = 900.0

[agent]
timeout_sec = 1800.0

[environment]
build_timeout_sec = 900.0
cpus = 2
memory_mb = 4096
storage_mb = 10240
''')
    return task


def _copy_exec(src: Path, dst: Path) -> None:
    shutil.copy(src, dst)
    dst.chmod(0o755)


def register(sub, add_common, prepare) -> None:
    p = sub.add_parser("package", help="derive test lists and write Harbor task dirs for specs")
    add_common(p)
    p.add_argument("--specs", type=Path, required=True, help="directory of spec bundles")
    p.add_argument("--out", type=Path, default=Path("tasks"))
    p.add_argument("--only", nargs="*", help="spec ids to package")
    p.set_defaults(func=_cmd_package)


def _cmd_package(args) -> int:
    from taskfactory.cli import prepare
    from taskfactory.spec import load_all

    target, clone, sha = prepare(args)
    ws = repo.Workspace.create(clone, sha, args.work_dir, target.pinned_test_deps)
    status = 0
    for spec in load_all(args.specs):
        if args.only and spec.id not in args.only:
            continue
        try:
            derived = derive_test_lists(spec, ws, target)
        except SpecRejected as e:
            print(f"REJECT {spec.id}: {e}")
            status = 1
            continue
        path = write_task(spec, derived, target, sha, args.commit, args.out)
        print(f"OK     {spec.id}: f2p={len(derived.fail_to_pass)} p2p={len(derived.pass_to_pass)} -> {path}")
    return status
