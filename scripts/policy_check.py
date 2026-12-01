#!/usr/bin/env python3
"""Workload and Argo policy checker (plan section 11 steps 2 and 3, ADR 0017).

Usage: policy_check.py <file-or-folder> [...]
Reads raw Kubernetes YAML (PyYAML only) and prints one line per broken rule:
    <file>: <Kind>/<name>: rule=<id>: <what is wrong>
Exit 0 = clean, 1 = at least one violation, 2 = bad usage.
Each rule is one short function that takes the workload and returns a list of messages.
"""
import sys
from pathlib import Path

import yaml

WORKLOAD_KINDS = ("Deployment", "StatefulSet", "DaemonSet", "Job", "ReplicaSet", "CronJob", "Pod")
# Pod-bearing kinds this checker cannot read: rejected, because skipping them would pass them silently.
# ApplicationSet is here because none is planned (ADR 0011) and none of the Argo rules would check what it generates.
UNSUPPORTED_KINDS = ("ReplicationController", "PodTemplate", "ApplicationSet")
# Kinds this repo uses that have no rule of their own. Any kind not on one of the three lists is rejected
# (rule=unknown-kind): a typo such as "Deployement" would otherwise skip every rule and pass.
# Add a kind here on purpose when a step really needs it (Secret is deliberately absent: made by hand, never in Git).
PASSIVE_KINDS = ("ConfigMap", "Namespace", "PersistentVolumeClaim", "NetworkPolicy", "ServiceAccount",
                 "Role", "RoleBinding", "ClusterRole", "ClusterRoleBinding", "CustomResourceDefinition", "Kustomization",
                 "ImageUpdater")  # promotion settings are checked by check_promotion.py
CHECKED_NON_WORKLOAD_KINDS = ("Service", "Application", "AppProject")
# Where the pod spec lives. Most kinds nest it under spec.template.spec.
POD_SPEC_PATHS = {
    "Pod": ("spec",),
    "CronJob": ("spec", "jobTemplate", "spec", "template", "spec"),
}
DEFAULT_POD_SPEC_PATH = ("spec", "template", "spec")
NAME_LABEL = "app.kubernetes.io/name"
LOG_VOLUME = "logs"  # the shared log folder (plan 6): read-write for the app, read-only for the shipper
LOG_SHIPPER = "log-shipper"
BAD_SERVICE_TYPES = ("NodePort", "LoadBalancer")
# Argo CD rules (plan 1.2, GQ1). Namespaces are made by hand on the Mac, so Argo may name only these.
P5_NAMESPACES = ("gf-frontend", "gf-backend", "gf-egress", "gf-external", "gf-observability")
ARGO_NAMESPACE = "argocd"
IMAGE_UPDATER_CONTROLLER = "argocd-image-updater-controller"
PLATFORM_PROJECT = "p5-platform"
ALLOWED_PROJECTS = ("p5", PLATFORM_PROJECT)
ROOT_APP_NAME = "p5-root"
IN_CLUSTER_SERVER = "https://kubernetes.default.svc"  # the only cluster Argo may deploy to
IN_CLUSTER_NAME = "in-cluster"
SYNC_WAVE_KEY = "argocd.argoproj.io/sync-wave"
# The one repo Argo may read (owner's noreply account; a ".git" suffix is ignored when comparing).
THIS_REPO_URL = "https://github.com/islandawolfe-02/Golden-Fleece-GitOps"
PROBES = ("startupProbe", "readinessProbe", "livenessProbe")
RESOURCE_FIELDS = (("requests", "cpu"), ("requests", "memory"), ("limits", "cpu"), ("limits", "memory"))


def spec_of(doc):
    # "spec:" with no value loads as None, so every lookup goes through "or {}".
    return doc.get("spec") or {}


def metadata_of(doc):
    return doc.get("metadata") or {}


