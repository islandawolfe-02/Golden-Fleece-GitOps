#!/usr/bin/env bash
# Guard: no tool or co-author attribution in commit messages or tracked files (owner rule).
# Usage: check-no-attribution.sh [message-file | folder]
#   no argument: every commit message in this repo, plus every tracked file outside tests/fixtures
#                (evidence files are scanned unless allowlisted by exact content)
#   a file:      that file is treated as a commit message
#   a folder:    every file under it (used by the self-test)
# The pattern brackets one letter of each phrase so this file does not match itself.
set -u
PATTERN='co-authored-b[y]|generated wit[h]'
source "$(dirname "$0")/lib-guards.sh"

if [ -n "${1:-}" ] && [ -f "$1" ]; then
  if grep -qiE "$PATTERN" -- "$1"; then hits="$1"; else hits=""; fi
elif [ -n "${1:-}" ]; then
  root="$(guard_root "$1")" || exit 2
  hits="$(list_repo_files "$root" | files_matching -i -E -e "$PATTERN")"; scan_exit=$?
  if [ "$scan_exit" -ne 0 ]; then echo "FAIL check-no-attribution: the scan itself failed"; exit 2; fi
else
  cd "$(dirname "$0")/.." || exit 2
  # git runs on its own so a git failure is an error (exit 2), never "no match" (see pipefail in lib-guards.sh).
  log_text="$(git log --all --format=%B)" || { echo "FAIL check-no-attribution: git log failed"; exit 2; }
  hits="$(printf '%s\n' "$log_text" | grep -iE "$PATTERN")"; grep_exit=$?
  if [ "$grep_exit" -gt 1 ]; then echo "FAIL check-no-attribution: grep failed"; exit 2; fi
  # Tracked files. The bad fixtures are skipped by path; recorded evidence is scanned unless allowlisted
  # by exact content (scripts/evidence-allowlist.txt).
  files="$(git ls-files -z -- . ':!tests/fixtures' | drop_allowlisted "$PWD" | files_matching -i -E -e "$PATTERN")"; scan_exit=$?
  if [ "$scan_exit" -ne 0 ]; then echo "FAIL check-no-attribution: the scan itself failed"; exit 2; fi
  hits="$hits$files"
fi

if [ -n "$hits" ]; then
  echo "FAIL check-no-attribution: attribution text found in: $hits"
  exit 1
fi
echo "PASS check-no-attribution"
