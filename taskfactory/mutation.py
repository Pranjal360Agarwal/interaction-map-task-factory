"""Diff-driven mutation testing for a task's reference solution.

Mutants are generated only from lines the solution *adds*, so the score
measures whether the feature tests pin down the new behaviour (not whether
the upstream suite tests upstream code). Each mutant applies one textual
operator to one added line on top of the oracle, must still compile, and is
*killed* when at least one feature test fails.
"""

from __future__ import annotations

import ast
import py_compile
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from taskfactory import repo

OPERATORS: list[tuple[str, str, str]] = [
    ("eq->ne", r" == ", " != "),
    ("ne->eq", r" != ", " == "),
    ("le->lt", r" <= ", " < "),
    ("ge->gt", r" >= ", " > "),
    ("lt->le", r" < ", " <= "),
    ("gt->ge", r" > ", " >= "),
    ("and->or", r" and ", " or "),
    ("or->and", r" or ", " and "),
    ("drop-not", r"\bnot ", ""),
    ("in->not-in", r" in ", " not in "),
    ("true->false", r"\bTrue\b", "False"),
    ("false->true", r"\bFalse\b", "True"),
    ("plus->minus", r" \+ ", " - "),
    ("minus->plus", r" - ", " + "),
    ("negate-if", r"^(\s*)(el)?if (.+):$", r"\1\2if not (\3):"),
    ("continue->break", r"\bcontinue\b", "break"),
    ("return->none", r"^(\s*)return \S.*$", r"\1return None"),
    ("slice-shift", r"\[:-(\d)\]", r"[:-1\1]"),
    ("off-by-one", r"\b1\b", "2"),
]


@dataclass
class Mutant:
    file: str
    line: int
    operator: str
    original: str
    mutated: str
    status: str = "pending"  # killed | survived | invalid


def added_lines(patch: str) -> list[tuple[str, int, str]]:
    out, path, new_line, in_doc = [], None, 0, False
    for raw in patch.splitlines():
        if raw.startswith("+++ b/"):
            path = raw[6:]
        elif raw.startswith("@@"):
            new_line = int(re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", raw).group(1))
            in_doc = False
        elif path and raw.startswith("+"):
            text = raw[1:]
            stripped = text.strip()
            quotes = stripped.count('"""') + stripped.count("'''")
            if quotes:
                in_doc = in_doc ^ (quotes % 2 == 1)
            elif stripped and not in_doc and not stripped.startswith("#"):
                out.append((path, new_line, text))
            new_line += 1
        elif path and not raw.startswith("-"):
            new_line += 1
    return out


def string_only_lines(source: str) -> set[int]:
    """Lines that consist only of string-literal text (docstrings, message
    continuations). Mutating them cannot change behaviour checked by code."""
    lines: set[int] = set()
    text_lines = source.splitlines()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.end_lineno:
            lines.update(range(node.lineno + 1, node.end_lineno))  # interior lines
            for ln in (node.lineno, node.end_lineno):
                stripped = text_lines[ln - 1].strip().rstrip(",")
                try:
                    if isinstance(ast.parse(stripped, mode="eval").body, ast.Constant):
                        lines.add(ln)
                except SyntaxError:
                    pass
    return lines


def generate(patch: str, limit: int, skip: dict[str, set[int]] | None = None) -> list[Mutant]:
    candidates: list[Mutant] = []
    for path, line, text in added_lines(patch):
        if not path.endswith(".py") or line in (skip or {}).get(path, set()):
            continue
        for name, pattern, repl in OPERATORS:
            if name == "in->not-in" and re.search(r"\bfor\b", text):
                continue
            mutated, n = re.subn(pattern, repl, text, count=1)
            if n and mutated != text:
                candidates.append(Mutant(path, line, name, text.strip(), mutated))
                break  # one mutant per line keeps the sample spread out
    if len(candidates) <= limit:
        return candidates
    step = len(candidates) / limit
    return [candidates[int(i * step)] for i in range(limit)]


def run(task_dir: Path, ws: repo.Workspace, limit: int = 15) -> dict:
    patch = (task_dir / "solution" / "solution.patch").read_text()
    test_name = next((task_dir / "tests" / "feature").glob("*.py"))
    ws.reset()
    ws.apply_patch(patch)
    skip = {path: string_only_lines((ws.root / path).read_text())
            for path in {p for p, _, _ in added_lines(patch) if p.endswith(".py")}}
    mutants = generate(patch, limit, skip)

    for m in mutants:
        ws.reset()
        ws.apply_patch(patch)
        target = ws.root / m.file
        lines = target.read_text().splitlines(keepends=True)
        if m.line > len(lines) or lines[m.line - 1].strip() != m.original:
            m.status = "invalid"
            continue
        lines[m.line - 1] = m.mutated + "\n"
        target.write_text("".join(lines))
        try:
            py_compile.compile(str(target), doraise=True)
        except py_compile.PyCompileError:
            m.status = "invalid"
            continue
        dest = ws.root / "tests" / test_name.name
        dest.write_text(test_name.read_text())
        outcomes = ws.collect_outcomes([f"tests/{test_name.name}"])
        m.status = "killed" if any(o == "failed" for o in outcomes.values()) else "survived"
    ws.reset()

    valid = [m for m in mutants if m.status != "invalid"]
    killed = sum(m.status == "killed" for m in valid)
    return {
        "generated": len(mutants),
        "valid": len(valid),
        "killed": killed,
        "score": round(killed / len(valid), 3) if valid else None,
        "mutants": [asdict(m) for m in mutants],
    }
