"""Build an *interaction map* of the target repository.

The map is the factory's model of "where can a realistic feature go". It is
computed statically (``ast``) from the checked-out base commit:

* **symbols** - every class / function with line ranges, constructor keyword
  arguments and public methods;
* **surfaces** - extension points grouped by subsystem (e.g. option value
  resolution, command dispatch, type conversion, help rendering). Each surface
  lists its anchor methods and how heavily the existing test-suite exercises
  it;
* **test links** - which public names each test module references.

Downstream stages use it to (1) pick *different* surfaces for each task
(variation), (2) prompt the LLM generator with real code excerpts, and
(3) map a patch's changed lines back to the symbols it touches.
"""

from __future__ import annotations

import ast
import json
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path

# Subsystem classifier: a symbol belongs to the first surface whose pattern
# matches "Class.method" (or "function"). Patterns are deliberately generic so
# the same table works for any Python CLI/validation library; unmatched
# symbols fall into "misc:<module>".
SURFACE_RULES: list[tuple[str, str, str]] = [
    ("value-sources", r"(envvar|default|consume_value|ParameterSource|value_from)",
     "Where a parameter value comes from: command line, environment, default map, defaults, prompts."),
    ("param-constraints", r"(parse_args|handle_parse_result|process_value|required|iter_params)",
     "Cross-parameter processing after parsing: required checks, ordering, validation."),
    ("command-dispatch", r"(get_command|resolve_command|add_command|list_commands|invoke|Group\.|CommandCollection)",
     "How a group resolves, registers and invokes sub-commands."),
    ("type-conversion", r"(convert|Range|ParamType|Choice|Path|File|DateTime|_clamp|_describe_range)",
     "Converting and validating raw string values into typed values."),
    ("help-rendering", r"(format_|get_help|HelpFormatter|write_|get_short_help|get_usage|make_metavar)",
     "Rendering usage, help pages, option tables and epilogs."),
    ("shell-completion", r"(complete|Completion|shell_)", "Shell completion sources and items."),
    ("prompting", r"(prompt|confirm|getchar|pause)", "Interactive prompts and confirmations."),
    ("testing-utils", r"(CliRunner|Result|isolat|invoke_)", "Test runner helpers."),
]


@dataclass
class Symbol:
    qualname: str
    module: str
    kind: str  # class | function | method
    start: int
    end: int
    kwargs: list[str] = field(default_factory=list)
    surface: str = ""


@dataclass
class Surface:
    id: str
    description: str
    anchors: list[str] = field(default_factory=list)
    modules: list[str] = field(default_factory=list)
    test_refs: int = 0
    loc: int = 0


@dataclass
class InteractionMap:
    repo: str
    commit: str
    symbols: list[Symbol]
    surfaces: list[Surface]
    test_links: dict[str, list[str]]
    constructor_kwargs: dict[str, list[str]]

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)

    @classmethod
    def from_json(cls, text: str) -> "InteractionMap":
        d = json.loads(text)
        return cls(
            repo=d["repo"], commit=d["commit"],
            symbols=[Symbol(**s) for s in d["symbols"]],
            surfaces=[Surface(**s) for s in d["surfaces"]],
            test_links=d["test_links"], constructor_kwargs=d["constructor_kwargs"],
        )

    def surface(self, surface_id: str) -> Surface | None:
        return next((s for s in self.surfaces if s.id == surface_id), None)

    def symbols_for_lines(self, module: str, lines: set[int]) -> set[str]:
        """Innermost symbols in ``module`` that contain any of ``lines``."""
        hits: set[str] = set()
        for line in lines:
            best = None
            for sym in self.symbols:
                if sym.module == module and sym.start <= line <= sym.end:
                    if best is None or (sym.end - sym.start) < (best.end - best.start):
                        best = sym
            if best is not None:
                hits.add(best.qualname)
        return hits


def classify(qualname: str) -> str:
    for surface_id, pattern, _ in SURFACE_RULES:
        if re.search(pattern, qualname):
            return surface_id
    return ""


