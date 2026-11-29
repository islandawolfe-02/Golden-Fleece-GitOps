#!/usr/bin/env bash
# Proves each workload rule can fail: the checker must exit 1 on each bad fixture AND name that rule
# in its output; the good fixture must pass. A missing checker (exit 2 or 127) never counts as a rejection.
set -u
cd "$(dirname "$0")/.."
DIR=tests/fixtures/policy
failures=0

for fixture in "$DIR"/bad-*.yaml; do
  rule=$(basename "$fixture" .yaml); rule=${rule#bad-}
  output=$(python3 scripts/policy_check.py "$fixture" 2>&1); exit_code=$?
  # The rule id in a fixture name is the id the checker prints; resources-cpu-request is a case of "resources".
  expected=${rule%%-cpu-request}
  if [ "$exit_code" -eq 1 ] && printf '%s' "$output" | grep -q "rule=$expected"; then
    echo "PASS: $rule rejected"
  else
    echo "FAIL: $rule gave exit $exit_code or did not name rule=$expected"; failures=$((failures + 1))
  fi
done

if python3 scripts/policy_check.py "$DIR/good.yaml" >/dev/null 2>&1; then
  echo "PASS: good fixture accepted"
else
  echo "FAIL: good fixture was rejected"; failures=$((failures + 1))
fi

if [ "$failures" -eq 0 ]; then echo "PASS test-policy"; else echo "FAIL test-policy: $failures failure(s)"; exit 1; fi
