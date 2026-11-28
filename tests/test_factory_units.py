"""Fast unit tests for pipeline components (no network, no target repo)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from taskfactory import llm, mutation, variation
from taskfactory.interaction_map import InteractionMap, Surface, Symbol
from taskfactory.repo import Workspace
from taskfactory.spec import FeatureSpec

PATCH = """diff --git a/src/pkg/core.py b/src/pkg/core.py
--- a/src/pkg/core.py
+++ b/src/pkg/core.py
@@ -1,4 +1,10 @@
 def f(x):
+    \"\"\"Doc mentions a or b and == here.\"\"\"
+    if x == 1:
+        return True
+    # comment with and
+    for y in range(3):
+        continue
     return x
"""


def test_added_lines_skip_docstrings_and_comments():
    lines = [t.strip() for _, _, t in mutation.added_lines(PATCH)]
    assert lines == ["if x == 1:", "return True", "for y in range(3):", "continue"]


def test_generate_mutants_one_per_line_and_no_for_in():
    ms = mutation.generate(PATCH, limit=10)
    ops = [(m.original, m.operator) for m in ms]
    assert ("if x == 1:", "eq->ne") in ops
    assert ("return True", "true->false") in ops
    assert all(m.operator != "in->not-in" for m in ms)
    assert len({m.line for m in ms}) == len(ms)


def _spec(id_, surface, instruction):
    return FeatureSpec(id=id_, title=id_, surface=surface, summary="", new_symbols=["x"],
                       instruction=instruction, solution_patch=PATCH, feature_test="def test_a(): pass\n")


def _imap():
    return InteractionMap(repo=".", commit="0" * 40,
                          symbols=[Symbol("f", "src/pkg/core.py", "function", 1, 20)],
                          surfaces=[Surface("a", "A"), Surface("b", "B")],
                          test_links={}, constructor_kwargs={})


def test_variation_flags_shared_surface_and_overlap():
    rep = variation.check([_spec("one-x", "a", "alpha beta gamma"),
                           _spec("two-x", "a", "delta epsilon")], _imap())
    assert not rep.ok
    assert any("share surface" in p for p in rep.problems)
    assert any("patches overlap" in p for p in rep.problems)


def test_variation_text_similarity():
    assert variation.jaccard(variation.words("Parse the alias names"),
                             variation.words("parse alias names quickly")) > 0.5


def test_spec_shape_rejects_test_edits():
    s = _spec("bad-spec", "a", "text")
    s.solution_patch = "diff --git a/tests/test_x.py b/tests/test_x.py\n"
    assert any("must not touch tests" in p for p in s.validate_shape())


RESPONSE = '''<spec_toml>
id = "shout-mode"
title = "Shout mode"
surface = "a"
summary = "s"
difficulty = "easy"
new_symbols = ["shout"]
tags = []
</spec_toml>
<instruction>
Add `shout`.
</instruction>
<edit file="src/pkg/core.py">
<search>
def f(x):
    return x
</search>
<replace>
def f(x, shout=False):
    return str(x).upper() if shout else x
</replace>
</edit>
<feature_test>
```python
def test_shout():
    pass
```
</feature_test>'''


def test_parse_bundle_and_apply_edits(tmp_path):
    bundle = llm.parse_bundle(RESPONSE)
    assert bundle.meta["id"] == "shout-mode" and len(bundle.edits) == 1
    assert bundle.feature_test.startswith("def test_shout")

    root = tmp_path / "repo"
    (root / "src/pkg").mkdir(parents=True)
    (root / "src/pkg/core.py").write_text("def f(x):\n    return x\n")
    for cmd in (["init", "-q"], ["add", "."], ["-c", "user.email=a@b", "-c", "user.name=a",
                                               "commit", "-qm", "init"]):
        subprocess.run(["git", *cmd], cwd=root, check=True)
    ws = Workspace(root=root, python=Path(sys.executable))
    spec = llm.bundle_to_spec(bundle, ws, ("src/pkg",), "a")
    assert "+def f(x, shout=False):" in spec.solution_patch
    assert (root / "src/pkg/core.py").read_text() == "def f(x):\n    return x\n"  # reset after diff

    bundle.edits[0].search = "not there"
    with pytest.raises(ValueError, match="matches 0 times"):
        llm.apply_edits(ws, bundle.edits, ("src/pkg",))
    bundle.edits[0].file = "tests/test_x.py"
    with pytest.raises(ValueError, match="outside source"):
        llm.apply_edits(ws, bundle.edits, ("src/pkg",))


def test_grade_script_reward_rule(tmp_path):
    """Run the shipped grade.py against a toy repo to check the reward formula."""
    from taskfactory.packager import TEMPLATES

    root = tmp_path / "repo"
    (root / "tests").mkdir(parents=True)
    (root / "tests/test_old.py").write_text("def test_old():\n    assert True\n")
    for cmd in (["init", "-q"], ["add", "."], ["-c", "user.email=a@b", "-c", "user.name=a",
                                               "commit", "-qm", "init"]):
        subprocess.run(["git", *cmd], cwd=root, check=True)
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True,
                         text=True).stdout.strip()

    tests = tmp_path / "task_tests"
    (tests / "feature").mkdir(parents=True)
    for name in ("grade.py", "tf_report.py"):
        (tests / name).write_text((TEMPLATES / name).read_text())
    (tests / "feature/test_new.py").write_text(
        "import os\n\ndef test_a():\n    assert os.path.exists('FEATURE')\n\ndef test_b():\n    assert True\n")
    (tests / "meta.json").write_text(json.dumps({"base_commit": sha, "test_dir": "tests"}))
    (tests / "fail_to_pass.json").write_text(json.dumps(["tests/test_new.py::test_a"]))
    (tests / "pass_to_pass.json").write_text(json.dumps(["tests/test_old.py::test_old",
                                                         "tests/test_new.py::test_b"]))

    def grade():
        out = tmp_path / "out"
        subprocess.run([sys.executable, str(tests / "grade.py"), "--repo", str(root),
                        "--tests-dir", str(tests), "--out", str(out)], check=True, capture_output=True)
        return json.loads((out / "grading.json").read_text())["reward"]

    assert grade() == 0.0
    (root / "FEATURE").write_text("")
    assert grade() == 1.0
    # tampering with a regression test is undone by grade.py (restored from base commit)
    (root / "tests/test_old.py").write_text("def test_old():\n    assert False\n")
    assert grade() == 1.0
