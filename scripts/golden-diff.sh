#!/usr/bin/env bash
# Usage: golden-diff.sh <expected.yaml> <actual.yaml>
# Compares two rendered files after replacing every image digest with a fixed word, so a new digest alone
# (a normal release) passes and any other changed line fails. Exit 0 same, 1 different, 2 usage.
set -u
[ "$#" -eq 2 ] && [ -f "$1" ] && [ -f "$2" ] || { echo "usage: golden-diff.sh <expected.yaml> <actual.yaml>"; exit 2; }
normalise() { sed -E 's/@sha256:[0-9a-f]{64}/@sha256:DIGEST/g' "$1"; }
if diff <(normalise "$1") <(normalise "$2"); then echo "golden: same apart from digests"; else echo "golden: DIFFERENT (non-digest lines)"; exit 1; fi
