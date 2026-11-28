"""Variation gate: tasks from one repository must differ in behaviour.

Three independent signals, all computed automatically:

1. **surface** - each task's primary interaction-map surface must be unique
   within the batch (one task per subsystem).
2. **touched symbols** - the functions/methods the reference patch edits,
   recovered by mapping diff hunks onto the interaction map. Pairwise Jaccard
   similarity must stay below ``MAX_SYMBOL_JACCARD``.
3. **requirement text** - pairwise Jaccard of content-word sets of the
   instructions must stay below ``MAX_TEXT_JACCARD``; this catches
   reworded duplicates that happen to touch different code.
"""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass

from taskfactory.interaction_map import InteractionMap
from taskfactory.spec import FeatureSpec

MAX_SYMBOL_JACCARD = 0.34
MAX_TEXT_JACCARD = 0.30

HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@")
STOP = set("""a an and are as at be by can for from given has have if in into is it its
must not of on or should that the their then this to when which with without will
value values option options command commands click test tests example examples""".split())


def touched_symbols(spec: FeatureSpec, imap: InteractionMap) -> set[str]:
    touched: set[str] = set()
    module = None
    for line in spec.solution_patch.splitlines():
        if line.startswith("--- a/"):
            module = line[6:]
        m = HUNK_RE.match(line)
        if m and module:
            start, length = int(m.group(1)), int(m.group(2) or 1)
            # Context lines sit inside the edited symbol; drop the outer 3.
            lines = set(range(start + 3, start + max(length - 3, 4)))
            touched |= {f"{module}:{q}" for q in imap.symbols_for_lines(module, lines)}
    return touched


def words(text: str) -> set[str]:
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    return {w for w in re.findall(r"[a-z][a-z_]{2,}", text.lower()) if w not in STOP}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


@dataclass
class PairScore:
    a: str
    b: str
    symbols: float
    text: float


@dataclass
class VariationReport:
    ok: bool
    touched: dict[str, list[str]]
    pairs: list[PairScore]
    problems: list[str]


def check(specs: list[FeatureSpec], imap: InteractionMap) -> VariationReport:
    touched = {s.id: touched_symbols(s, imap) for s in specs}
    text = {s.id: words(s.instruction) for s in specs}
    problems: list[str] = []

    seen: dict[str, str] = {}
    for s in specs:
        if s.surface in seen:
            problems.append(f"{s.id} and {seen[s.surface]} share surface {s.surface!r}")
        seen.setdefault(s.surface, s.id)
        if imap.surface(s.surface) is None:
            problems.append(f"{s.id}: surface {s.surface!r} is not in the interaction map")

    pairs = []
    for a, b in itertools.combinations(specs, 2):
        p = PairScore(a.id, b.id, round(jaccard(touched[a.id], touched[b.id]), 3),
                      round(jaccard(text[a.id], text[b.id]), 3))
        pairs.append(p)
        if p.symbols > MAX_SYMBOL_JACCARD:
            problems.append(f"{a.id}/{b.id}: patches overlap (symbol jaccard {p.symbols})")
        if p.text > MAX_TEXT_JACCARD:
            problems.append(f"{a.id}/{b.id}: instructions too similar (text jaccard {p.text})")

    return VariationReport(ok=not problems, touched={k: sorted(v) for k, v in touched.items()},
                           pairs=pairs, problems=problems)


def render_markdown(report: VariationReport) -> str:
    out = ["| task A | task B | symbol Jaccard | text Jaccard |", "|---|---|---:|---:|"]
    out += [f"| {p.a} | {p.b} | {p.symbols} | {p.text} |" for p in report.pairs]
    out += ["", "Touched symbols per task:", ""]
    out += [f"- **{k}**: {', '.join(f'`{s.split(':')[1]}`' for s in v)}" for k, v in report.touched.items()]
    if report.problems:
        out += ["", "Problems:", *[f"- {p}" for p in report.problems]]
    return "\n".join(out) + "\n"
