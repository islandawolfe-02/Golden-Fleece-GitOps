#!/usr/bin/env bash
# Guard: no tool or co-author attribution in commit messages (owner rule).
# Usage: check-no-attribution.sh [message-file]   (default: every commit message in this repo)
set -u
PATTERN='co-authored-by|generated with'

if [ -n "${1:-}" ]; then
  messages="$(cat "$1")"
else
  cd "$(dirname "$0")/.."
  messages="$(git log --all --format=%B)"
fi

if printf '%s\n' "$messages" | grep -qiE "$PATTERN"; then
  echo "FAIL check-no-attribution: attribution text found in a commit message"
  exit 1
fi
echo "PASS check-no-attribution"
