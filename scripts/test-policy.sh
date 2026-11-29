#!/usr/bin/env bash
# Proves each workload rule can fail: the checker must exit 1 on each bad fixture AND name that rule
# in its output; the good fixture must pass. A missing checker (exit 2 or 127) never counts as a rejection.
# Fixture names: bad-<rule>.yaml, or bad-<rule>--<variant>.yaml when one rule has several cases.
set -u
cd "$(dirname "$0")/.."
DIR=tests/fixtures/policy
failures=0

for fixture in "$DIR"/bad-*.yaml; do
  rule=$(basename "$fixture" .yaml); rule=${rule#bad-}
  output=$(python3 scripts/policy_check.py "$fixture" 2>&1); exit_code=$?
  # The rule id in a fixture name is the id the checker prints; resources-cpu-request is a case of "resources".
  expected=${rule%%--*}; expected=${expected%%-cpu-request}
  if [ "$exit_code" -eq 1 ] && printf '%s' "$output" | grep -q "rule=$expected" && ! printf '%s' "$output" | grep -q Traceback; then
    echo "PASS: $rule rejected"
  else
    echo "FAIL: $rule gave exit $exit_code or did not name rule=$expected (or crashed)"; failures=$((failures + 1))
  fi
done

for good in "$DIR"/good*.yaml; do
  if python3 scripts/policy_check.py "$good" >/dev/null 2>&1; then
    echo "PASS: $(basename "$good") accepted"
  else
    echo "FAIL: $(basename "$good") was rejected"; failures=$((failures + 1))
  fi
done

# A folder with no manifests proves nothing, so it is a usage error (exit 2), never a pass.
empty="$(mktemp -d)"
python3 scripts/policy_check.py "$empty" >/dev/null 2>&1; exit_code=$?
rmdir "$empty"
if [ "$exit_code" -eq 2 ]; then
  echo "PASS: a folder with no manifests exits 2"
else
  echo "FAIL: a folder with no manifests gave exit $exit_code (expected 2)"; failures=$((failures + 1))
fi

if [ "$failures" -eq 0 ]; then echo "PASS test-policy"; else echo "FAIL test-policy: $failures failure(s)"; exit 1; fi
