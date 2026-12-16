#!/usr/bin/env bash
# Confirms the linter can fail: every bad_* fixture must fail, good_* must pass, docs must pass.
set -u
cd "$(dirname "$0")/.."
status=0
for f in evals/fixtures/bad_*.luau; do
  python3 scripts/lint_luau.py "$f" >/dev/null && { echo "NOT CAUGHT: $f"; status=1; }
done
for f in evals/fixtures/good_*.luau; do
  python3 scripts/lint_luau.py "$f" >/dev/null || { echo "FALSE POSITIVE: $f"; status=1; }
done
python3 scripts/lint_luau.py references/*.md >/dev/null || { echo "reference samples fail lint"; python3 scripts/lint_luau.py references/*.md | grep -v '^ok'; status=1; }
[ $status -eq 0 ] && echo "selftest ok"
exit $status