def pod_spec(doc):
    node = doc
    for key in POD_SPEC_PATHS.get(doc.get("kind"), DEFAULT_POD_SPEC_PATH):
        node = (node.get(key) if isinstance(node, dict) else None) or {}
    return node


def effective(container_context, pod_context, key):
    # Kubernetes applies the container's value when the key is present there, else the pod's.
    # A key set to null (key: with no value) counts as unset, so the pod value applies.
    value = container_context.get(key)
    return value if value is not None else pod_context.get(key)


def regular_containers(doc):
    return pod_spec(doc).get("containers") or []


def all_containers(doc):
    return (pod_spec(doc).get("initContainers") or []) + regular_containers(doc)


def volumes(doc):
    return pod_spec(doc).get("volumes") or []


def rule_image_digest(doc):
    # A tag can move; only @sha256:<digest> pins what runs.
    return ["container %s image '%s' is not pinned by @sha256 digest" % (c.get("name"), c.get("image"))
            for c in all_containers(doc) if "@sha256:" not in str(c.get("image", ""))]


def rule_resources(doc):
    messages = []
    for c in all_containers(doc):  # init containers count too
        resources = c.get("resources") or {}
        for section, key in RESOURCE_FIELDS:
            if not (resources.get(section) or {}).get(key):
                messages.append("container %s has no %s.%s" % (c.get("name"), section, key))
    return messages


def rule_security_context(doc):
    messages = []
    pod_context = pod_spec(doc).get("securityContext") or {}
    for c in all_containers(doc):
        context = c.get("securityContext") or {}
        name = c.get("name")
        if context.get("allowPrivilegeEscalation") is not False:
            messages.append("container %s needs allowPrivilegeEscalation: false" % name)
        if context.get("readOnlyRootFilesystem") is not True:
            messages.append("container %s needs readOnlyRootFilesystem: true" % name)
        if "ALL" not in ((context.get("capabilities") or {}).get("drop") or []):
            messages.append("container %s needs capabilities.drop: [ALL]" % name)
        # runAsNonRoot and seccompProfile may be set on the pod or on the container.
        if effective(context, pod_context, "runAsNonRoot") is not True:
            messages.append("container %s needs runAsNonRoot: true (pod or container)" % name)
        seccomp = effective(context, pod_context, "seccompProfile") or {}
        if seccomp.get("type") != "RuntimeDefault":
            messages.append("container %s needs seccompProfile RuntimeDefault (pod or container)" % name)
    return messages


def rule_host_path(doc):
    return ["volume %s is a hostPath" % v.get("name") for v in volumes(doc) if "hostPath" in v]


def rule_host_network(doc):
    spec = pod_spec(doc)
    return ["%s is true" % key for key in ("hostNetwork", "hostPID", "hostIPC") if spec.get(key)]


def rule_privileged(doc):
    return ["container %s is privileged" % c.get("name")
            for c in all_containers(doc) if (c.get("securityContext") or {}).get("privileged")]


def rule_service_account_token(doc):
    # The platform controller reads Applications and its deploy key through the API; game pods never do.
    if (doc.get("kind") == "Deployment" and metadata_of(doc).get("name") == IMAGE_UPDATER_CONTROLLER
            and metadata_of(doc).get("namespace") == ARGO_NAMESPACE
            and pod_spec(doc).get("serviceAccountName") == IMAGE_UPDATER_CONTROLLER):
        return []
    if pod_spec(doc).get("automountServiceAccountToken") is not False:
        return ["automountServiceAccountToken must be false outside the Image Updater controller in argocd"]
    return []


def rule_probes(doc):
    # Regular containers only: init containers run once and have no probes.
    return ["container %s has no %s" % (c.get("name"), probe)
            for c in regular_containers(doc) for probe in PROBES if probe not in c]


