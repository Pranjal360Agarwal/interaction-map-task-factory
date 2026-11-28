#!/usr/bin/env python3
"""Grade a task inside its environment (shipped as tests/grade.py).

1. Restore the repository's own tests to the base commit, so an agent cannot
   pass by editing or deleting regression tests.
2. Install the feature tests from tests/feature/.
3. Run the full pytest suite once with the tf_report plugin.
4. Reward (Harbor convention):
     - any pass_to_pass test failing or missing  -> 0.0
     - otherwise share of fail_to_pass tests that pass (1.0 when all pass)
   Skipped regression tests are tolerated (platform-dependent skips).
Writes <out>/reward.txt and <out>/grading.json. Exits non-zero without writing
a reward if the run itself crashed, so Harbor reports null instead of 0.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", type=Path, default=Path("/app"))
    ap.add_argument("--tests-dir", type=Path, default=Path("/tests"))
    ap.add_argument("--out", type=Path, default=Path("/logs/verifier"))
    ap.add_argument("--timeout", type=int, default=900)
    args = ap.parse_args()
    args.repo, args.tests_dir, args.out = (p.resolve() for p in (args.repo, args.tests_dir, args.out))

    meta = json.loads((args.tests_dir / "meta.json").read_text())
    f2p = json.loads((args.tests_dir / "fail_to_pass.json").read_text())
    p2p = json.loads((args.tests_dir / "pass_to_pass.json").read_text())
    args.out.mkdir(parents=True, exist_ok=True)

    test_dir = meta["test_dir"]
    subprocess.run(["git", "checkout", meta["base_commit"], "--", test_dir],
                   cwd=args.repo, check=True, capture_output=True)
    for f in sorted((args.tests_dir / "feature").glob("*.py")):
        shutil.copy(f, args.repo / test_dir / f.name)

    report = args.out / "test_outcomes.json"
    report.unlink(missing_ok=True)
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(args.tests_dir), env.get("PYTHONPATH")]))
    env["TF_REPORT"] = str(report)
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "tf_report", test_dir]
    with open(args.out / "pytest.log", "w") as log:
        proc = subprocess.run(cmd, cwd=args.repo, env=env, stdout=log, stderr=subprocess.STDOUT,
                              timeout=args.timeout)

    if not report.exists():
        print(f"pytest crashed (exit {proc.returncode}); see pytest.log", file=sys.stderr)
        return 3

    outcomes = json.loads(report.read_text())
    p2p_failed = sorted(t for t in p2p if outcomes.get(t) not in ("passed", "skipped"))
    f2p_passed = sorted(t for t in f2p if outcomes.get(t) == "passed")
    f2p_failed = sorted(set(f2p) - set(f2p_passed))

    if p2p_failed:
        reward = 0.0
    elif not f2p:
        reward = 1.0
    else:
        reward = round(len(f2p_passed) / len(f2p), 4)

    result = {
        "reward": reward,
        "fail_to_pass": {"total": len(f2p), "passed": len(f2p_passed), "failed": f2p_failed},
        "pass_to_pass": {"total": len(p2p), "failed": p2p_failed},
        "pytest_exit": proc.returncode,
    }
    (args.out / "grading.json").write_text(json.dumps(result, indent=2))
    (args.out / "reward.txt").write_text(f"{reward}\n")
    print(json.dumps({k: v for k, v in result.items() if k != "pass_to_pass"} |
                     {"p2p_failed": len(p2p_failed)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
