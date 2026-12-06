#!/usr/bin/env bash
# No -ignore-missing-schemas on purpose: a kind with no schema must fail, not pass unchecked
# (CRD kinds need their schema supplied with -schema-location when an overlay renders one).
# Renders every component overlay (overlays/<installation>/<component>) with kustomize, checks it with kubeconform and compares it with its golden file.
# Exit 0 all good, 1 a failure (including no overlay at all), 3 pending (the tools are not installed yet).
# --bless writes tests/golden/<name>.yaml from the render instead of comparing, only when asked; the default stays fail-closed.
# Run it on the Mac, read the diff, and commit the goldens BEFORE branch protection is on (docs/bootstrap.md).
# OVERLAYS_DIR, GOLDEN_DIR and TOOLS_DIR are test seams.
set -u
cd "$(dirname "$0")/.."
BLESS=0
case "${1:-}" in
  "") ;;
  --bless) BLESS=1 ;;
  *) echo "usage: build-all.sh [--bless]"; exit 2 ;;
esac
OVERLAYS="${OVERLAYS_DIR:-overlays}"
GOLDEN="${GOLDEN_DIR:-tests/golden}"
TOOLS="${TOOLS_DIR:-.tools}"
EXIT_PENDING=3

shopt -s nullglob
overlay_files=("$OVERLAYS"/*/*/kustomization.yaml)  # layout: overlays/<installation>/<component>
# An empty list must fail: a loop over nothing would print PASS and prove nothing.
[ "${#overlay_files[@]}" -gt 0 ] || { echo "FAIL: no overlay found in $OVERLAYS/"; exit 1; }
[ -x "$TOOLS/kustomize" ] && [ -x "$TOOLS/kubeconform" ] || { echo "pending (CI or Mac): run scripts/install-tools.sh first"; exit $EXIT_PENDING; }

failed=0
for file in "${overlay_files[@]}"; do
  dir=$(dirname "$file"); name=$(basename "$dir"); out=$(mktemp); schemas=$(mktemp -d)
  # The updater supplies its custom schema; the non-standalone fallback covers the CRD's recursive schema.
  # Schema validation alone accepts tag-only images; enforce workload policy before blessing a render.
  if "$TOOLS/kustomize" build "$dir" > "$out" &&
     python3 scripts/policy_check.py "$out" &&
     python3 scripts/crd-schemas.py "$out" "$schemas" &&
     "$TOOLS/kubeconform" -strict -summary \
       -schema-location "$schemas/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json" \
       -schema-location default \
       -schema-location 'https://raw.githubusercontent.com/yannh/kubernetes-json-schema/master/{{.NormalizedKubernetesVersion}}/{{.ResourceKind}}{{.KindSuffix}}.json' < "$out"; then
    if [ "$BLESS" -eq 1 ]; then
      mkdir -p "$GOLDEN" && cp "$out" "$GOLDEN/$name.yaml" && echo "blessed $GOLDEN/$name.yaml" || failed=1
    # A missing golden file is a failure: comparing against nothing would pass vacuously.
    elif [ -f "$GOLDEN/$name.yaml" ]; then
      bash scripts/golden-diff.sh "$GOLDEN/$name.yaml" "$out" || failed=1
    else
      echo "FAIL: overlay $name has no golden file at $GOLDEN/$name.yaml"; failed=1
    fi
  else
    echo "FAIL: overlay $name did not render or validate"; failed=1
  fi
  rm -f "$out"
  rm -rf "$schemas"
done
[ "$failed" -eq 0 ] && echo "PASS build-all" || { echo "FAIL build-all"; exit 1; }