def rule_recreate_with_pvc(doc):
    uses_pvc = any("persistentVolumeClaim" in v for v in volumes(doc))
    strategy = (spec_of(doc).get("strategy") or {}).get("type")
    # Two pods must never write the same SQLite file, so a PVC needs stop-then-start.
    if doc["kind"] == "Deployment" and uses_pvc and strategy != "Recreate":
        return ["mounts a PVC, so strategy.type must be Recreate (it is %s)" % strategy]
    return []


def rule_emptydir_size_limit(doc):
    return ["emptyDir %s has no sizeLimit" % v.get("name")
            for v in volumes(doc) if "emptyDir" in v and not (v["emptyDir"] or {}).get("sizeLimit")]


def rule_log_shipper_readonly(doc):
    messages = []
    for c in regular_containers(doc):
        if c.get("name") != LOG_SHIPPER:
            continue
        for mount in c.get("volumeMounts") or []:
            if mount.get("name") == LOG_VOLUME and mount.get("readOnly") is not True:
                messages.append("log-shipper mounts volume %s read-write" % LOG_VOLUME)
    return messages


def rule_name_label(doc):
    if not ((doc.get("metadata") or {}).get("labels") or {}).get(NAME_LABEL):
        return ["metadata.labels has no %s" % NAME_LABEL]
    return []


def rule_service_type(doc):
    service_type = spec_of(doc).get("type", "ClusterIP")
    if service_type in BAD_SERVICE_TYPES:
        return ["Service type %s exposes the pod outside the cluster; use ClusterIP" % service_type]
    return []


def rule_app_project(doc):
    project = spec_of(doc).get("project")
    if project not in ALLOWED_PROJECTS:
        return ["project is '%s'; it must be one of %s" % (project, ", ".join(ALLOWED_PROJECTS))]
    return []


def rule_app_destination(doc):
    # Step 5b (owner, security): only an Application in p5-platform (the root app and the Image Updater) may target
    # argocd. A p5 app that could would be able to rewrite Argo CD itself, so the root app's name earns no exemption.
    allowed = list(P5_NAMESPACES)
    if spec_of(doc).get("project") == PLATFORM_PROJECT:
        allowed.append(ARGO_NAMESPACE)
    destination = spec_of(doc).get("destination") or {}
    messages = []
    if destination.get("namespace") not in allowed:
        messages.append("destination namespace '%s' is not one of %s" % (destination.get("namespace"), ", ".join(allowed)))
    # The cluster is named either by server or by name, never both; anything else is another cluster.
    server, name = destination.get("server"), destination.get("name")
    in_cluster = (server == IN_CLUSTER_SERVER and name is None) or (server is None and name == IN_CLUSTER_NAME)
    if not in_cluster:
        messages.append("destination must be server %s or name %s (server=%s, name=%s)" % (IN_CLUSTER_SERVER, IN_CLUSTER_NAME, server, name))
    return messages


def app_sources(doc):
    spec = spec_of(doc)
    return ([spec["source"]] if spec.get("source") else []) + (spec.get("sources") or [])


def rule_app_source_repo(doc):
    sources = app_sources(doc)
    if not sources:
        return ["no source: an Application must read this repo"]
    return ["source repo '%s' is not this repo" % s.get("repoURL")
            for s in sources if not same_repo(s.get("repoURL"))]


def automated_policy(doc):
    return (spec_of(doc).get("syncPolicy") or {}).get("automated") or {}


def rule_app_prune(doc):
    # Storage is never pruned by Argo; orphans are removed by hand with approval.
    if automated_policy(doc).get("prune") is True:
        return ["syncPolicy.automated.prune must not be true"]
    return []


def rule_app_self_heal(doc):
    if automated_policy(doc).get("selfHeal") is not True:
        return ["syncPolicy.automated.selfHeal must be true (Git is the only source of change)"]
    return []


def rule_app_sync_wave(doc):
    if metadata_of(doc).get("name") == ROOT_APP_NAME:  # the root sets the waves; it needs none itself
        return []
    if SYNC_WAVE_KEY not in ((metadata_of(doc).get("annotations")) or {}):
        return ["metadata.annotations has no %s" % SYNC_WAVE_KEY]
    return []


