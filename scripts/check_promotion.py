#!/usr/bin/env python3
"""Promotion rules (plan 3.2, step 17).

Usage: check_promotion.py [repo-root]      (default: the repo this script is in)
Rules: overlay-image-not-allowed, updater-image-not-allowed, updater-tag, updater-strategy, updater-branch,
updater-write-back, updater-review, updater-image-discovery, updater-application and updater-controller-config. The real ImageUpdater
resource must watch exactly the six release images, write only a proposal branch, and use the owner's identity.
Exit 0 = clean, 1 = a rule failed (printed as FAIL rule=... ), 2 = a required file is missing.
"""
import sys
from pathlib import Path

import yaml

ALLOWED_LIST = "promotion/allowed-images.txt"
THIRD_PARTY_LIST = "promotion/third-party-images.txt"
CONFIG_FILE = "base/image-updater/promotion-config.yaml"
CONTROLLER_CONFIG_FILE = "base/image-updater/controller-config.yaml"
WANTED_TAG = "regexp:^release$"
WANTED_STRATEGY = "digest"
WANTED_BRANCH = "main:image-updates"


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
    document = yaml.safe_load((root / CONFIG_FILE).read_text(encoding="utf-8")) or {}
    if not isinstance(document, dict) or document.get("kind") != "ImageUpdater" or document.get("apiVersion") != "argocd-image-updater.argoproj.io/v1alpha1":
        return ["FAIL rule=updater-config expected an ImageUpdater v1alpha1 resource"]
    spec = document.get("spec") or {}
    if not isinstance(spec, dict):
        return ["FAIL rule=updater-config spec must be a mapping"]
    settings, write_back = spec.get("commonUpdateSettings") or {}, spec.get("writeBackConfig") or {}
    if not isinstance(settings, dict) or not isinstance(write_back, dict):
        return ["FAIL rule=updater-config update and write-back settings must be mappings"]
    git = write_back.get("gitConfig") or {}
    if not isinstance(git, dict):
        return ["FAIL rule=updater-config gitConfig must be a mapping"]
    problems = []
    if settings.get("forceUpdate") is not True:
        problems.append("FAIL rule=updater-image-discovery configured images must be considered without an Argo image summary")
    wanted_git = {"repository": "git@github.com:islandawolfe-02/Golden-Fleece-GitOps.git",
                  "branch": WANTED_BRANCH, "writeBackTarget": "kustomization"}
    for rule, actual, wanted in (
            ("updater-tag", settings.get("allowTags"), WANTED_TAG),
            ("updater-strategy", settings.get("updateStrategy"), WANTED_STRATEGY),
            ("updater-platforms", settings.get("platforms"), ["linux/amd64", "linux/arm64"]),
            ("updater-branch", git.get("branch"), WANTED_BRANCH),
            ("updater-write-back", write_back.get("method"), "git:secret:argocd/image-updater-deploy-key")):
        if actual != wanted:
            problems.append("FAIL rule=%s found %r, must be %r" % (rule, actual, wanted))
    if git != wanted_git:
        problems.append("FAIL rule=updater-review Git must write only the reviewed kustomization proposal; no automatic PR")
    for value, wanted_keys in (
            (spec, {"commonUpdateSettings", "writeBackConfig", "applicationRefs"}),
            (settings, {"updateStrategy", "forceUpdate", "allowTags", "platforms"}),
            (write_back, {"method", "gitConfig"})):
        if set(value) != wanted_keys:
            problems.append("FAIL rule=updater-config unexpected or missing configuration fields")
    expected_refs = {}
    for image in allowed:
        component = image.rsplit("/", 1)[-1]
        expected_refs["p5-" + component] = {
            "namePattern": "p5-" + component,
            "images": [{"alias": component, "imageName": image + ":release",
                        "manifestTargets": {"kustomize": {"name": image}}}],
        }
    refs = spec.get("applicationRefs") or []
    if not isinstance(refs, list):
        return problems + ["FAIL rule=updater-application applicationRefs must be a list"]
    names = []
    for ref in refs:
        if not isinstance(ref, dict) or not isinstance(ref.get("namePattern"), str):
            problems.append("FAIL rule=updater-application each reference needs an exact Application name")
            continue
        name = ref["namePattern"]
        names.append(name)
        if ref != expected_refs.get(name):
            problems.append("FAIL rule=updater-application %s must have its single allowed release image and no overrides" % name)
        images = ref.get("images") or []
        if not isinstance(images, list):
            problems.append("FAIL rule=updater-application images must be a list")
            continue
        for image in images:
            image_name = image.get("imageName", "") if isinstance(image, dict) else ""
            if not isinstance(image_name, str) or image_name.rsplit(":", 1)[0] not in allowed:
                problems.append("FAIL rule=updater-image-not-allowed config names %s" % image_name)
    if len(names) != len(expected_refs) or set(names) != set(expected_refs):
        problems.append("FAIL rule=updater-application exactly one reference is required for each of the six Applications")
    controller = yaml.safe_load((root / CONTROLLER_CONFIG_FILE).read_text(encoding="utf-8")) or {}
    wanted_controller = {
        "argocd.namespace": "argocd", "watch.namespaces": "argocd", "max_concurrent_apps": "1",
        "git.user": "islandawolfe-02",
        "git.email": "353726955+islandawolfe-02@users.noreply.github.com",
        "git.commit-message-template": "build: update release image digests",
    }
    if not isinstance(controller, dict) or controller.get("kind") != "ConfigMap" or (controller.get("metadata") or {}).get("name") != "argocd-image-updater-config" or controller.get("data") != wanted_controller:
        problems.append("FAIL rule=updater-controller-config controller must use the owner's identity and the argocd namespace")
    return problems


def main():
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
    needed = [root / ALLOWED_LIST, root / THIRD_PARTY_LIST, root / CONFIG_FILE, root / CONTROLLER_CONFIG_FILE]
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
