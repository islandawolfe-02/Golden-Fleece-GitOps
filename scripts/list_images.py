#!/usr/bin/env python3
"""Lists every distinct pinned image (name@sha256:...) in the overlays, one per line, or a JSON array with --json.
Placeholder digests are skipped (nothing real to scan yet). An images entry with no digest is an error, and so is
a repo where no images entry is found at all: a quiet empty list would make the scan job look green.
Usage: list_images.py [--json] <repo-root>   Exit 0 listed (possibly none real), 1 bad entry or none found, 2 no overlays.
"""
import json
import sys
from pathlib import Path

import yaml

PLACEHOLDER = "sha256:" + "0" * 64


def main(argv):
    as_json = "--json" in argv
    args = [a for a in argv if a != "--json"]
    overlays = Path(args[0]) / "overlays"
    if not overlays.is_dir():
        print("list-images: no overlays folder under %s" % args[0], file=sys.stderr)
        return 2
    found, entries, bad = set(), 0, []
    for path in sorted(overlays.rglob("kustomization.yaml")):
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for entry in doc.get("images") or []:
            entries += 1
            digest = entry.get("digest")
            if not digest:
                bad.append("%s: images entry %s has no digest" % (path, entry.get("name")))
            elif digest != PLACEHOLDER:
                found.add("%s@%s" % (entry["name"], digest))
    if bad or entries == 0:
        print("\n".join(bad) or "list-images: no images entry found under %s" % overlays, file=sys.stderr)
        return 1
    images = sorted(found)
    print(json.dumps(images, separators=(",", ":")) if as_json else "\n".join(images))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
