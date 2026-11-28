"""Supported target repositories and how to build/test them.

Only the three repositories allowed by the hackathon rules are listed. The
pipeline is generic over this table; generation and validation have been
exercised end to end for ``click``.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Target:
    name: str
    url: str
    license: str
    language: str
    source_dirs: tuple[str, ...]
    test_dir: str
    docker_base: str
    install_cmd: str
    test_runner: str
    #: Extra pip packages pinned for reproducibility inside the task image.
    pinned_test_deps: tuple[str, ...] = field(default_factory=tuple)


TARGETS: dict[str, Target] = {
    "click": Target(
        name="click",
        url="https://github.com/pallets/click.git",
        license="BSD-3-Clause",
        language="python",
        source_dirs=("src/click",),
        test_dir="tests",
        docker_base="python:3.14-slim",
        install_cmd="pip install --no-cache-dir -e .",
        test_runner="pytest",
        pinned_test_deps=("pytest==9.2.0",),
    ),
    "zod": Target(
        name="zod",
        url="https://github.com/colinhacks/zod.git",
        license="MIT",
        language="typescript",
        source_dirs=("packages/zod/src",),
        test_dir="packages/zod/src",
        docker_base="node:22-slim",
        install_cmd="corepack enable && pnpm install && pnpm build",
        test_runner="vitest",
    ),
    "jsoncpp": Target(
        name="jsoncpp",
        url="https://github.com/open-source-parsers/jsoncpp.git",
        license="MIT OR Unlicense",
        language="cpp",
        source_dirs=("src/lib_json", "include/json"),
        test_dir="src/test_lib_json",
        docker_base="gcc:14",
        install_cmd="cmake -S . -B build && cmake --build build -j",
        test_runner="ctest",
    ),
}


def get_target(name: str) -> Target:
    try:
        return TARGETS[name]
    except KeyError:
        raise SystemExit(f"Unknown target {name!r}; choose one of {sorted(TARGETS)}")
