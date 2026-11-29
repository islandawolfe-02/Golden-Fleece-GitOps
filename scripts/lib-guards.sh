#!/usr/bin/env bash
# Shared helper for the repo guards (step 1). Source it; do not run it.

# Lists every file under $1, skipping .git and the deliberately bad guard fixtures.
# Why skip tests/fixtures: those files are bad on purpose so the guards can be proven to fail;
# they must not make the guards fail on the real repo. Only the path under the scanned root is
# skipped, so pointing a guard AT a fixture folder still scans it.
list_repo_files() {
  find "$1" \( -path "$1/.git" -o -path "$1/tests/fixtures" \) -prune -o -type f -print
}

# Scan root: first argument, or the repo root.
guard_root() {
  if [ -n "${1:-}" ]; then echo "${1%/}"; else (cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd); fi
}
