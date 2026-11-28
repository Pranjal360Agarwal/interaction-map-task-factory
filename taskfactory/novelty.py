"""Novelty gate: a generated feature must not already exist upstream.

Every public symbol a spec claims to introduce (keyword argument, attribute,
method) is checked against the *API-level* identifiers of the source tree at
the base commit and at the latest upstream default branch:

* Python targets: names of functions/classes, their parameters, and
  ``self.<attr>`` assignments, collected with ``ast`` (so a local variable
  called ``step`` or the word "examples" in a docstring does not count);
* other targets: whole-word ``git grep``.

Any hit rejects the spec. Feature test file names must also be new.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path

from taskfactory import repo
from taskfactory.spec import FeatureSpec


@dataclass
class NoveltyReport:
    ok: bool
    hits: dict[str, list[str]]
    checked_refs: list[str]


def api_identifiers(clone: Path, ref: str, source_dirs: tuple[str, ...]) -> dict[str, str]:
    """{identifier: "path:line kind"} for API-level names in Python sources at ref."""
    found: dict[str, str] = {}
    files = repo.git(clone, "ls-tree", "-r", "--name-only", ref, "--", *source_dirs).splitlines()
    for path in (f for f in files if f.endswith(".py")):
        try:
            tree = ast.parse(repo.git(clone, "show", f"{ref}:{path}"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                found.setdefault(node.name, f"{path}:{node.lineno} def")
                if not isinstance(node, ast.ClassDef):
                    a = node.args
                    for arg in a.posonlyargs + a.args + a.kwonlyargs:
                        found.setdefault(arg.arg, f"{path}:{node.lineno} parameter of {node.name}")
            elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store) \
                    and isinstance(node.value, ast.Name) and node.value.id == "self":
                found.setdefault(node.attr, f"{path}:{node.lineno} attribute")
    return found


def check(spec: FeatureSpec, clone: Path, base: str, source_dirs: tuple[str, ...],
          test_dir: str, language: str = "python") -> NoveltyReport:
    refs = [base]
    try:
        head = repo.upstream_head(clone)
        if head != base:
            refs.append(head)
    except repo.CommandError:
        pass

    hits: dict[str, list[str]] = {}
    for ref in refs:
        if language == "python":
            ids = api_identifiers(clone, ref, source_dirs)
            for symbol in spec.new_symbols:
                if symbol in ids:
                    hits.setdefault(symbol, []).append(f"{ref[:12]}:{ids[symbol]}")
        else:
            for symbol in spec.new_symbols:
                out = repo.git(clone, "grep", "-n", "-w", "-F", symbol, ref, "--", *source_dirs, check=False)
                if out:
                    hits.setdefault(symbol, []).extend(out.splitlines()[:3])
        test_path = f"{test_dir}/{spec.test_filename}"
        exists = repo.run(["git", "cat-file", "-e", f"{ref}:{test_path}"], cwd=clone, check=False)
        if exists.returncode == 0:
            hits.setdefault("test_file", []).append(f"{ref[:12]}:{test_path}")
    return NoveltyReport(ok=not hits, hits=hits, checked_refs=refs)
