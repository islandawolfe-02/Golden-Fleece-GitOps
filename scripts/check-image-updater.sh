#!/usr/bin/env bash
# Readiness gate (step 20b): base/image-updater must hold the Image Updater controller. Today it holds only the
# promotion ConfigMap, so its Argo Application would look Healthy with nothing installed. This gate FAILS (NOT READY)
# until a controller Deployment is written there, or the kustomization lists the upstream manifests as a remote
# base pinned to a full 40-character commit (never a tag, branch or TBD).
# Usage: check-image-updater.sh [repo-root]   Exit 0 ready, 1 NOT READY, 2 no such folder.
set -u
root="${1:-$(dirname "$0")/..}"
dir="$root/base/image-updater"
[ -d "$dir" ] || { echo "FAIL: no folder $dir"; exit 2; }
# A Deployment document of its own...
if grep -rqE '^kind:[[:space:]]*Deployment[[:space:]]*$' "$dir" --include='*.yaml'; then
  echo "PASS check-image-updater (a controller Deployment is in base/image-updater)"; exit 0
fi
# ...or a remote base pinned by commit (the Deployment then comes from upstream).
if grep -qE '^[[:space:]]*-[[:space:]]+[^#[:space:]]+\?ref=[0-9a-f]{40}[[:space:]]*$' "$dir/kustomization.yaml" 2>/dev/null; then
  echo "PASS check-image-updater (a remote base is pinned to a commit)"; exit 0
fi
echo "NOT READY check-image-updater: base/image-updater has no controller Deployment and no remote base pinned to a commit"
exit 1
