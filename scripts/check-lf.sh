#!/usr/bin/env bash
# Guard: no text file has CRLF line endings (files made on Windows must stay LF for the Mac).
# Usage: check-lf.sh [folder]   (default: the repo root)
set -u
source "$(dirname "$0")/lib-guards.sh"
root="$(guard_root "${1:-}")" || exit 2

# -I (inside files_matching) skips binary files; the carriage return is passed as a real character.
hits="$(list_repo_files "$root" | files_matching -F -e "$(printf '\r')")"; scan_exit=$?
if [ "$scan_exit" -ne 0 ]; then echo "FAIL check-lf: the scan itself failed"; exit 2; fi
if [ -n "$hits" ]; then
  echo "FAIL check-lf: CRLF found in: $hits"
  exit 1
fi
echo "PASS check-lf"
