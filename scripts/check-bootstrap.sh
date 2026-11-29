#!/usr/bin/env bash
# Structure check for the bootstrap folder (plan section 11 step 5): raw YAML only, no render, no network.
# Usage: check-bootstrap.sh [bootstrap-folder]   (default: bootstrap)
# Exit 0 = every check passed, 1 = a check failed, 2 = the folder is missing.
set -u
cd "$(dirname "$0")/.."
dir="${1:-bootstrap}"
[ -d "$dir" ] || { echo "check-bootstrap: no such folder: $dir"; exit 2; }

failures=0
fail() { echo "FAIL: $1"; failures=$((failures + 1)); }

# The policy checker must accept every manifest in the folder (it exits 2 when there are none).
python3 scripts/policy_check.py "$dir" >/dev/null 2>&1 && echo "PASS: policy_check accepts $dir" || fail "policy_check does not accept $dir"

python3 - "$dir" <<'PY' || failures=$((failures + 1))
import sys
from pathlib import Path
import yaml

folder = Path(sys.argv[1])
NAMESPACES = {"gf-frontend", "gf-backend", "gf-egress", "gf-external", "gf-observability"}  # GQ1
PSA = "pod-security.kubernetes.io/"
problems = []


def load(name):
    path = folder / name
    if not path.is_file():
        problems.append("missing file " + str(path))
        return []
    return [d for d in yaml.safe_load_all(path.read_text(encoding="utf-8")) if d]


# namespaces.yaml: exactly the five names; GQ4 option A = enforce baseline, warn restricted.
found = {d["metadata"]["name"]: d for d in load("namespaces.yaml") if d.get("kind") == "Namespace"}
if set(found) != NAMESPACES:
    problems.append("namespaces.yaml must hold exactly %s, found %s" % (sorted(NAMESPACES), sorted(found)))
for name, doc in found.items():
    labels = doc["metadata"].get("labels") or {}
    if labels.get(PSA + "enforce") != "baseline" or labels.get(PSA + "warn") != "restricted":
        problems.append("namespace %s needs Pod Security enforce=baseline and warn=restricted" % name)

# projects.yaml: the two AppProjects.
project_docs = {d["metadata"]["name"]: d for d in load("projects.yaml") if d.get("kind") == "AppProject"}
if sorted(project_docs) != ["p5", "p5-platform"]:
    problems.append("projects.yaml must hold AppProjects p5 and p5-platform, found %s" % sorted(project_docs))
else:
    # Step 5b (owner, security): p5 deploys into the five namespaces only; argocd belongs to p5-platform alone.
    def destination_names(name):
        return sorted(d.get("namespace") for d in project_docs[name]["spec"].get("destinations") or [])
    if destination_names("p5") != sorted(NAMESPACES):
        problems.append("project p5 destinations must be exactly the five gf-* namespaces, found %s" % destination_names("p5"))
    if destination_names("p5-platform") != ["argocd"]:
        problems.append("project p5-platform destinations must be exactly argocd, found %s" % destination_names("p5-platform"))

# root-app.yaml: one Application, p5-root, in project p5-platform (step 5b), reading apps/ on main.
roots = [d for d in load("root-app.yaml") if d.get("kind") == "Application"]
if len(roots) != 1 or roots[0]["metadata"]["name"] != "p5-root":
    problems.append("root-app.yaml must hold one Application named p5-root")
else:
    spec = roots[0]["spec"]
    if spec.get("project") != "p5-platform" or spec["source"].get("path") != "apps" or spec["source"].get("targetRevision") != "main":
        problems.append("p5-root must use project p5-platform, path apps, targetRevision main")

# argocd/kustomization.yaml: a remote base pinned by ?ref=, and the three GQ2 deletions.
kfile = folder / "argocd" / "kustomization.yaml"
if not kfile.is_file():
    problems.append("missing file " + str(kfile))
else:
    text = kfile.read_text(encoding="utf-8")
    kust = yaml.safe_load(text) or {}
    remotes = [r for r in kust.get("resources") or [] if "argoproj/argo-cd" in str(r)]
    if len(remotes) != 1 or "?ref=" not in remotes[0]:
        problems.append("argocd/kustomization.yaml needs one argo-cd remote base with ?ref=")
    else:
        ref = remotes[0].split("?ref=")[1]
        is_commit = len(ref) == 40 and all(c in "0123456789abcdef" for c in ref)
        # Honest pin: a real 40-character commit, or the TBD marker (a pin is never invented).
        if not is_commit and not (ref == "TBD" and "TBD (blocked: network)" in text):
            problems.append("the ?ref= must be a 40-character commit, or TBD with the text 'TBD (blocked: network)'")
    # Parse every patch: a victim counts only if SOME patch is a document with $patch: delete, kind Deployment
    # and exactly that metadata.name (a name that only appears in another patch must not count).
    deleted = set()
    for entry in kust.get("patches") or []:
        body = entry.get("patch") if isinstance(entry, dict) else entry
        try:
            documents = list(yaml.safe_load_all(str(body)))
        except yaml.YAMLError:
            documents = []
        for patch_doc in documents:
            if isinstance(patch_doc, dict) and patch_doc.get("$patch") == "delete" and patch_doc.get("kind") == "Deployment":
                deleted.add((patch_doc.get("metadata") or {}).get("name"))
    for victim in ("argocd-dex-server", "argocd-notifications-controller", "argocd-applicationset-controller"):
        if victim not in deleted:
            problems.append("argocd/kustomization.yaml does not delete Deployment " + victim)

for message in problems:
    print("FAIL: " + message)
print("PASS: bootstrap structure" if not problems else "FAIL: %d structure problem(s)" % len(problems))
sys.exit(1 if problems else 0)
PY

if [ "$failures" -eq 0 ]; then echo "PASS check-bootstrap"; else echo "FAIL check-bootstrap"; exit 1; fi
