#!/usr/bin/env bash
# Guard: every GitHub Action in a workflow is pinned to a full 40-character commit SHA.
# Why: a tag like @v4 can be moved to different code later; a SHA cannot.
# Usage: check-actions-pinned.sh [folder]   (default: the repo root)
set -u
source "$(dirname "$0")/lib-guards.sh"
root="$(guard_root "${1:-}")"

failures=0
if [ -d "$root/.github/workflows" ]; then
  # A "uses:" line that is not a local action (./) and does not end in @<40 hex>.
  bad="$(grep -rnE '^[[:space:]-]*uses:' "$root/.github/workflows" \
         | grep -vE 'uses:[[:space:]]*\./' \
         | grep -vE '@[0-9a-f]{40}([[:space:]]|$)')"
  if [ -n "$bad" ]; then
    echo "FAIL: action not pinned to a 40-character SHA:"
    echo "$bad"
    failures=1
  fi
fi

if [ "$failures" -eq 0 ]; then echo "PASS check-actions-pinned"; else echo "FAIL check-actions-pinned"; exit 1; fi
