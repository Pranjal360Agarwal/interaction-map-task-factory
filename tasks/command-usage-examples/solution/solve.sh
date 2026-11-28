#!/bin/bash
# Oracle: apply the reference implementation to the repository in /app.
set -euo pipefail
cd /app
git apply --whitespace=nowarn /solution/solution.patch
git status --short
