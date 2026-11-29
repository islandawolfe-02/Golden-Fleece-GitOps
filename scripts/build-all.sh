#!/usr/bin/env bash
# Renders every overlay with kustomize, checks it with kubeconform and compares it with its golden file.
# Exit 0 all good, 1 a failure (including no overlay at all), 3 pending (the tools are not installed yet).
# OVERLAYS_DIR is a test seam.
set -u
cd "$(dirname "$0")/.."
OVERLAYS="${OVERLAYS_DIR:-overlays}"
GOLDEN=tests/golden
TOOLS=.tools
EXIT_PENDING=3

shopt -s nullglob
overlay_files=("$OVERLAYS"/*/kustomization.yaml)
# An empty list must fail: a loop over nothing would print PASS and prove nothing.
[ "${#overlay_files[@]}" -gt 0 ] || { echo "FAIL: no overlay found in $OVERLAYS/"; exit 1; }
[ -x "$TOOLS/kustomize" ] && [ -x "$TOOLS/kubeconform" ] || { echo "pending (CI or Mac): run scripts/install-tools.sh first"; exit $EXIT_PENDING; }

failed=0
for file in "${overlay_files[@]}"; do
  dir=$(dirname "$file"); name=$(basename "$dir"); out=$(mktemp)
  if "$TOOLS/kustomize" build "$dir" > "$out" && "$TOOLS/kubeconform" -strict -ignore-missing-schemas -summary < "$out"; then
    if [ -f "$GOLDEN/$name.yaml" ]; then bash scripts/golden-diff.sh "$GOLDEN/$name.yaml" "$out" || failed=1; fi
  else
    echo "FAIL: overlay $name did not render or validate"; failed=1
  fi
  rm -f "$out"
done
[ "$failed" -eq 0 ] && echo "PASS build-all" || { echo "FAIL build-all"; exit 1; }
