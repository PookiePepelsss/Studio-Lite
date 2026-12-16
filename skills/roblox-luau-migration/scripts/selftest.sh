#!/usr/bin/env bash
# The legacy fixture must report each planted issue; the modern one must report nothing.
set -u
cd "$(dirname "$0")/.."
status=0
out=$(python3 scripts/inventory.py evals/fixtures/legacy.lua)
for item in "wait x1" "spawn x1" "body movers x1" "FindPartOnRay x1" "Instance.new(parent) x1" "SetAsync x1" "GetAsync+SetAsync x1" "polling loop x1" "not strict x1"; do
  echo "$out" | grep -qF "$item" || { echo "MISSING: $item"; status=1; }
done
python3 scripts/inventory.py evals/fixtures/modern.luau | grep -q "1 files scanned, 0 need work" || { echo "modern fixture flagged"; status=1; }
[ $status -eq 0 ] && echo "selftest ok"
exit $status
