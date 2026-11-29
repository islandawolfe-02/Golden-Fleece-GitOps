#!/usr/bin/env bash
# Lists every distinct pinned image (name@sha256:...) in the overlays, one per line, or as a JSON array with --json
# (a GitHub matrix reads that). Placeholder digests are skipped: there is nothing real to scan yet.
# Usage: list-images.sh [--json] [repo-root]      Exit 0 listed (possibly none), 2 no overlay folder.
set -u
json=0
[ "${1:-}" = "--json" ] && { json=1; shift; }
root="${1:-$(dirname "$0")/..}"
[ -d "$root/overlays" ] || { echo "list-images: no overlays folder under $root" >&2; exit 2; }
PLACEHOLDER="sha256:$(printf '0%.0s' $(seq 64))"

# Each overlay entry is "- name: X" followed by "digest: sha256:..." (the same shape check-digests.sh reads).
images="$(grep -rhE -A1 '^[[:space:]]*- name: ' "$root/overlays" --include=kustomization.yaml \
  | awk '/- name: /{n=$3} /digest: /{print n "@" $2}' | grep -v "@$PLACEHOLDER\$" | sort -u)"

if [ "$json" -eq 1 ]; then
  # Image names and digests hold no quote or backslash, so plain quoting is a valid JSON string.
  printf '%s\n' "$images" | awk 'NF { printf "%s\"%s\"", (n++ ? "," : ""), $0 } END { print "" }' | sed 's/^/[/; s/$/]/'
else
  [ -z "$images" ] || printf '%s\n' "$images"
fi
