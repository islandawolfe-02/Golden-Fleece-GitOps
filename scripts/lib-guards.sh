#!/usr/bin/env bash
# Shared helper for the repo guards (step 1). Source it; do not run it.

# Lists every file under $1, NUL-separated (paths may contain spaces), skipping .git and the
# deliberately bad guard fixtures.
# Why skip tests/fixtures: those files are bad on purpose so the guards can be proven to fail;
# they must not make the guards fail on the real repo. Only the path under the scanned root is
# skipped, so pointing a guard AT a fixture folder still scans it.
# Why skip evidence/: it holds recorded test output that names the patterns (for example the label of the
# Secret-manifest test), and recorded evidence is never edited. Real secrets are blocked by .gitignore and the Mac rules.
list_repo_files() {
  find "$1" \( -path "$1/.git" -o -path "$1/tests/fixtures" -o -path "$1/evidence" \) -prune -o -type f -print0
}

# Reads a NUL-separated file list on stdin and prints (one per line) each file where grep finds a match.
# Usage: list_repo_files "$root" | files_matching -E -e 'pattern'
# Why a loop and not xargs: one grep per file, so a real grep failure (exit 2) is reported and
# stops the guard with exit 2 instead of silently counting as "no match".
files_matching() {
  local file code
  while IFS= read -r -d '' file; do
    grep -Iq "$@" -- "$file"; code=$?
    if [ "$code" -eq 0 ]; then
      printf '%s\n' "$file"
    elif [ "$code" -ne 1 ]; then
      echo "guard error: grep exited $code on: $file" >&2
      return 2
    fi
  done
}

# Scan root: first argument, or the repo root. A folder that does not exist is a guard error (exit 2),
# never a pass: scanning nothing proves nothing.
guard_root() {
  local root
  if [ -n "${1:-}" ]; then root="${1%/}"; else root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; fi
  if [ ! -d "$root" ]; then echo "guard error: not a folder: $root" >&2; return 2; fi
  echo "$root"
}
