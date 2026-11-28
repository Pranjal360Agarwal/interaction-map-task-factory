#!/usr/bin/env bash
# End-to-end walkthrough used for the demo video.
#   scripts/demo.sh            seed specs, local validation (no Docker, no API key)
#   SOURCE=llm scripts/demo.sh Claude generates the specs (needs ANTHROPIC_API_KEY)
#   HARBOR=1 scripts/demo.sh   validate with real Harbor runs (needs Docker)
set -euo pipefail
cd "$(dirname "$0")/.."
SOURCE="${SOURCE:-seed}"
EXTRA=()
[[ "${HARBOR:-0}" == "1" ]] && EXTRA+=(--harbor)

step() { printf '\n\033[1m== %s ==\033[0m\n' "$*"; }

step "1. Interaction map of pallets/click @ 8.5.1"
python -m taskfactory map --target click --commit 8.5.1

step "2-9. Propose -> gates -> package -> validate -> mutation -> variation"
python -m taskfactory run --target click --commit 8.5.1 --source "$SOURCE" \
  --specs specs/click --count 5 --out tasks --evidence evidence "${EXTRA[@]}"

step "Result"
cat evidence/SUMMARY.md

step "One task package"
find tasks/option-conflicts-with -maxdepth 2 | sort
