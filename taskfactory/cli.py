"""Command-line entry point.

    taskfactory map       --target click --commit 8.5.1
    taskfactory package   --target click --commit 8.5.1 --specs specs/click --out tasks
    taskfactory validate  tasks/<id> [--harbor]
    taskfactory generate  --target click --commit 8.5.1 --count 5   (Claude backend)
    taskfactory run       ... (map -> generate/seed -> gates -> package -> validate)
"""

from __future__ import annotations

import argparse
from pathlib import Path

from taskfactory import interaction_map, repo
from taskfactory.targets import get_target

DEFAULT_WORK = Path(".work")


def add_common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--target", default="click", help="click | zod | jsoncpp")
    p.add_argument("--commit", default="8.5.1", help="tag or sha of a stable upstream commit")
    p.add_argument("--work-dir", type=Path, default=DEFAULT_WORK)


def prepare(args) -> tuple:
    target = get_target(args.target)
    clone = repo.ensure_clone(target.url, args.work_dir / "repos" / target.name)
    sha = repo.resolve_commit(clone, args.commit)
    return target, clone, sha


def cmd_map(args) -> int:
    target, clone, sha = prepare(args)
    repo.git(clone, "checkout", "--quiet", "--detach", sha)
    imap = interaction_map.build(clone, sha, target.source_dirs, target.test_dir)
    out = args.out or args.work_dir / f"interaction-map-{target.name}-{sha[:12]}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(imap.to_json())
    out.with_suffix(".md").write_text(interaction_map.render_markdown(imap))
    print(interaction_map.render_markdown(imap))
    print(f"wrote {out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="taskfactory",
        description="Generate validated Harbor feature tasks from a repository commit.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("map", help="build the interaction map of the target at a commit")
    add_common(p)
    p.add_argument("--out", type=Path)
    p.set_defaults(func=cmd_map)

    for module in _stage_modules():
        module.register(sub, add_common, prepare)
    return parser


def _stage_modules():
    import importlib

    mods = []
    for name in ("taskfactory.packager", "taskfactory.validate", "taskfactory.llm", "taskfactory.pipeline"):
        try:
            mods.append(importlib.import_module(name))
        except ModuleNotFoundError as e:
            if e.name != name:
                raise
    return mods


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)
