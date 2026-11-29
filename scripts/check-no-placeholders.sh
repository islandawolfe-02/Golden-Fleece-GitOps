#!/usr/bin/env bash
# The runbook gate (plan 3.5): the root Application must not be applied while any overlay still holds the bootstrap
# placeholder digest (sha256: followed by 64 zeros). Failing is this script's job until the first digests are pinned.
# Usage: check-no-placeholders.sh [repo-root]   Exit 0 none left, 1 placeholders present, 2 no overlays to check.
set -u
root="${1:-$(dirname "$0")/..}"
[ -d "$root/overlays" ] && [ -n "$(find "$root/overlays" -name kustomization.yaml)" ] || { echo "FAIL: no overlays under $root"; exit 2; }
# Only overlays are checked: base keeps a placeholder as an unused default, and the overlay digest is what renders.
hits="$(grep -rnE 'sha256:0{64}' "$root/overlays" --include=kustomization.yaml)"; found=$?
[ "$found" -le 1 ] || { echo "FAIL: the scan itself failed"; exit 2; }
if [ -n "$hits" ]; then
  printf '%s\n' "$hits"
  echo "FAIL: placeholder digest(s) present: $(printf '%s\n' "$hits" | wc -l) line(s)"
  exit 1
fi
echo "PASS check-no-placeholders"
