#!/usr/bin/env bash
# Proves each guard can fail: runs it on a bad fixture and expects exit 1.
# A guard that passes on a bad fixture (or is missing) is itself a failure.
# Also proves the guards still scan when the folder name contains a space (step 1a).
set -u
cd "$(dirname "$0")/.."
F=tests/fixtures
failures=0

# expect_fail <name> <command...>
expect_fail() {
  local name="$1"; shift
  "$@" >/dev/null 2>&1
  local exit_code=$?
  # Exit 1 is the guards' "found a problem" code. 127 (script missing) must not count as a rejection.
  if [ "$exit_code" -eq 1 ]; then
    echo "PASS: $name rejects its bad fixture"
  else
    echo "FAIL: $name gave exit $exit_code on a bad fixture (expected 1)"; failures=$((failures + 1))
  fi
}

# expect_pass <name> <command...>
expect_pass() {
  local name="$1"; shift
  if "$@" >/dev/null 2>&1; then echo "PASS: $name accepted"; else echo "FAIL: $name was rejected"; failures=$((failures + 1)); fi
}

expect_fail "attribution (co-author line)" bash scripts/check-no-attribution.sh $F/attribution-coauthor.txt
expect_fail "attribution (generated-with line)" bash scripts/check-no-attribution.sh $F/attribution-generated.txt
expect_fail "attribution (tracked file)"   bash scripts/check-no-attribution.sh $F/attribution-files
expect_fail "secrets (Secret manifest)"     bash scripts/check-no-secrets.sh $F/secret-kind
expect_fail "secrets (private key block)"  bash scripts/check-no-secrets.sh $F/secret-key
expect_fail "secrets (ghp_ token)"         bash scripts/check-no-secrets.sh $F/secret-ghp
expect_fail "secrets (github_pat_ token)"  bash scripts/check-no-secrets.sh $F/secret-pat
expect_fail "secrets (stringData)"         bash scripts/check-no-secrets.sh $F/secret-stringdata
expect_fail "actions pinned (@v4)"         bash scripts/check-actions-pinned.sh $F/unpinned
expect_fail "actions pinned (docker://tag)" bash scripts/check-actions-pinned.sh $F/unpinned-docker
expect_pass "actions pinned (quoted SHA)"  bash scripts/check-actions-pinned.sh $F/pinned-quoted
expect_fail "LF (CRLF file)"               bash scripts/check-lf.sh $F/crlf

# Spaced-folder proof: the guards once printed PASS without scanning when the path had a space.
# Each bad fixture is copied under a folder whose name contains a space; the guard must still exit 1.
SPACED="$(mktemp -d "/tmp/guard test.XXXX")"
trap 'rm -rf "$SPACED"' EXIT
# spaced_fail <guard> <fixture-folder>
spaced_fail() {
  local copy="$SPACED/$2"
  mkdir -p "$copy" && cp -r "$F/$2/." "$copy/"
  expect_fail "$1 in a spaced folder ($2)" bash "scripts/$1.sh" "$copy"
}
spaced_fail check-no-secrets secret-kind
spaced_fail check-no-secrets secret-key
spaced_fail check-no-secrets secret-ghp
spaced_fail check-no-secrets secret-pat
spaced_fail check-no-secrets secret-stringdata
spaced_fail check-lf crlf
spaced_fail check-actions-pinned unpinned
spaced_fail check-actions-pinned unpinned-docker
spaced_fail check-no-attribution attribution-files

# The step-2 policy checker, same test: a bad fixture must exit 1 and name its rule; the good one must exit 0.
mkdir -p "$SPACED/policy" && cp "$F/policy/bad-privileged.yaml" "$F/policy/good.yaml" "$SPACED/policy/"
policy_out="$(python3 scripts/policy_check.py "$SPACED/policy/bad-privileged.yaml" 2>&1)"; policy_exit=$?
if [ "$policy_exit" -eq 1 ] && printf '%s' "$policy_out" | grep -q "rule=privileged"; then
  echo "PASS: policy checker rejects a bad fixture in a spaced folder"
else
  echo "FAIL: policy checker gave exit $policy_exit in a spaced folder (expected 1 naming rule=privileged)"; failures=$((failures + 1))
fi
expect_pass "policy checker (good.yaml in a spaced folder)" python3 scripts/policy_check.py "$SPACED/policy/good.yaml"

# The step-3 Argo rules, same test: every bad Argo fixture must exit 1 and name its rule from a spaced folder.
cp "$F"/policy/bad-app-*.yaml "$F"/policy/bad-project-*.yaml "$F/policy/good-argo.yaml" "$SPACED/policy/"
for fixture in "$SPACED"/policy/bad-app-*.yaml "$SPACED"/policy/bad-project-*.yaml; do
  rule=$(basename "$fixture" .yaml); rule=${rule#bad-}; rule=${rule%%--*}
  argo_out="$(python3 scripts/policy_check.py "$fixture" 2>&1)"; argo_exit=$?
  if [ "$argo_exit" -eq 1 ] && printf '%s' "$argo_out" | grep -q "rule=$rule"; then
    echo "PASS: policy checker rejects $rule in a spaced folder"
  else
    echo "FAIL: policy checker gave exit $argo_exit for $rule in a spaced folder"; failures=$((failures + 1))
  fi
done
expect_pass "policy checker (good-argo.yaml in a spaced folder)" python3 scripts/policy_check.py "$SPACED/policy/good-argo.yaml"

if [ "$failures" -eq 0 ]; then echo "PASS test-guards"; else echo "FAIL test-guards: $failures failure(s)"; exit 1; fi
