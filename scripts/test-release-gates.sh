#!/usr/bin/env bash
# Proves the release-readiness gates can fail and that run-tests.sh never reads as ready while one is pending (step 20b).
# Nothing here uses the network: the gates run on fixtures, and run-tests.sh runs against stub gate lists.
set -u
cd "$(dirname "$0")/.."
F=tests/fixtures/image-updater
failures=0
LAST="$(mktemp)"; trap 'rm -f "$LAST"' EXIT

# expect_exit <label> <wanted> <command...>
expect_exit() {
  local label=$1 wanted=$2; shift 2
  "$@" >"$LAST" 2>&1; local status=$?
  if [ "$status" -eq "$wanted" ]; then echo "PASS: $label (exit $status)"; else echo "FAIL: $label gave exit $status, wanted $wanted"; failures=$((failures + 1)); fi
}
expect_text() { # the last command's output must contain the text
  if grep -qF -- "$2" "$LAST"; then echo "PASS: $1"; else echo "FAIL: $1 (no '$2')"; failures=$((failures + 1)); fi
}

# --- Image Updater gate: a ConfigMap alone is not an installed controller ---
expect_exit "image-updater gate fails with only a ConfigMap" 1 bash scripts/check-image-updater.sh "$F/configmap-only"
expect_text "the failure says NOT READY" "NOT READY"
expect_exit "image-updater gate fails on an unpinned remote base (ref=TBD)" 1 bash scripts/check-image-updater.sh "$F/remote-tbd"
expect_exit "image-updater gate passes with a controller Deployment" 0 bash scripts/check-image-updater.sh "$F/with-deployment"
expect_exit "image-updater gate passes with a remote base pinned to a 40-character commit" 0 bash scripts/check-image-updater.sh "$F/remote-pinned"
expect_exit "image-updater gate is an error on a missing folder" 2 bash scripts/check-image-updater.sh "$F/does-not-exist"
expect_exit "the real repo is NOT READY for the Image Updater today" 1 bash scripts/check-image-updater.sh

# --- digest gate: placeholders only means nothing was checked, so PENDING (exit 3), never PASS ---
expect_exit "digest gate with only placeholder digests is pending" 3 env IMAGETOOLS=true bash scripts/check-digests.sh tests/fixtures/digests-placeholder
expect_text "it says PENDING, not PASS" "PENDING"

# --- run-tests.sh: GATE_LIST is a test seam, one "command|pending exit codes" per line ---
gates() { env GATE_LIST="$1" bash scripts/run-tests.sh gates; }
expect_exit "all gates passing reads ALL GATES PASS and exits 0" 0 gates $'true|1'
expect_text "the summary line says it" "ALL GATES PASS"
expect_exit "a pending gate exits 3" 3 gates $'true|1\nexit 1|1'
expect_text "the summary names the count" "NOT DEPLOYABLE YET: 1 gates PENDING or FAILING"
expect_exit "a gate that is pending by exit 3 also exits 3" 3 gates $'exit 3|3'
expect_exit "a gate that is broken (exit 2) is FAILING and exits 1" 1 gates $'exit 2|1 3'
expect_text "a broken gate is called FAILING" "FAILING"
expect_exit "two pending gates are counted" 3 gates $'exit 1|1\nexit 3|3'
expect_text "the count is 2" "NOT DEPLOYABLE YET: 2 gates"
expect_exit "an empty gate list is an error, never a pass" 2 gates ""

if [ "$failures" -eq 0 ]; then echo "PASS test-release-gates"; else echo "FAIL test-release-gates: $failures failure(s)"; exit 1; fi
