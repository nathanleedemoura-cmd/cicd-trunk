#!/usr/bin/env bash
# Deploy everything in this repo into the ACTIVE wxO environment, in dependency order:
#   1. tools   (tools/*.py, with tools/requirements.txt)
#   2. agents  (agents/*.yaml), stamped with the commit SHA so you can see in the
#              wxO UI exactly which commit is running
#   3. deploy  each agent from draft to live
# The same script runs for dev, test and prod; only the login before it differs.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
SHA="$(git rev-parse HEAD 2>/dev/null || echo local)"   # the commit actually checked out
SHORT_SHA="${SHA:0:7}"
STAGE_DIR="$(mktemp -d)"

shopt -s nullglob
tools=(tools/*.py)
agents=(agents/*.yaml agents/*.yml)

if [ ${#tools[@]} -eq 0 ] && [ ${#agents[@]} -eq 0 ]; then
  echo "Nothing to deploy yet: agents/ and tools/ are empty."
  exit 0
fi

echo "== Tools =="
for t in "${tools[@]}"; do
  echo "-> $t"
  if [ -f tools/requirements.txt ]; then
    orchestrate tools import -k python -f "$t" -r tools/requirements.txt
  else
    orchestrate tools import -k python -f "$t"
  fi
done

echo "== Agents (build $SHORT_SHA) =="
deployed=()
for a in "${agents[@]}"; do
  staged="$STAGE_DIR/$(basename "$a")"
  name=$(python scripts/stamp_agent.py "$a" "$staged" "$SHORT_SHA" "${RELEASE:-}")
  echo "-> $a  (agent: $name)"
  orchestrate agents import -f "$staged"
  deployed+=("$name")
done

echo "== Deploy draft -> live =="
for name in "${deployed[@]}"; do
  orchestrate agents deploy --name "$name"
done

echo "Deployed build $SHORT_SHA: ${deployed[*]:-no agents}"
