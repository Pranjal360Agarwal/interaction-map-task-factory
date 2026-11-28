"""Claude-backed feature-spec generator.

For one interaction-map surface the model receives real source excerpts of
the surface's anchor symbols, the existing constructor keyword arguments (so
it can avoid re-inventing existing API), the titles already in the batch, and
the authoring rules. It answers in tagged sections:

    <spec_toml>      id/title/surface/summary/difficulty/new_symbols/tags
    <instruction>    the requirement document shown to the coding agent
    <edit file=...>  one or more exact <search>/<replace> blocks (solution)
    <feature_test>   a pytest module

The pipeline applies the edits to a clean workspace and produces the patch
with ``git diff`` itself, so the model never has to emit diff syntax. When a
gate rejects the spec, ``Generator.repair`` continues the same conversation
with the precise failure (apply error, failing tests, novelty hits,
surviving mutants) and asks for a corrected bundle.

Requires ``pip install 'anthropic>=1.0'`` and credentials (ANTHROPIC_API_KEY
or an ``ant auth login`` profile).
"""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from taskfactory import repo
from taskfactory.interaction_map import InteractionMap, Surface
from taskfactory.spec import FeatureSpec

DEFAULT_MODEL = os.environ.get("TF_MODEL", "claude-opus-5-5")
MAX_EXCERPT_LINES = 900

SYSTEM = """You design realistic feature-development tasks for evaluating AI coding agents.
You are given one subsystem ("surface") of a real open-source repository at a fixed commit.
Invent ONE new, self-contained feature that a maintainer could plausibly accept, then provide
a requirement document, a reference implementation and hidden tests.

Hard rules:
- It must be a NEW feature or a change of existing behaviour. No bug fixes, refactors or docs.
- It must not already exist in the repository (check the excerpts and the existing keyword
  arguments). Public names you introduce go in new_symbols and must not appear in the source today.
- The implementation edits only source files under the given source directories, never tests.
- Existing behaviour must be preserved when the feature is not used; existing tests must keep passing.
  Do not change any to_info_dict() output unless the feature is explicitly opt-in there.
- The instruction must be complete and unambiguous: every name, default, precedence rule, exact
  error message and output format the tests check must be stated. Never reference the tests.
- Write 12-25 focused pytest tests (use the repository's existing fixtures, e.g. `runner`).
  Cover the main path, edge cases, error messages and interactions with neighbouring features.
  Every test must fail on the unmodified repository and pass with your implementation.
- Each <search> block must match the current file text EXACTLY and uniquely (copy it verbatim,
  including indentation), and should be small (3-15 lines).

Answer with exactly these sections and nothing else:
<spec_toml>
id = "kebab-case-id"
title = "..."
surface = "<the surface id you were given>"
summary = "one sentence"
difficulty = "easy|medium|hard"
new_symbols = ["..."]
tags = ["..."]
</spec_toml>
<instruction>
markdown requirement document
</instruction>
<edit file="relative/path.py">
<search>
exact existing text
</search>
<replace>
new text
</replace>
</edit>
(repeat <edit> as needed)
<feature_test>
python test module
</feature_test>"""


@dataclass
class Edit:
    file: str
    search: str
    replace: str


@dataclass
class Bundle:
    meta: dict
    instruction: str
    edits: list[Edit]
    feature_test: str


def _section(text: str, tag: str) -> str:
    m = re.search(rf"<{tag}>\n?(.*?)\n?</{tag}>", text, re.S)
    if not m:
        raise ValueError(f"response is missing <{tag}>")
    return m.group(1)


def parse_bundle(text: str) -> Bundle:
    edits = [Edit(f, s, r) for f, s, r in re.findall(
        r'<edit file="([^"]+)">\s*<search>\n?(.*?)\n?</search>\s*<replace>\n?(.*?)\n?</replace>\s*</edit>',
        text, re.S)]
    if not edits:
        raise ValueError("response contains no <edit> blocks")
    test = _section(text, "feature_test").strip()
    test = re.sub(r"^```(?:python)?\n|\n```$", "", test)
    return Bundle(tomllib.loads(_section(text, "spec_toml")),
                  _section(text, "instruction").strip(), edits, test + "\n")


def apply_edits(ws: repo.Workspace, edits: list[Edit], source_dirs: tuple[str, ...]) -> str:
    """Apply edits to a clean workspace and return the resulting git diff."""
    ws.reset()
    for e in edits:
        if not any(e.file.startswith(d.rstrip("/") + "/") for d in source_dirs):
            raise ValueError(f"edit outside source directories: {e.file}")
        path = ws.root / e.file
        text = path.read_text()
        count = text.count(e.search)
        if count != 1:
            raise ValueError(f"<search> block matches {count} times in {e.file} "
                             f"(must be exactly 1):\n{e.search[:400]}")
        path.write_text(text.replace(e.search, e.replace, 1))
    diff = repo.git(ws.root, "diff", "--", *source_dirs)
    ws.reset()
    if not diff:
        raise ValueError("edits produced an empty diff")
    return diff + "\n"


