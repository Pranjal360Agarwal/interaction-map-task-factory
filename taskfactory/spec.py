"""Feature specification bundle: the unit the factory generates and validates.

On disk a spec is a directory::

    <id>/spec.toml        metadata (title, surface, new public symbols, ...)
    <id>/instruction.md   requirement text shown to the coding agent
    <id>/solution.patch   reference implementation (source files only)
    <id>/feature_test.py  new tests; installed at tests/test_<slug>.py

Specs come from either the Claude generator (``taskfactory generate``) or the
seed directory; both go through the same gates.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,48}$")


@dataclass
class FeatureSpec:
    id: str
    title: str
    surface: str
    summary: str
    new_symbols: list[str]
    instruction: str
    solution_patch: str
    feature_test: str
    difficulty: str = "medium"
    tags: list[str] = field(default_factory=list)
    origin: str = "seed"
    path: Path | None = None

    @property
    def test_filename(self) -> str:
        return f"test_{self.id.replace('-', '_')}.py"

    def validate_shape(self) -> list[str]:
        problems = []
        if not ID_RE.match(self.id):
            problems.append(f"bad id {self.id!r}")
        if not self.instruction.strip():
            problems.append("empty instruction")
        if "diff --git" not in self.solution_patch:
            problems.append("solution.patch is not a git diff")
        for path in re.findall(r"^diff --git a/(\S+)", self.solution_patch, re.M):
            if path.startswith("tests/") or "/tests/" in path:
                problems.append(f"solution must not touch tests ({path})")
        if "def test_" not in self.feature_test:
            problems.append("feature tests contain no test functions")
        if not self.new_symbols:
            problems.append("new_symbols must list the public API the feature introduces")
        return problems

    def save(self, directory: Path) -> Path:
        directory.mkdir(parents=True, exist_ok=True)
        toml = [
            f'id = "{self.id}"',
            f'title = {_q(self.title)}',
            f'surface = "{self.surface}"',
            f'summary = {_q(self.summary)}',
            f'difficulty = "{self.difficulty}"',
            f'origin = "{self.origin}"',
            "new_symbols = [" + ", ".join(_q(s) for s in self.new_symbols) + "]",
            "tags = [" + ", ".join(_q(s) for s in self.tags) + "]",
        ]
        (directory / "spec.toml").write_text("\n".join(toml) + "\n")
        (directory / "instruction.md").write_text(self.instruction.rstrip() + "\n")
        (directory / "solution.patch").write_text(self.solution_patch)
        (directory / "feature_test.py").write_text(self.feature_test)
        self.path = directory
        return directory


def _q(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def load(directory: Path) -> FeatureSpec:
    meta = tomllib.loads((directory / "spec.toml").read_text())
    return FeatureSpec(
        id=meta["id"], title=meta["title"], surface=meta["surface"],
        summary=meta.get("summary", ""), new_symbols=list(meta.get("new_symbols", [])),
        difficulty=meta.get("difficulty", "medium"), tags=list(meta.get("tags", [])),
        origin=meta.get("origin", "seed"),
        instruction=(directory / "instruction.md").read_text(),
        solution_patch=(directory / "solution.patch").read_text(),
        feature_test=(directory / "feature_test.py").read_text(),
        path=directory,
    )


def load_all(root: Path) -> list[FeatureSpec]:
    return [load(d) for d in sorted(root.iterdir()) if (d / "spec.toml").exists()]
