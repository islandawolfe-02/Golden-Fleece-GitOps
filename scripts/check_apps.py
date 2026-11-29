#!/usr/bin/env python3
"""App-of-apps rules (plan 1.2, step 18): apps/<component>.yaml against overlays/mac/<component>.

Usage: check_apps.py [repo-root]      (default: the repo this script is in)
Rules (printed as "FAIL rule=<name> <file>: <message>"): overlay-has-no-application, application-has-no-overlay,
unknown-component, application-name, project, sync-wave, destination-namespace, source-path, sync-policy,
pvc-delete-false. Exit 0 = clean, 1 = a rule failed, 2 = a required folder is missing.
policy_check.py already covers the generic Argo rules (repo, prune, selfHeal, finalizer); this file adds the
component-by-component table of plan 1.2.
"""
import sys
from pathlib import Path

import yaml

OVERLAY_FOLDER = "overlays/mac"
APPS_FOLDER = "apps"
PLATFORM = "p5-platform"
GAME = "p5"
SYNC_WAVE_KEY = "argocd.argoproj.io/sync-wave"
SYNC_OPTIONS_KEY = "argocd.argoproj.io/sync-options"
WANTED_RETRY_LIMIT = 5
# component: (wave, destination namespace, project). Waves are plan 1.2: policies first, then Loki and friends, the
# model, the gateway, the three backend services, the player-facing edge, and the Image Updater last.
# network-policies names its own namespaces in every resource; gf-backend is only the Application's default.
PLAN = {
    "network-policies": ("-1", "gf-backend", GAME),
    "loki": ("0", "gf-observability", GAME),
    "grafana": ("0", "gf-observability", GAME),
    "collector": ("0", "gf-observability", GAME),
    "model": ("1", "gf-external", GAME),
    "egress-gateway": ("2", "gf-egress", GAME),
    "session-store": ("3", "gf-backend", GAME),
    "hint": ("3", "gf-backend", GAME),
    "game-api": ("3", "gf-backend", GAME),
    "harbour": ("4", "gf-frontend", GAME),
    "image-updater": ("5", "argocd", PLATFORM),
}


def fail(rule, where, message):
    return "FAIL rule=%s %s: %s" % (rule, where, message)


def check_application(path, component, doc):
    """All rules for one Application file, given the component its file name stands for."""
    wave, namespace, project = PLAN[component]
    spec = doc.get("spec") or {}
    metadata = doc.get("metadata") or {}
    policy = spec.get("syncPolicy") or {}
    found = []
    if metadata.get("name") != "p5-" + component:
        found.append(fail("application-name", path, "name is '%s', wanted p5-%s" % (metadata.get("name"), component)))
    if spec.get("project") != project:
        found.append(fail("project", path, "project is '%s', wanted %s" % (spec.get("project"), project)))
    actual_wave = str((metadata.get("annotations") or {}).get(SYNC_WAVE_KEY))
    if actual_wave != wave:
        found.append(fail("sync-wave", path, "wave is %s, plan 1.2 says %s" % (actual_wave, wave)))
    actual_namespace = (spec.get("destination") or {}).get("namespace")
    if actual_namespace != namespace:
        found.append(fail("destination-namespace", path, "namespace is %s, wanted %s" % (actual_namespace, namespace)))
    wanted_path = "%s/%s" % (OVERLAY_FOLDER, component)
    if (spec.get("source") or {}).get("path") != wanted_path:
        found.append(fail("source-path", path, "path is %s, wanted %s" % ((spec.get("source") or {}).get("path"), wanted_path)))
    found += check_sync_policy(path, policy)
    return found


def check_sync_policy(path, policy):
    automated = policy.get("automated") or {}
    found = []
    if automated.get("prune") is not False:
        found.append(fail("sync-policy", path, "automated.prune must be false (storage is never pruned)"))
    if automated.get("selfHeal") is not True:
        found.append(fail("sync-policy", path, "automated.selfHeal must be true"))
    if (policy.get("retry") or {}).get("limit") != WANTED_RETRY_LIMIT:
        found.append(fail("sync-policy", path, "retry.limit must be %d" % WANTED_RETRY_LIMIT))
    if "CreateNamespace=true" in (policy.get("syncOptions") or []):
        found.append(fail("sync-policy", path, "CreateNamespace is not allowed: the bootstrap creates the namespaces"))
    return found


def check_pvcs(root):
    """Every PVC in base/ must carry Prune=false and Delete=false, so Argo never removes the stored data."""
    found, claims = [], 0
    for path in sorted((root / "base").rglob("*.yaml")):
        for doc in yaml.safe_load_all(path.read_text(encoding="utf-8")):
            if not isinstance(doc, dict) or doc.get("kind") != "PersistentVolumeClaim":
                continue
            claims += 1
            options = ((doc.get("metadata") or {}).get("annotations") or {}).get(SYNC_OPTIONS_KEY, "")
            if "Prune=false" not in options or "Delete=false" not in options:
                found.append(fail("pvc-delete-false", path, "needs %s: Prune=false,Delete=false" % SYNC_OPTIONS_KEY))
    if claims == 0:  # the session-store claim must exist; a check over nothing would pass vacuously
        found.append(fail("pvc-delete-false", root / "base", "no PersistentVolumeClaim found (session-store needs one)"))
    return found


def check_repo(root):
    overlays = {p.name for p in (root / OVERLAY_FOLDER).iterdir() if (p / "kustomization.yaml").is_file()}
    apps = {p.stem: p for p in (root / APPS_FOLDER).glob("*.yaml")}
    found = []
    for component in sorted(overlays - set(apps)):
        found.append(fail("overlay-has-no-application", OVERLAY_FOLDER + "/" + component, "no apps/%s.yaml" % component))
    for component in sorted(set(apps) - overlays):
        found.append(fail("application-has-no-overlay", apps[component], "no %s/%s" % (OVERLAY_FOLDER, component)))
    for component in sorted(set(apps) | overlays):
        if component not in PLAN:
            found.append(fail("unknown-component", component, "not in the plan 1.2 table (scripts/check_apps.py PLAN)"))
    for component in sorted(set(apps) & overlays & set(PLAN)):
        found += check_application(apps[component], component, yaml.safe_load(apps[component].read_text(encoding="utf-8")) or {})
    return found + check_pvcs(root)


def main(arguments):
    root = Path(arguments[0]) if arguments else Path(__file__).resolve().parent.parent
    for needed in (root / OVERLAY_FOLDER, root / APPS_FOLDER):
        if not needed.is_dir():
            print("check_apps: missing folder %s" % needed)  # checking nothing must not pass
            return 2
    violations = check_repo(root)
    for line in violations:
        print(line)
    print("check_apps: %d violation(s)" % len(violations))
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
