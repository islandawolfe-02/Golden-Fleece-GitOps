#!/bin/sh
set -eu
label=$1
output=$2
shift 2
attempt=1
while [ "$attempt" -le 2 ]; do
    log="/receipts/$label-attempt-$attempt.stderr"
    part="$output.attempt-$attempt"
    status=0
    timeout -k 5 120 "$@" > "$part" 2> "$log" || status=$?
    cat "$log" >&2
    if [ "$status" -eq 0 ]; then
        mv "$part" "$output"
        exit 0
    fi
    cat "$part" >&2
    printf 'Fetch %s attempt %s failed (exit %s).\n' "$label" "$attempt" "$status" >&2
    if grep -qE 'SECURITY ERROR|checksum mismatch' "$log"; then exit "$status"; fi
    if [ "$attempt" -eq 2 ]; then exit "$status"; fi
    attempt=$((attempt + 1))
    sleep 2
done
