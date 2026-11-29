#!/usr/bin/env bash
# App-of-apps checks (step 18): the unit tests, check_apps on the real repo (also from a folder with a space in its
# name), and policy_check on apps/ (Argo rules: project, destination, repo, prune, selfHeal, wave, finalizer).
set -u
cd "$(dirname "$0")/.."
SPACED="$(mktemp -d "/tmp/apps test.XXXX")"  # a space in the path on purpose
trap 'rm -rf "$SPACED"' EXIT
failures=0

# expect_exit <label> <wanted> <command...>
expect_exit() {
  local label=$1 wanted=$2; shift 2
  "$@" >/dev/null 2>&1; local status=$?
  if [ "$status" -eq "$wanted" ]; then echo "PASS: $label (exit $status)"; else echo "FAIL: $label gave exit $status, wanted $wanted"; failures=$((failures + 1)); fi
}

expect_exit "apps unit tests" 0 python3 -m unittest tests.test_apps
expect_exit "check_apps accepts the real repo" 0 python3 scripts/check_apps.py
mkdir -p "$SPACED/repo/base/session-store" && cp -r apps overlays "$SPACED/repo/" && cp base/session-store/pvc.yaml "$SPACED/repo/base/session-store/"
expect_exit "check_apps accepts a copy in a spaced folder" 0 python3 scripts/check_apps.py "$SPACED/repo"
expect_exit "policy_check accepts apps/" 0 python3 scripts/policy_check.py apps
expect_exit "policy_check accepts apps/ from a spaced folder" 0 python3 scripts/policy_check.py "$SPACED/repo/apps"

if [ "$failures" -eq 0 ]; then echo "PASS test-apps"; else echo "FAIL test-apps: $failures failure(s)"; exit 1; fi