def _module_symbols(path: Path, module: str) -> list[Symbol]:
    tree = ast.parse(path.read_text(), filename=str(path))
    out: list[Symbol] = []

    def visit(node: ast.AST, prefix: str, in_class: bool) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                q = f"{prefix}{child.name}"
                out.append(Symbol(q, module, "class", child.lineno, child.end_lineno or child.lineno))
                visit(child, q + ".", True)
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                q = f"{prefix}{child.name}"
                args = child.args
                kwargs = [a.arg for a in args.args + args.kwonlyargs if a.arg not in ("self", "cls")]
                out.append(Symbol(q, module, "method" if in_class else "function",
                                  child.lineno, child.end_lineno or child.lineno, kwargs))
                visit(child, q + ".", False)

    visit(tree, "", False)
    for sym in out:
        sym.surface = classify(sym.qualname) or f"misc:{module}"
    return out


def _test_links(test_dir: Path, public: set[str]) -> dict[str, list[str]]:
    links: dict[str, list[str]] = {}
    for path in sorted(test_dir.rglob("test_*.py")):
        try:
            tree = ast.parse(path.read_text())
        except SyntaxError:
            continue
        names = Counter()
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr in public:
                names[node.attr] += 1
            elif isinstance(node, ast.keyword) and node.arg:
                names[f"kw:{node.arg}"] += 1
        links[str(path.relative_to(test_dir.parent))] = [n for n, _ in names.most_common()]
    return links


def build(repo: Path, commit: str, source_dirs: tuple[str, ...], test_dir: str) -> InteractionMap:
    symbols: list[Symbol] = []
    for src in source_dirs:
        for path in sorted((repo / src).rglob("*.py")):
            module = str(path.relative_to(repo))
            symbols.extend(_module_symbols(path, module))

    classes = {s.qualname: s for s in symbols if s.kind == "class"}
    public = {s.qualname.split(".")[-1] for s in symbols if not s.qualname.split(".")[-1].startswith("_")}
    links = _test_links(repo / test_dir, public)

    ref_counts = Counter(name for names in links.values() for name in names)
    by_surface: dict[str, list[Symbol]] = defaultdict(list)
    for sym in symbols:
        by_surface[sym.surface].append(sym)

    descriptions = {sid: desc for sid, _, desc in SURFACE_RULES}
    surfaces = []
    for sid, syms in by_surface.items():
        methods = [s for s in syms if s.kind != "class"]
        if not methods:
            continue
        anchors = sorted(methods, key=lambda s: -(s.end - s.start))[:12]
        surfaces.append(Surface(
            id=sid,
            description=descriptions.get(sid, "Module-level helpers."),
            anchors=[a.qualname for a in anchors],
            modules=sorted({s.module for s in syms}),
            test_refs=sum(ref_counts[s.qualname.split(".")[-1]] for s in methods),
            loc=sum(s.end - s.start + 1 for s in methods),
        ))
    surfaces.sort(key=lambda s: (s.id.startswith("misc:"), -s.test_refs))

    ctor_kwargs = {}
    for qual, cls in classes.items():
        init = next((s for s in symbols if s.qualname == f"{qual}.__init__"), None)
        if init:
            ctor_kwargs[qual] = init.kwargs

    return InteractionMap(repo=str(repo), commit=commit, symbols=symbols,
                          surfaces=surfaces, test_links=links, constructor_kwargs=ctor_kwargs)


def render_markdown(imap: InteractionMap) -> str:
    lines = [f"# Interaction map @ `{imap.commit}`", "",
             "| surface | test refs | LOC | anchors |", "|---|---:|---:|---|"]
    for s in imap.surfaces:
        if s.id.startswith("misc:"):
            continue
        lines.append(f"| `{s.id}` | {s.test_refs} | {s.loc} | {', '.join(f'`{a}`' for a in s.anchors[:5])} |")
    return "\n".join(lines) + "\n"