def rule_app_finalizer(doc):
    # A resources-finalizer would delete the workloads (and the PVC) when the Application is deleted.
    return ["finalizer '%s' deletes the workloads with the Application" % f
            for f in metadata_of(doc).get("finalizers") or [] if str(f).startswith("resources-finalizer")]


def rule_project_cluster_whitelist(doc):
    if metadata_of(doc).get("name") != PLATFORM_PROJECT and spec_of(doc).get("clusterResourceWhitelist"):
        return ["only %s may whitelist cluster-scoped kinds" % PLATFORM_PROJECT]
    return []


def rule_project_secret(doc):
    # "*" would allow Secrets too, so it counts.
    whitelists = (spec_of(doc).get("clusterResourceWhitelist") or []) + (spec_of(doc).get("namespaceResourceWhitelist") or [])
    return ["a whitelist allows kind %s; Secrets are made by hand, never by Argo" % w.get("kind")
            for w in whitelists if w.get("kind") in ("Secret", "*")]


def rule_project_namespace_whitelist(doc):
    # With no whitelist Argo allows every namespaced kind, Secrets included. Either list the kinds, or
    # blacklist Secret (group "") explicitly.
    spec = spec_of(doc)
    if spec.get("namespaceResourceWhitelist"):
        return []
    for entry in spec.get("namespaceResourceBlacklist") or []:
        if isinstance(entry, dict) and entry.get("kind") == "Secret" and (entry.get("group") or "") == "":
            return []
    return ["no namespaceResourceWhitelist (and no Secret blacklist): every namespaced kind, Secrets too, would be allowed"]


def rule_project_argocd_destination(doc):
    # Mirror of app-destination: the p5 project itself must not be allowed to deploy into argocd.
    if metadata_of(doc).get("name") == PLATFORM_PROJECT:
        return []
    return ["destination namespace '%s' is allowed; only %s may target it" % (ARGO_NAMESPACE, PLATFORM_PROJECT)
            for d in spec_of(doc).get("destinations") or []
            if isinstance(d, dict) and d.get("namespace") in (ARGO_NAMESPACE, "*")]


def rule_project_source_repos(doc):
    repos = spec_of(doc).get("sourceRepos") or []
    if len(repos) != 1 or not same_repo(repos[0]):
        return ["sourceRepos must list exactly this repo, not %s" % repos]
    return []


def same_repo(url):
    return str(url).removesuffix(".git") == THIS_REPO_URL.removesuffix(".git")


def rule_cluster_admin_binding(doc):
    # cluster-admin would let a pod's service account do anything; bindings to narrower roles are fine.
    role_ref = doc.get("roleRef") or {}
    if isinstance(role_ref, dict) and role_ref.get("name") == "cluster-admin":
        return ["roleRef is cluster-admin; bind a narrower role"]
    return []


WORKLOAD_RULES = {
    "image-digest": rule_image_digest,
    "resources": rule_resources,
    "security-context": rule_security_context,
    "host-path": rule_host_path,
    "host-network": rule_host_network,
    "privileged": rule_privileged,
    "service-account-token": rule_service_account_token,
    "probes": rule_probes,
    "recreate-with-pvc": rule_recreate_with_pvc,
    "emptydir-size-limit": rule_emptydir_size_limit,
    "log-shipper-readonly": rule_log_shipper_readonly,
    "name-label": rule_name_label,
}
SERVICE_RULES = {"service-type": rule_service_type, "name-label": rule_name_label}

BINDING_RULES = {"cluster-admin-binding": rule_cluster_admin_binding}

