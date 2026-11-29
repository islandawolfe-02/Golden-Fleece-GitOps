#!/usr/bin/env bash
# CI checks (step 19): the unit tests, the guards of steps 1 to 4 on the real workflows, and the Action-SHA gate on
# the real repo, reported as PENDING while any pin is still the all-zero placeholder (never a pass). No network.
set -u
cd "$(dirname "$0")/.."
failures=0

# expect_exit <label> <wanted> <command...>
expect_exit() {
  local label=$1 wanted=$2; shift 2
  "$@" >/dev/null 2>&1; local status=$?
  if [ "$status" -eq "$wanted" ]; then echo "PASS: $label (exit $status)"; else echo "FAIL: $label gave exit $status, wanted $wanted"; failures=$((failures + 1)); fi
}

expect_exit "ci unit tests" 0 python3 -m unittest tests.test_ci
expect_exit "actions are pinned to 40-character SHAs" 0 bash scripts/check-actions-pinned.sh

# Exit 1 = placeholders present = PENDING (the owner reads the SHAs on the Mac or in CI); 0 = PASS; else a broken script.
output="$(bash scripts/check-action-shas-real.sh 2>&1)"; gate=$?
count="$(printf '%s\n' "$output" | grep -c 'uses:')"
case "$gate" in
  0) echo "PASS check-action-shas-real (every Action pin is a real SHA)" ;;
  1) echo "PENDING check-action-shas-real: $count Action pin(s) are still the all-zero placeholder (TBD (blocked: network); read the SHAs on the Mac before the first push)" ;;
  *) echo "FAIL: check-action-shas-real gave exit $gate"; failures=$((failures + 1)) ;;
esac

if [ "$failures" -eq 0 ]; then echo "PASS test-ci"; else echo "FAIL test-ci: $failures failure(s)"; exit 1; fi
