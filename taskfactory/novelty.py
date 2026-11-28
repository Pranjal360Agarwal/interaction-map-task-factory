"""Novelty gate: a generated feature must not already exist upstream.

For every public symbol the spec claims to introduce (a keyword argument,
attribute or method name) we ``git grep`` the source directories both at the
base commit and at the latest upstream default branch. Any hit rejects the
spec. Feature test file names must also be new.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from taskfactory import repo
from taskfactory.spec import FeatureSpec


@dataclass
class NoveltyReport:
    ok: bool
    hits: dict[str, list[str]]
    checked_refs: list[str]


def check(spec: FeatureSpec, clone: Path, base: str, source_dirs: tuple[str, ...],
          test_dir: str) -> NoveltyReport:
    refs = [base]
    try:
        head = repo.upstream_head(clone)
        if head != base:
            refs.append(head)
    except repo.CommandError:
        pass

    hits: dict[str, list[str]] = {}
    for ref in refs:
        for symbol in spec.new_symbols:
            out = repo.git(clone, "grep", "-n", "-w", "-F", symbol, ref, "--", *source_dirs, check=False)
            if out:
                hits.setdefault(symbol, []).extend(f"{ref[:12]}:{line}" for line in out.splitlines()[:3])
        test_path = f"{test_dir}/{spec.test_filename}"
        exists = repo.run(["git", "cat-file", "-e", f"{ref}:{test_path}"], cwd=clone, check=False)
        if exists.returncode == 0:
            hits.setdefault("test_file", []).append(f"{ref[:12]}:{test_path}")
    return NoveltyReport(ok=not hits, hits=hits, checked_refs=refs)
