#!/bin/bash
# Harbor verifier entry point. Grades the repository in /app and writes
# /logs/verifier/reward.txt (see grade.py for the reward rule).
set -euo pipefail
mkdir -p /logs/verifier
cd /app
python /tests/grade.py --repo /app --tests-dir /tests --out /logs/verifier
