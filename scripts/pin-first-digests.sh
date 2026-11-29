#!/usr/bin/env bash
# First pin (plan 3.5), run by the owner on the Mac: reads the digest of the `release` tag of each of the six allowed
# images and writes it over the placeholder in the overlays. Nothing is written unless EVERY digest was read and is valid.
# Usage: pin-first-digests.sh [repo-root]     IMAGETOOLS defaults to "docker buildx imagetools" (a test seam).
# Exit 0 done, 1 a digest could not be read or is malformed (nothing changed), 2 usage.
# TBD (verify on the Mac, V8): the --format template of imagetools inspect, from memory of the docs.
set -u
root="${1:-$(dirname "$0")/..}"
tools="${IMAGETOOLS:-docker buildx imagetools}"
list="$root/promotion/allowed-images.txt"
[ -f "$list" ] && [ -d "$root/overlays" ] || { echo "usage: pin-first-digests.sh [repo-root]"; exit 2; }
PLACEHOLDER="sha256:$(printf '0%.0s' $(seq 64))"

names=(); digests=()
while IFS= read -r name; do
  case "$name" in ''|'#'*) continue ;; esac
  digest="$($tools inspect "$name:release" --format '{{.Manifest.Digest}}')" || { echo "FAIL: cannot read $name:release"; exit 1; }
  printf '%s' "$digest" | grep -qE '^sha256:[0-9a-f]{64}$' || { echo "FAIL: $name gave a malformed digest '$digest'"; exit 1; }
  names+=("$name"); digests+=("$digest")
done < "$list"

for i in "${!names[@]}"; do
  for file in $(grep -rlF -e "name: ${names[$i]}" "$root/overlays" --include=kustomization.yaml); do
    # the entry is "- name: X" then "digest: <placeholder>": replace the digest on the line right after the name
    awk -v name="${names[$i]}" -v old="$PLACEHOLDER" -v new="${digests[$i]}" '
      $0 ~ "name: " name "$" { armed = 1; print; next }
      armed && $0 ~ "digest: " old { sub(old, new); armed = 0 }
      { print }' "$file" > "$file.tmp" && mv "$file.tmp" "$file"
    echo "pinned ${names[$i]} -> ${digests[$i]} in ${file#"$root"/}"
  done
done
echo "Review the change (git diff overlays/) and open ONE pull request. Third-party digests are pinned by hand."
