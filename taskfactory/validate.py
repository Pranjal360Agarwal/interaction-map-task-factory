"""Validation matrix for packaged tasks.

Local mode (default) reproduces Harbor's two passes without Docker, using a
clean worktree of ``base_commit`` and the *packaged* ``tests/grade.py``:

* ``nop``    - repository untouched           -> expect reward 0.0
* ``oracle`` - apply ``solution/solution.patch`` -> expect reward 1.0

plus diff-driven mutation testing of the feature tests.

``--harbor`` runs the real thing instead (requires Docker and harbor 0.25):

    harbor run -p <task> -a nop    -k 1 -o <out> --no-delete -y
    harbor run -p <task> -a oracle -k 1 -o <out> --no-delete -y
"""

from __future__ import annotations

import json
import shutil
import subprocess
import time
import tomllib
from pathlib import Path

from taskfactory import mutation, repo
from taskfactory.targets import TARGETS

EXPECTED = {"nop": 0.0, "oracle": 1.0}


def task_meta(task_dir: Path) -> dict:
    return tomllib.loads((task_dir / "task.toml").read_text())["metadata"]


def workspace_for(task_dir: Path, work_dir: Path) -> repo.Workspace:
    meta = task_meta(task_dir)
    target = next(t for t in TARGETS.values() if meta["repo_url"] in t.url)
    clone = repo.ensure_clone(target.url, work_dir / "repos" / target.name)
    return repo.Workspace.create(clone, meta["base_commit"], work_dir, target.pinned_test_deps)


def run_local(task_dir: Path, ws: repo.Workspace, out: Path) -> dict:
    results = {}
    for agent in ("nop", "oracle"):
        ws.reset()
        if agent == "oracle":
            ws.apply_patch(task_dir / "solution" / "solution.patch")
        start = time.time()
        graded = ws.grade(task_dir / "tests", out / agent)
        graded["seconds"] = round(time.time() - start, 1)
        graded["expected"] = EXPECTED[agent]
        graded["ok"] = graded.get("reward") == EXPECTED[agent]
        results[agent] = graded
    ws.reset()
    return results


def run_harbor(task_dir: Path, out: Path) -> dict:
    if shutil.which("harbor") is None:
        raise SystemExit("harbor CLI not found: pip install 'harbor==0.25.*'")
    results = {}
    for agent in ("nop", "oracle"):
        agent_out = out / f"harbor-{agent}"
        cmd = ["harbor", "run", "-p", str(task_dir), "-a", agent, "-k", "1",
               "-o", str(agent_out), "--no-delete", "-y"]
        start = time.time()
        proc = subprocess.run(cmd, capture_output=True, text=True)
        (out / f"harbor-{agent}.log").write_text(proc.stdout + proc.stderr)
        rewards = sorted(agent_out.rglob("verifier/reward.txt"))
        reward = float(rewards[-1].read_text()) if rewards else None
        grading = sorted(agent_out.rglob("verifier/grading.json"))
        results[agent] = {
            "command": " ".join(cmd), "exit": proc.returncode, "reward": reward,
            "expected": EXPECTED[agent], "ok": reward == EXPECTED[agent],
            "seconds": round(time.time() - start, 1),
            "grading": json.loads(grading[-1].read_text()) if grading else None,
        }
    return results


def validate(task_dir: Path, work_dir: Path, evidence: Path, harbor: bool, mutants: int) -> dict:
    out = evidence / task_dir.name
    out.mkdir(parents=True, exist_ok=True)
    report: dict = {"task": task_dir.name, "base_commit": task_meta(task_dir)["base_commit"]}
    ws = None
    if harbor:
        report["mode"] = "harbor"
        report["matrix"] = run_harbor(task_dir, out)
    else:
        report["mode"] = "local"
        ws = workspace_for(task_dir, work_dir)
        report["matrix"] = run_local(task_dir, ws, out)
    if mutants:
        ws = ws or workspace_for(task_dir, work_dir)
        report["mutation"] = mutation.run(task_dir, ws, limit=mutants)
    report["ok"] = all(r["ok"] for r in report["matrix"].values())
    (out / "validation.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def summary_markdown(reports: list[dict]) -> str:
    lines = ["| task | mode | nop reward | oracle reward | f2p | p2p | mutation score | status |",
             "|---|---|---:|---:|---:|---:|---:|---|"]
    for r in reports:
        nop, ora = r["matrix"]["nop"], r["matrix"]["oracle"]
        g = ora.get("grading") or ora
        f2p = g.get("fail_to_pass", {}).get("total", "?")
        p2p = g.get("pass_to_pass", {}).get("total", "?")
        mut = r.get("mutation") or {}
        score = f"{mut['killed']}/{mut['valid']} ({mut['score']})" if mut.get("valid") else "-"
        lines.append(f"| {r['task']} | {r['mode']} | {nop.get('reward')} | {ora.get('reward')} | "
                     f"{f2p} | {p2p} | {score} | {'PASS' if r['ok'] else 'FAIL'} |")
    return "\n".join(lines) + "\n"


def register(sub, add_common, prepare) -> None:
    p = sub.add_parser("validate", help="run the nop/oracle matrix (+ mutation testing) on task dirs")
    p.add_argument("tasks", nargs="+", type=Path)
    p.add_argument("--work-dir", type=Path, default=Path(".work"))
    p.add_argument("--evidence", type=Path, default=Path("evidence"))
    p.add_argument("--harbor", action="store_true", help="use harbor + Docker instead of local mode")
    p.add_argument("--mutants", type=int, default=15, help="mutants per task (0 disables)")
    p.set_defaults(func=_cmd_validate)


def _cmd_validate(args) -> int:
    reports = []
    for task in args.tasks:
        r = validate(task, args.work_dir, args.evidence, args.harbor, args.mutants)
        m = r["matrix"]
        mut = r.get("mutation") or {}
        print(f"{'PASS' if r['ok'] else 'FAIL'} {task.name}: nop={m['nop'].get('reward')} "
              f"oracle={m['oracle'].get('reward')} mutation={mut.get('killed')}/{mut.get('valid')}")
        reports.append(r)
    args.evidence.mkdir(parents=True, exist_ok=True)
    name = "SUMMARY-harbor.md" if args.harbor else "SUMMARY-local.md"
    (args.evidence / name).write_text(summary_markdown(reports))
    return 0 if all(r["ok"] for r in reports) else 1
