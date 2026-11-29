#!/usr/bin/env bash
# Gate: no Action pin may still be the all-zero placeholder SHA (the real SHAs could not be read on the work laptop:
# TBD (blocked: network)). check-actions-pinned.sh only checks the SHA SHAPE; this checks it is a real commit.
# Usage: check-action-shas-real.sh [repo-root]   Exit 0 none left, 1 placeholders present, 2 no workflow folder.
set -u
root="${1:-$(dirname "$0")/..}"
[ -d "$root/.github/workflows" ] || { echo "FAIL: no workflows under $root"; exit 2; }
hits="$(grep -rnE 'uses:.*@0{40}([[:space:]]|$)' "$root/.github/workflows")"; found=$?
[ "$found" -le 1 ] || { echo "FAIL: the scan itself failed"; exit 2; }
if [ -n "$hits" ]; then
  printf '%s\n' "$hits"
  echo "FAIL: placeholder Action pin(s): $(printf '%s\n' "$hits" | wc -l) line(s)"
  exit 1
fi
echo "PASS check-action-shas-real"
