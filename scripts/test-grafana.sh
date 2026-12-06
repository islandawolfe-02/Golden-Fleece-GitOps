#!/usr/bin/env bash
# Proves check_grafana.py can fail (step 9): the real folder passes, and each deliberate break of a copy is caught
# (exit 1). The copies live in a folder whose name contains a space, as the real repo's folder does.
set -u
cd "$(dirname "$0")/.."
WORK="$(mktemp -d "/tmp/grafana test.XXXX")"
trap 'rm -rf "$WORK"' EXIT
failures=0
SRC=base/grafana
DASH=dashboards/request-trace.json

# expect_exit <label> <wanted> <command...>
expect_exit() {
  local label=$1 wanted=$2; shift 2
  "$@" >/dev/null 2>&1; local status=$?
  if [ "$status" -eq "$wanted" ]; then echo "PASS: $label (exit $status)"; else echo "FAIL: $label gave exit $status, wanted $wanted"; failures=$((failures + 1)); fi
}

# broken_copy <name> <file> <sed expression>: copies the folder and edits one file in the copy.
# A copy that could not be made or that the edit did not change would make the "is caught" checks vacuous.
broken_copy() {
  mkdir -p "$WORK/$1" && cp -r "$SRC/." "$WORK/$1/" && sed -i.bak "$3" "$WORK/$1/$2" && ! cmp -s "$SRC/$2" "$WORK/$1/$2" \
    || { echo "FAIL: could not make the broken copy $1"; failures=$((failures + 1)); }
}

expect_exit "the real grafana folder passes" 0 python3 scripts/check_grafana.py "$SRC"
broken_copy wrong-uid datasource-loki.conf 's/uid: academy-loki/uid: other-loki/'
expect_exit "a datasource uid other than academy-loki is caught" 1 python3 scripts/check_grafana.py "$WORK/wrong-uid"
broken_copy local-url datasource-loki.conf 's#url: http://loki\.[^ ]*#url: http://localhost:3100#'
expect_exit "a datasource that is not the cluster Loki URL is caught" 1 python3 scripts/check_grafana.py "$WORK/local-url"
broken_copy no-filter "$DASH" 's/ |= \\"\$request_id\\"//'
expect_exit "a panel query without the request_id filter is caught" 1 python3 scripts/check_grafana.py "$WORK/no-filter"
broken_copy bad-json "$DASH" '$ s/}$//'
expect_exit "a dashboard that is not valid JSON is caught" 1 python3 scripts/check_grafana.py "$WORK/bad-json"
broken_copy edited-supplied dashboards/hint-request-evidence.json 's/Hint request evidence/Hint evidence/'
expect_exit "an edited supplied dashboard is caught by its SHA-256" 1 python3 scripts/check_grafana.py "$WORK/edited-supplied"
mkdir -p "$WORK/no-provisioning"
expect_exit "a folder with no provisioning is caught" 1 python3 scripts/check_grafana.py "$WORK/no-provisioning"
expect_exit "a missing folder exits 2" 2 python3 scripts/check_grafana.py "$WORK/nowhere"

expect_exit "build context boundary checks" 0 python3 images/grafana/prepare.py --self-test
expect_exit "scan identity and inventory checks" 0 python3 scripts/check-grafana-scan.py --self-test
expect_exit "native runtime helper checks" 0 python3 scripts/check-grafana-runtime.py --self-test

if [ "$failures" -eq 0 ]; then echo "PASS test-grafana"; else echo "FAIL test-grafana: $failures failure(s)"; exit 1; fi
