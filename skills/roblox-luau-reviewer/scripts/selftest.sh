#!/usr/bin/env bash
# Each fixture must produce its expected lead IDs; clean.luau must produce none.
set -u
cd "$(dirname "$0")/.."
status=0
expect() { out=$(python3 scripts/scan_luau.py "evals/fixtures/$1" | grep -v '^--'); shift; for id in "$@"; do echo "$out" | grep -q "$id" || { echo "MISSING $id in fixture"; status=1; }; done; }
expect dupe_trade.luau DUP-01 DUP-05 DUP-06 SEC-03 SEC-04
expect perf_bad.luau PERF-01 PERF-02 PERF-04 DEP SEC-07
expect deprecated.luau "tick()" "spawn()" "delay()" "body mover" "FindPartOnRay" "Animator" "lowercase" "Parent last"
expect sec_bad.luau SEC-01 SEC-02 SEC-05
expect pickup_race.luau DUP-10
expect pickup_destroy.luau DUP-10
expect dupe_trade.luau SEC-09
expect trade_blind.luau DUP-12
expect lock_jobid.luau DUP-11
expect remote_function.luau SEC-03 SEC-04 SEC-09 "'price'"
expect backdoor.luau SEC-05 SEC-10 SEC-11
expect lifecycle.luau LIFE-01 DUP-13
for file in store_redeem store_helpers store_session; do
  python3 scripts/scan_luau.py "evals/fixtures/$file.luau" | grep -q "DUP-01  \[Critical\]" || { echo "MISSING critical DUP-01 in $file"; status=1; }
done
expect store_session.luau DUP-03 DUP-04
expect store_module.luau "DUP-01  \[High\]"
if python3 scripts/scan_luau.py evals/fixtures/store_ok.luau | grep -E "DUP-01|PERF-02|Critical|High" | grep -q .; then echo "store_ok.luau raised a false alarm"; status=1; fi
if python3 scripts/scan_luau.py evals/fixtures/store_switch.luau | grep -qE "Critical|High"; then echo "store_switch.luau raised a false alarm"; status=1; fi
if python3 scripts/scan_luau.py evals/fixtures/comments.luau | grep -v '^--' | grep -q .; then echo "comments.luau produced leads"; status=1; fi
if python3 scripts/scan_luau.py evals/fixtures/pickup_ok.luau | grep -q DUP-10; then echo "pickup_ok false DUP-10"; status=1; fi
if python3 scripts/scan_luau.py evals/fixtures/clean.luau | grep -v '^--' | grep -q .; then echo "clean.luau produced leads"; status=1; fi
python3 scripts/benchmark.py || status=1
[ $status -eq 0 ] && echo "selftest ok"
exit $status
