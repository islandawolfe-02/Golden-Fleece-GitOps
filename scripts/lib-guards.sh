#!/usr/bin/env bash
# Shared helper for the repo guards (step 1). Source it; do not run it.

# A pipeline's exit code is the last stage's by default, so a failing producer (git, find) would hide
# behind a succeeding grep stage and the guard would print PASS. With pipefail the failure shows.
set -o pipefail

# Evidence allowlist: recorded test output legitimately names the patterns the guards look for (for example the
# label of the Secret-manifest test). Such a file is skipped ONLY if it is listed here by exact content:
# one line per file, "<sha256>  <path relative to the scan root>", only under evidence/. A listed file whose
# content changed is scanned like any other file, and so is every unlisted evidence file.
ALLOWLIST_FILE="${EVIDENCE_ALLOWLIST:-$(dirname "${BASH_SOURCE[0]}")/evidence-allowlist.txt}"

# Reads NUL-separated paths on stdin and passes on every path that is not an unchanged allowlisted evidence file.
# $1 = the scan root, stripped from a path to get the name used in the allowlist.
drop_allowlisted() {
  local root="$1" file rel listed_hash
  while IFS= read -r -d '' file; do
    rel="${file#"$root"/}"
    listed_hash=""
    case "$rel" in
      evidence/*) [ -f "$ALLOWLIST_FILE" ] && listed_hash="$(REL="$rel" awk 'substr($0, 67) == ENVIRON["REL"] { print substr($0, 1, 64) }' "$ALLOWLIST_FILE")" ;;
    esac
    if [ -n "$listed_hash" ] && [ "$listed_hash" = "$(sha256sum -- "$file" | cut -d' ' -f1)" ]; then continue; fi
    printf '%s\0' "$file"
  done
}

# Escapes the glob characters of a path so find -path treats it literally (a root such as "x [ab]" would
# otherwise match nothing and the prune below would silently stop working).
escape_glob() { printf '%s' "$1" | sed 's/[][*?\\]/\\&/g'; }

# Lists every file under $1, NUL-separated (paths may contain spaces), skipping .git and the
# deliberately bad guard fixtures, and any unchanged allowlisted evidence file.
# Why skip tests/fixtures: those files are bad on purpose so the guards can be proven to fail;
# they must not make the guards fail on the real repo. Only the path under the scanned root is
# skipped, so pointing a guard AT a fixture folder still scans it.
list_repo_files() {
  local glob_root; glob_root="$(escape_glob "$1")"
  find "$1" \( -path "$glob_root/.git" -o -path "$glob_root/tests/fixtures" \) -prune -o -type f -print0 | drop_allowlisted "$1"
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
