#!/usr/bin/env bash
# Guard: no text file has CRLF line endings (files made on Windows must stay LF for the Mac).
# Usage: check-lf.sh [folder]   (default: the repo root)
set -u
source "$(dirname "$0")/lib-guards.sh"
root="$(guard_root "${1:-}")"

# -I skips binary files; the carriage return is passed as a real character.
hits="$(list_repo_files "$root" | xargs -r grep -IlF "$(printf '\r')" 2>/dev/null)"
if [ -n "$hits" ]; then
  echo "FAIL check-lf: CRLF found in: $hits"
  exit 1
fi
echo "PASS check-lf"
