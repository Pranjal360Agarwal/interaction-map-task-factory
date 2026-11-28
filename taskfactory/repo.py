"""Git and test-runner helpers that operate on a local clone of the target."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import venv
from dataclasses import dataclass
from pathlib import Path

SHA_RE = re.compile(r"^[0-9a-f]{40}$")
GRADING_DIR = Path(__file__).parent / "templates"


class CommandError(RuntimeError):
    pass


def run(cmd: list[str], cwd: Path | None = None, env: dict | None = None,
        check: bool = True, timeout: int = 1800) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout
    )
    if check and proc.returncode != 0:
        raise CommandError(
            f"{' '.join(cmd)} failed ({proc.returncode})\n{proc.stdout[-4000:]}\n{proc.stderr[-4000:]}"
        )
    return proc


def git(repo: Path, *args: str, check: bool = True) -> str:
    return run(["git", *args], cwd=repo, check=check).stdout.strip()


def ensure_clone(url: str, dest: Path) -> Path:
    if not (dest / ".git").exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", "--quiet", url, str(dest)])
    else:
        git(dest, "fetch", "--quiet", "--tags", "origin")
    return dest


def resolve_commit(repo: Path, ref: str) -> str:
    sha = git(repo, "rev-parse", f"{ref}^{{commit}}")
    if not SHA_RE.match(sha):
        raise CommandError(f"Could not resolve {ref!r} to a full commit hash")
    return sha


def upstream_head(repo: Path) -> str:
    """Latest commit of the upstream default branch (used for novelty checks)."""
    ref = git(repo, "symbolic-ref", "--quiet", "refs/remotes/origin/HEAD", check=False)
    return resolve_commit(repo, ref or "origin/main")


@dataclass
class Workspace:
    """A clean checkout of the base commit plus a venv with the package installed.

    Mirrors what ``environment/Dockerfile`` builds, so local validation runs the
    exact grading script Harbor runs inside the container.
    """

    root: Path
    python: Path

    @classmethod
    def create(cls, clone: Path, commit: str, work_dir: Path, deps: tuple[str, ...]) -> "Workspace":
        work_dir = work_dir.resolve()
        root = work_dir / f"ws-{commit[:12]}"
        venv_dir = work_dir / f"venv-{commit[:12]}"
        if not root.exists():
            git(clone, "worktree", "prune")
            git(clone, "worktree", "add", "--detach", "--force", str(root), commit)
        python = venv_dir / ("Scripts" if os.name == "nt" else "bin") / "python"
        marker = venv_dir / ".tf-installed"
        if not marker.exists():
            venv.EnvBuilder(with_pip=True, clear=True).create(venv_dir)
            run([str(python), "-m", "pip", "install", "-q", "--disable-pip-version-check",
                 "-e", str(root), *deps])
            marker.write_text(" ".join(deps))
        ws = cls(root=root, python=python)
        ws.reset()
        return ws

    def reset(self) -> None:
        git(self.root, "reset", "--quiet", "--hard", "HEAD")
        git(self.root, "clean", "--quiet", "-fdx", "-e", "*.egg-info")

    def apply_patch(self, patch: Path | str, check: bool = True) -> bool:
        text = Path(patch).read_text() if isinstance(patch, Path) else patch
        proc = subprocess.run(
            ["git", "apply", "--whitespace=nowarn", "-"],
            cwd=self.root, input=text, text=True, capture_output=True,
        )
        if check and proc.returncode != 0:
            raise CommandError(f"git apply failed: {proc.stderr}")
        return proc.returncode == 0

    def grade(self, tests_dir: Path, out_dir: Path) -> dict:
        """Run the packaged grading script exactly as tests/test.sh would."""
        out_dir.mkdir(parents=True, exist_ok=True)
        proc = run(
            [str(self.python), str(tests_dir / "grade.py"),
             "--repo", str(self.root), "--tests-dir", str(tests_dir),
             "--out", str(out_dir)],
            check=False,
        )
        result_file = out_dir / "grading.json"
        if not result_file.exists():
            return {"reward": None, "error": proc.stdout[-3000:] + proc.stderr[-3000:]}
        return json.loads(result_file.read_text())

    def collect_outcomes(self, test_paths: list[str] | None = None) -> dict[str, str]:
        """Run pytest with the reporting plugin and return {nodeid: outcome}."""
        report = self.root / ".tf-report.json"
        env = dict(os.environ)
        env["PYTHONPATH"] = str(GRADING_DIR)
        env["TF_REPORT"] = str(report)
        cmd = [str(self.python), "-m", "pytest", "-q", "-p", "no:cacheprovider",
               "-p", "tf_report", *(test_paths or ["tests"])]
        run(cmd, cwd=self.root, env=env, check=False)
        if not report.exists():
            raise CommandError("pytest produced no report (collection crash?)")
        data = json.loads(report.read_text())
        report.unlink()
        return data


def python_exe() -> str:
    return sys.executable


def copy_tree(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