APPLICATION_RULES = {
    "app-project": rule_app_project,
    "app-destination": rule_app_destination,
    "app-source-repo": rule_app_source_repo,
    "app-prune": rule_app_prune,
    "app-self-heal": rule_app_self_heal,
    "app-sync-wave": rule_app_sync_wave,
    "app-finalizer": rule_app_finalizer,
}
APPPROJECT_RULES = {
    "project-cluster-whitelist": rule_project_cluster_whitelist,
    "project-secret": rule_project_secret,
    "project-namespace-whitelist": rule_project_namespace_whitelist,
    "project-source-repos": rule_project_source_repos,
    "project-argocd-destination": rule_project_argocd_destination,
}


def rules_for(kind):
    if kind in WORKLOAD_KINDS:
        return WORKLOAD_RULES
    if kind == "Service":
        return SERVICE_RULES
    if kind in ("RoleBinding", "ClusterRoleBinding"):
        return BINDING_RULES
    if kind == "Application":
        return APPLICATION_RULES
    if kind == "AppProject":
        return APPPROJECT_RULES
    return {}


def check_list_item(path, item):
    # An item that is not a mapping with a kind cannot be checked, and skipping it would pass it silently.
    if not isinstance(item, dict) or "kind" not in item:
        return ["%s: -/-: rule=malformed-item: a List item must be a mapping with a kind" % path]
    return check_document(path, item)


def check_top_level(path, doc):
    # Only a genuinely empty document (None: a leading "---" or a comment-only part) is skipped.
    if doc is None:
        return []
    if not isinstance(doc, dict) or "kind" not in doc:
        return ["%s: -/-: rule=malformed-item: a document must be a mapping with a kind" % path]
    return check_document(path, doc)


def check_document(path, doc):
    name = (doc.get("metadata") or {}).get("name", "?")
    if doc["kind"] == "List":  # a List is only a wrapper: check every item in it
        return [line for item in doc.get("items") or [] for line in check_list_item(path, item)]
    if doc["kind"] in UNSUPPORTED_KINDS:
        return ["%s: %s/%s: rule=unsupported-kind: %s is not supported (an ApplicationSet is not planned; a pod-bearing kind must be a Deployment, StatefulSet, DaemonSet, Job, CronJob, ReplicaSet or Pod)"
                % (path, doc["kind"], name, doc["kind"])]
    if doc["kind"] not in WORKLOAD_KINDS + CHECKED_NON_WORKLOAD_KINDS + PASSIVE_KINDS:
        return ["%s: %s/%s: rule=unknown-kind: kind '%s' is not on the list of kinds this repo uses (see PASSIVE_KINDS)"
                % (path, doc["kind"], name, doc["kind"])]
    lines = []
    for rule_id, rule in rules_for(doc["kind"]).items():
        for message in rule(doc):
            lines.append("%s: %s/%s: rule=%s: %s" % (path, doc["kind"], name, rule_id, message))
    return lines


def check_file(path):
    try:
        docs = list(yaml.safe_load_all(path.read_text(encoding="utf-8")))
    except yaml.YAMLError as error:
        return ["%s: -/-: rule=yaml-parse: %s" % (path, str(error).splitlines()[0])]
    return [line for doc in docs for line in check_top_level(path, doc)]


def yaml_files(argument):
    path = Path(argument)
    if path.is_dir():
        return sorted(list(path.rglob("*.yaml")) + list(path.rglob("*.yml")))
    return [path]


def main(arguments):
    if not arguments:
        print("usage: policy_check.py <file-or-folder> [...]")
        return 2
    missing = [a for a in arguments if not Path(a).exists()]
    if missing:
        print("policy_check: no such path: %s" % missing[0])
        return 2
    if not [path for argument in arguments for path in yaml_files(argument)]:
        print("policy_check: no manifests found")  # scanning nothing proves nothing
        return 2
    violations = [line for argument in arguments for path in yaml_files(argument) for line in check_file(path)]
    for line in violations:
        print(line)
    print("policy_check: %d violation(s)" % len(violations))
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
