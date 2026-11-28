"""pytest plugin: write {nodeid: outcome} to the JSON file named by $TF_REPORT.

Outcome is "passed", "failed" (any failing phase, including setup/teardown
errors), or "skipped" (includes xfail/xpass, which are never graded).
Shipped inside every task's tests/ directory and loaded with ``-p tf_report``.
"""

import json
import os

_outcomes = {}


def pytest_runtest_logreport(report):
    current = _outcomes.get(report.nodeid)
    if report.failed:
        _outcomes[report.nodeid] = "failed"
    elif report.skipped or hasattr(report, "wasxfail"):
        if current != "failed":
            _outcomes[report.nodeid] = "skipped"
    elif report.when == "call" and current is None:
        _outcomes[report.nodeid] = "passed"


def pytest_collectreport(report):
    if report.failed:
        _outcomes[f"{report.nodeid}::<collection>"] = "failed"


def pytest_sessionfinish(session, exitstatus):
    path = os.environ.get("TF_REPORT")
    if path:
        with open(path, "w") as f:
            json.dump(_outcomes, f, indent=0, sort_keys=True)
