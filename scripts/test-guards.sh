#!/usr/bin/env bash
# Proves each guard can fail: runs it on a bad fixture and expects a non-zero exit.
# A guard that passes on a bad fixture (or is missing) is itself a failure.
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

expect_fail "attribution (Co-Authored-By)" bash scripts/check-no-attribution.sh $F/attribution-coauthor.txt
expect_fail "attribution (Generated with)" bash scripts/check-no-attribution.sh $F/attribution-generated.txt
expect_fail "secrets (kind: Secret)"       bash scripts/check-no-secrets.sh $F/secret-kind
expect_fail "secrets (private key block)"  bash scripts/check-no-secrets.sh $F/secret-key
expect_fail "secrets (ghp_ token)"         bash scripts/check-no-secrets.sh $F/secret-ghp
expect_fail "secrets (github_pat_ token)"  bash scripts/check-no-secrets.sh $F/secret-pat
expect_fail "secrets (stringData)"         bash scripts/check-no-secrets.sh $F/secret-stringdata
expect_fail "actions pinned (@v4)"         bash scripts/check-actions-pinned.sh $F/unpinned
expect_fail "LF (CRLF file)"               bash scripts/check-lf.sh $F/crlf

if [ "$failures" -eq 0 ]; then echo "PASS test-guards"; else echo "FAIL test-guards: $failures failure(s)"; exit 1; fi
