#!/usr/bin/env bash
# CI digest check (plan 3.4): every real digest in the overlays exists for linux/amd64 AND linux/arm64. Placeholder
# digests are skipped here (plan 3.5; scripts/check-no-placeholders.sh is their gate). With EQUALS_RELEASE=1 (only for
# PRs from the image-updates branch) each of the six release images must also equal what `release` points to now.
# Usage: check-digests.sh [repo-root]    IMAGETOOLS defaults to "docker buildx imagetools" (a test seam).
# Exit 0 all good, 1 a problem, 3 pending (the tool is not available: needs network, CI or the Mac).
# TBD (verify on the Mac, V8): the --raw and --format output of imagetools inspect, from memory of the docs.
set -u
root="${1:-$(dirname "$0")/..}"
tools="${IMAGETOOLS:-docker buildx imagetools}"
command -v "${tools%% *}" >/dev/null 2>&1 || { echo "pending (CI or Mac): ${tools%% *} is not available"; exit 3; }
PLACEHOLDER="sha256:$(printf '0%.0s' $(seq 64))"
failed=0
verified=0
allowed="$(grep -vE '^(#|$)' "$root/promotion/allowed-images.txt")"

# Each overlay entry is "- name: X" followed by "digest: sha256:..."; print "X digest" pairs.
pairs="$(grep -rhE -A1 '^[[:space:]]*- name: ' "$root/overlays" --include=kustomization.yaml | awk '/- name: /{n=$3} /digest: /{print n, $2}')"
[ -n "$pairs" ] || { echo "FAIL: no image entries found under overlays/"; exit 1; }
while read -r name digest; do
  if [ "$digest" = "$PLACEHOLDER" ]; then echo "skipped placeholder: $name"; continue; fi
  verified=$((verified + 1))
  manifest="$($tools inspect --raw "$name@$digest")" || { echo "FAIL: $name@$digest cannot be read"; failed=1; continue; }
  for arch in amd64 arm64; do
    printf '%s' "$manifest" | grep -qE "\"architecture\"[[:space:]]*:[[:space:]]*\"$arch\"" \
      || { echo "FAIL: $name@$digest has no linux/$arch"; failed=1; }
  done
  if [ "${EQUALS_RELEASE:-0}" = "1" ] && printf '%s\n' "$allowed" | grep -qxF "$name"; then
    now="$($tools inspect "$name:release" --format '{{.Manifest.Digest}}')" || { echo "FAIL: cannot read $name:release"; failed=1; continue; }
    [ "$now" = "$digest" ] || { echo "FAIL: $name is $digest but release now points to $now (stale proposal)"; failed=1; }
  fi
done <<< "$pairs"
[ "$failed" -eq 0 ] || { echo "FAIL check-digests"; exit 1; }
# A check that skipped everything proved nothing: pending, not pass.
[ "$verified" -gt 0 ] || { echo "PENDING check-digests: every digest is a placeholder, nothing was verified"; exit 3; }
echo "PASS check-digests"
