#!/usr/bin/env bash
# Lists every distinct pinned image (name@sha256:...) in the overlays, one per line, or as a JSON array with --json
# (a GitHub matrix reads that). Placeholder digests are skipped: there is nothing real to scan yet.
# The overlays are parsed as YAML (scripts/list_images.py), so newName or newTag between name and digest is fine.
# Usage: list-images.sh [--json] [repo-root]   Exit 0 listed (possibly none real), 1 bad entry or none found, 2 no overlays.
set -u
here="$(dirname "$0")"
json=""
[ "${1:-}" = "--json" ] && { json="--json"; shift; }
exec python3 "$here/list_images.py" $json "${1:-$here/..}"
