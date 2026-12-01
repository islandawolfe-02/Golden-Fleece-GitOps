#!/usr/bin/env bash
# Proves check_egress_config.py can fail (step 12): the real folder passes, and each deliberate break of a copy is
# caught (exit 1). The copies live in a folder whose name contains a space, as the real repo's folder does.
# Static only: nginx is never started here; "nginx -t" and the stub-model request test are CI steps (pending (CI)).
set -u
cd "$(dirname "$0")/.."
WORK="$(mktemp -d "/tmp/egress test.XXXX")"
trap 'rm -rf "$WORK"' EXIT
failures=0
SRC=base/egress-gateway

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

expect_exit "the real egress-gateway folder passes" 0 python3 scripts/check_egress_config.py "$SRC"
broken_copy second-route nginx.conf 's#^\( *\)location / {#\1location = /api/other {\
\1  proxy_pass http://model.gf-external.svc.cluster.local:5056;\
\1}\
\1location / {#'
expect_exit "a second proxied route is caught" 1 python3 scripts/check_egress_config.py "$WORK/second-route"
broken_copy read-timeout-400 nginx.conf 's/proxy_read_timeout 300ms/proxy_read_timeout 400ms/'
expect_exit "a read timeout of 400 ms (not below) is caught" 1 python3 scripts/check_egress_config.py "$WORK/read-timeout-400"
broken_copy read-timeout-seconds nginx.conf 's/proxy_read_timeout 300ms/proxy_read_timeout 1s/'
expect_exit "a read timeout in seconds above 400 ms is caught" 1 python3 scripts/check_egress_config.py "$WORK/read-timeout-seconds"
broken_copy retries-on nginx.conf 's/proxy_next_upstream off/proxy_next_upstream error timeout/'
expect_exit "retries turned on are caught" 1 python3 scripts/check_egress_config.py "$WORK/retries-on"
broken_copy no-403-default nginx.conf 's/return 403/return 404/'
expect_exit "a default that is not 403 is caught" 1 python3 scripts/check_egress_config.py "$WORK/no-403-default"
broken_copy no-rate-limit nginx.conf 's/^ *limit_req zone=.*$//'
expect_exit "a route with no rate limit is caught" 1 python3 scripts/check_egress_config.py "$WORK/no-rate-limit"
broken_copy no-size-limit nginx.conf 's/^ *client_max_body_size.*$//'
expect_exit "no request size limit is caught" 1 python3 scripts/check_egress_config.py "$WORK/no-size-limit"
broken_copy no-request-id nginx.conf 's/"requestId"/"rid"/'
expect_exit "a log line without the request id is caught" 1 python3 scripts/check_egress_config.py "$WORK/no-request-id"
broken_copy snake-case-request-id nginx.conf 's/"requestId"/"request_id"/'
expect_exit "the old snake_case key is caught (ADR 0009 key parity)" 1 python3 scripts/check_egress_config.py "$WORK/snake-case-request-id"
broken_copy shipper-read-write deployment.yaml '/mountPath: \/var\/log\/egress/ s/, readOnly: true//'
expect_exit "a log shipper mounting the log volume read-write is caught" 1 python3 scripts/check_egress_config.py "$WORK/shipper-read-write"
broken_copy unbounded-buffer fluent-bit.conf 's/^ *Mem_Buf_Limit.*$//'
expect_exit "a shipper with no memory buffer cap is caught" 1 python3 scripts/check_egress_config.py "$WORK/unbounded-buffer"
broken_copy unbounded-retry fluent-bit.conf 's/Retry_Limit .*/Retry_Limit no_limits/'
expect_exit "a shipper that retries forever is caught" 1 python3 scripts/check_egress_config.py "$WORK/unbounded-retry"
broken_copy request-id-label fluent-bit.conf 's/Labels .*/Labels session=x, source=egress, request_id=y/'
expect_exit "a Loki label per request id is caught" 1 python3 scripts/check_egress_config.py "$WORK/request-id-label"
mkdir -p "$WORK/empty"
expect_exit "a folder with no config is caught" 1 python3 scripts/check_egress_config.py "$WORK/empty"
expect_exit "a missing folder exits 2" 2 python3 scripts/check_egress_config.py "$WORK/nowhere"

if [ "$failures" -eq 0 ]; then echo "PASS test-egress"; else echo "FAIL test-egress: $failures failure(s)"; exit 1; fi
