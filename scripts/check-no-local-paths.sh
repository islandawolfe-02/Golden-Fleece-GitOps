#!/usr/bin/env bash
# Guard (step 20b): tracked text must not name a personal folder: a Windows user path, a WSL user path, or a Linux
# home folder or a macOS /Users folder with a real name in it. A placeholder in angle brackets is fine.
# One letter of each phrase is bracketed in the pattern so this file does not match itself (as in check-no-attribution).
# Usage: check-no-local-paths.sh [folder]   no argument: every tracked file outside tests/fixtures.
# Exit 0 clean, 1 found, 2 the scan itself failed.
set -u
PATTERN='[A-Za-z]:[\/]+User[s][\/]|/mnt/[a-z]/User[s]/|/hom[e]/[^<[:space:]/]+/|/User[s]/[^<[:space:]/]+/'
source "$(dirname "$0")/lib-guards.sh"

if [ -n "${1:-}" ]; then
  root="$(guard_root "$1")" || exit 2
  hits="$(list_repo_files "$root" | files_matching -E -e "$PATTERN")"; scan_exit=$?
else
  cd "$(dirname "$0")/.." || exit 2
  hits="$(git ls-files -z -- . ':!tests/fixtures' | drop_allowlisted "$PWD" | files_matching -E -e "$PATTERN")"; scan_exit=$?
fi
if [ "$scan_exit" -ne 0 ]; then echo "FAIL check-no-local-paths: the scan itself failed"; exit 2; fi
if [ -n "$hits" ]; then
  echo "FAIL check-no-local-paths: a personal folder path is in: $hits"
  exit 1
fi
echo "PASS check-no-local-paths"
