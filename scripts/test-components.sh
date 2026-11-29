#!/usr/bin/env bash
# Component checks (steps 8 to 18): the unit tests on the raw base/<component> YAML, and the policy checker run on
# a copy placed in a folder whose name contains a space (as the real repo's folder does). No render, no network.
set -u
cd "$(dirname "$0")/.."
SPACED="$(mktemp -d "/tmp/components test.XXXX")"  # a space in the path on purpose
trap 'rm -rf "$SPACED"' EXIT
failures=0

# expect_exit <label> <wanted> <command...>
expect_exit() {
  local label=$1 wanted=$2; shift 2
  "$@" >/dev/null 2>&1; local status=$?
  if [ "$status" -eq "$wanted" ]; then echo "PASS: $label (exit $status)"; else echo "FAIL: $label gave exit $status, wanted $wanted"; failures=$((failures + 1)); fi
}

expect_exit "component unit tests" 0 python3 -m unittest tests.test_components
for component in base/*/; do
  name=$(basename "$component")
  [ "$name" = "network-policies" ] && continue  # checked by test-netpol.sh
  expect_exit "policy_check accepts base/$name" 0 python3 scripts/policy_check.py "$component"
  mkdir -p "$SPACED/$name" && cp -r "$component". "$SPACED/$name/"
  expect_exit "policy_check accepts base/$name from a spaced folder" 0 python3 scripts/policy_check.py "$SPACED/$name"
done

if [ "$failures" -eq 0 ]; then echo "PASS test-components"; else echo "FAIL test-components: $failures failure(s)"; exit 1; fi
