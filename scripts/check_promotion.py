#!/usr/bin/env python3
"""Promotion rules (plan 3.2, step 17).

Usage: check_promotion.py [repo-root]      (default: the repo this script is in)
Rules: overlay-image-not-allowed (an overlays/**/kustomization.yaml image name is in neither promotion list),
updater-image-not-allowed (the updater config names an image outside allowed-images.txt), updater-tag (allow-tags
is not exactly release), updater-strategy (not digest), updater-branch (not image-updates), updater-auto-merge
(not the string false).
Exit 0 = clean, 1 = a rule failed (printed as FAIL rule=... ), 2 = a required file is missing.
"""
import sys
from pathlib import Path

import yaml

ALLOWED_LIST = "promotion/allowed-images.txt"
THIRD_PARTY_LIST = "promotion/third-party-images.txt"
CONFIG_FILE = "base/image-updater/promotion-config.yaml"
WANTED_TAG = "release"
WANTED_STRATEGY = "digest"
WANTED_BRANCH = "image-updates"


def read_names(path):
    """One image name per line; blank lines and # comments are skipped."""
    lines = [l.strip() for l in path.read_text(encoding="utf-8").splitlines()]
    return {l for l in lines if l and not l.startswith("#")}


def overlay_image_names(root):
    """(file, image name) for every images: entry in every overlay kustomization.yaml."""
    found = []
    for path in sorted((root / "overlays").rglob("kustomization.yaml")):
        document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        found += [(path, entry.get("name")) for entry in document.get("images") or []]
    return found


def check_overlays(root, allowed, third_party):
    return ["FAIL rule=overlay-image-not-allowed %s names %s" % (path.relative_to(root), name)
            for path, name in overlay_image_names(root) if name not in allowed | third_party]


def check_updater_config(root, allowed):
    data = (yaml.safe_load((root / CONFIG_FILE).read_text(encoding="utf-8")) or {}).get("data") or {}
    problems = ["FAIL rule=updater-image-not-allowed config names %s" % name
                for name in data.get("images", "").split() if name not in allowed]
    for rule, key, wanted in (("updater-tag", "allow-tags", WANTED_TAG), ("updater-strategy", "update-strategy", WANTED_STRATEGY),
                              ("updater-branch", "git-branch", WANTED_BRANCH), ("updater-auto-merge", "auto-merge", "false")):
        if data.get(key) != wanted:
            problems.append("FAIL rule=%s %s is %r, must be %r" % (rule, key, data.get(key), wanted))
    return problems


def main():
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
    needed = [root / ALLOWED_LIST, root / THIRD_PARTY_LIST, root / CONFIG_FILE]
    missing = [str(p) for p in needed if not p.is_file()]
    if missing or not (root / "overlays").is_dir():
        print("missing: %s" % (missing or ["overlays/"]))
        return 2
    allowed = read_names(root / ALLOWED_LIST)
    problems = check_overlays(root, allowed, read_names(root / THIRD_PARTY_LIST)) + check_updater_config(root, allowed)
    for line in problems:
        print(line)
    print("FAIL check_promotion: %d problem(s)" % len(problems) if problems else "PASS check_promotion")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
