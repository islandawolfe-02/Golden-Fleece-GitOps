#!/usr/bin/env python3
"""Lists distinct overlay pins and the optional promotion/probe-image.txt pin, as lines or JSON with --json.
Placeholder digests are skipped (nothing real to scan yet). An images entry with no digest is an error, and so is
a repo where no images entry is found at all: a quiet empty list would make the scan job look green.
Usage: list_images.py [--json] <repo-root>   Exit 0 listed (possibly none real), 1 bad entry or none found, 2 no overlays.
"""
import json
import re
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
    # The throwaway probe is not an Application, but it still needs the same image scan as deployed workloads.
    probe_file = Path(args[0]) / "promotion/probe-image.txt"
    if probe_file.is_file():
        pins = [line.strip() for line in probe_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        allowed_file = probe_file.with_name("third-party-images.txt")
        allowed = set(allowed_file.read_text(encoding="utf-8").splitlines()) if allowed_file.is_file() else set()
        name, _, digest = pins[0].rpartition("@") if len(pins) == 1 else ("", "", "")
        if name not in allowed or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest) or digest == PLACEHOLDER:
            bad.append("list-images: probe-image.txt must contain one allowed image pinned to a real SHA-256")
        else:
            found.add(pins[0])
    if bad or entries == 0:
        print("\n".join(bad) or "list-images: no images entry found under %s" % overlays, file=sys.stderr)
        return 1
    images = sorted(found)
    print(json.dumps(images, separators=(",", ":")) if as_json else "\n".join(images))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
