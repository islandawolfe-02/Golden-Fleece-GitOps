#!/usr/bin/env bash
# Guard: no Secret manifest, private key, access token or stringData in the repo.
# Secrets are made by hand on the Mac, never stored in Git.
# Usage: check-no-secrets.sh [folder]   (default: the repo root)
# The patterns are written as regexes so this file does not match itself.
set -u
source "$(dirname "$0")/lib-guards.sh"
root="$(guard_root "${1:-}")" || exit 2

PATTERNS=(
  'kind:[[:space:]]*Secret'
  '-----BEGIN [A-Z ]*PRIVATE KEY-----'
  'ghp_[A-Za-z0-9]{20,}'
  'github_pat_[A-Za-z0-9_]{20,}'
  '^[[:space:]]*stringData:'
)

failures=0
for pattern in "${PATTERNS[@]}"; do
  hits="$(list_repo_files "$root" | files_matching -E -e "$pattern")"; scan_exit=$?
  if [ "$scan_exit" -ne 0 ]; then echo "FAIL check-no-secrets: the scan itself failed"; exit 2; fi
  if [ -n "$hits" ]; then
    echo "FAIL: pattern '$pattern' found in: $hits"
    failures=$((failures + 1))
  fi
done

if [ "$failures" -eq 0 ]; then echo "PASS check-no-secrets"; else echo "FAIL check-no-secrets: $failures pattern(s)"; exit 1; fi