def excerpts(imap: InteractionMap, surface: Surface, repo_root: Path) -> str:
    chunks, budget = [], MAX_EXCERPT_LINES
    by_name = {s.qualname: s for s in imap.symbols}
    for anchor in surface.anchors:
        sym = by_name.get(anchor)
        if sym is None or budget <= 0:
            continue
        lines = (repo_root / sym.module).read_text().splitlines()[sym.start - 1: sym.end]
        lines = lines[:min(len(lines), budget, 160)]
        budget -= len(lines)
        chunks.append(f"### {sym.module}:{sym.start} {anchor}\n```python\n" + "\n".join(lines) + "\n```")
    return "\n\n".join(chunks)


@dataclass
class Generator:
    imap: InteractionMap
    surface: Surface
    repo_root: Path
    source_dirs: tuple[str, ...]
    avoid_titles: list[str]
    model: str = DEFAULT_MODEL
    messages: list = field(default_factory=list)
    calls: int = 0

    def _client(self):
        try:
            import anthropic
        except ImportError as e:  # pragma: no cover
            raise SystemExit("LLM backend needs: pip install 'anthropic>=1.0'") from e
        return anthropic.Anthropic()

    def _ask(self) -> str:
        import anthropic

        client = self._client()
        try:
            with client.beta.messages.stream(
                model=self.model,
                max_tokens=64000,
                system=SYSTEM,
                messages=self.messages,
                thinking={"type": "adaptive"},
                output_config={"effort": "high"},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            ) as stream:
                message = stream.get_final_message()
        except anthropic.RateLimitError as e:
            raise RuntimeError(f"rate limited by the API: {e.message}") from e
        except anthropic.APIStatusError as e:
            raise RuntimeError(f"API error {e.status_code}: {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise RuntimeError(f"could not reach the API: {e}") from e
        self.calls += 1
        if message.stop_reason == "refusal":
            raise RuntimeError("model declined the request")
        if message.stop_reason == "max_tokens":
            raise RuntimeError("response truncated at max_tokens")
        # Keep the full content (including thinking blocks) for repair turns.
        self.messages.append({"role": "assistant", "content": message.content})
        return "".join(b.text for b in message.content if b.type == "text")

    def first(self) -> str:
        kwargs = "\n".join(f"- {cls}: {', '.join(args)}"
                           for cls, args in sorted(self.imap.constructor_kwargs.items()) if args)
        prompt = f"""Repository commit: {self.imap.commit}
Source directories: {', '.join(self.source_dirs)}

Surface: `{self.surface.id}` - {self.surface.description}
Anchor symbols (largest first): {', '.join(self.surface.anchors)}

Existing constructor keyword arguments (do not re-introduce these):
{kwargs}

Tasks already in this batch (yours must be about something different):
{chr(10).join('- ' + t for t in self.avoid_titles) or '- (none)'}

Source excerpts:
{excerpts(self.imap, self.surface, self.repo_root)}
"""
        self.messages = [{"role": "user", "content": prompt}]
        return self._ask()

    def repair(self, feedback: str) -> str:
        self.messages.append({"role": "user", "content":
            "The pipeline rejected your bundle:\n\n" + feedback +
            "\n\nReturn the complete corrected bundle in the same format."})
        return self._ask()


def bundle_to_spec(bundle: Bundle, ws: repo.Workspace, source_dirs: tuple[str, ...],
                   surface_id: str) -> FeatureSpec:
    patch = apply_edits(ws, bundle.edits, source_dirs)
    m = bundle.meta
    return FeatureSpec(
        id=m["id"], title=m["title"], surface=surface_id, summary=m.get("summary", ""),
        new_symbols=list(m.get("new_symbols", [])), instruction=bundle.instruction,
        solution_patch=patch, feature_test=bundle.feature_test,
        difficulty=m.get("difficulty", "medium"), tags=list(m.get("tags", [])), origin="llm",
    )


def register(sub, add_common, prepare) -> None:
    p = sub.add_parser("generate", help="ask Claude for spec bundles (no gating; see `run`)")
    add_common(p)
    p.add_argument("--count", type=int, default=5)
    p.add_argument("--out", type=Path, default=Path("specs/generated"))
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.set_defaults(func=_cmd_generate)


def _cmd_generate(args) -> int:
    from taskfactory import interaction_map
    from taskfactory.cli import prepare

    target, clone, sha = prepare(args)
    repo.git(clone, "checkout", "--quiet", "--detach", sha)
    imap = interaction_map.build(clone, sha, target.source_dirs, target.test_dir)
    ws = repo.Workspace.create(clone, sha, args.work_dir, target.pinned_test_deps)
    titles: list[str] = []
    for surface in [s for s in imap.surfaces if not s.id.startswith("misc:")][: args.count]:
        gen = Generator(imap, surface, clone, target.source_dirs, titles, model=args.model)
        try:
            spec = bundle_to_spec(parse_bundle(gen.first()), ws, target.source_dirs, surface.id)
        except (RuntimeError, ValueError, KeyError) as e:
            print(f"FAILED {surface.id}: {e}")
            continue
        spec.save(args.out / spec.id)
        titles.append(spec.title)
        print(f"saved {args.out / spec.id}  ({surface.id}: {spec.title})")
    return 0
