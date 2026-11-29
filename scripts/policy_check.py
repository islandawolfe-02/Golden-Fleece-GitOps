#!/usr/bin/env python3
"""Workload policy checker (plan section 11 step 2, ADR 0017).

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
UNSUPPORTED_KINDS = ("ReplicationController", "PodTemplate")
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
PROBES = ("startupProbe", "readinessProbe", "livenessProbe")
RESOURCE_FIELDS = (("requests", "cpu"), ("requests", "memory"), ("limits", "cpu"), ("limits", "memory"))


def spec_of(doc):
    # "spec:" with no value loads as None, so every lookup goes through "or {}".
    return doc.get("spec") or {}


def pod_spec(doc):
    node = doc
    for key in POD_SPEC_PATHS.get(doc.get("kind"), DEFAULT_POD_SPEC_PATH):
        node = (node.get(key) if isinstance(node, dict) else None) or {}
    return node


def effective(container_context, pod_context, key):
    # Kubernetes applies the container's value when the key is present there, else the pod's.
    return container_context[key] if key in container_context else pod_context.get(key)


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
    if pod_spec(doc).get("automountServiceAccountToken") is not False:
        return ["automountServiceAccountToken must be false (no P5 pod talks to the Kubernetes API)"]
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


def rules_for(kind):
    if kind in WORKLOAD_KINDS:
        return WORKLOAD_RULES
    if kind == "Service":
        return SERVICE_RULES
    return {}


def check_document(path, doc):
    if not isinstance(doc, dict) or "kind" not in doc:
        return []
    name = (doc.get("metadata") or {}).get("name", "?")
    if doc["kind"] == "List":  # a List is only a wrapper: check every item in it
        return [line for item in doc.get("items") or [] for line in check_document(path, item)]
    if doc["kind"] in UNSUPPORTED_KINDS:
        return ["%s: %s/%s: rule=unsupported-kind: this checker cannot read a %s; use a Deployment, StatefulSet, DaemonSet, Job, CronJob, ReplicaSet or Pod"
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
    return [line for doc in docs for line in check_document(path, doc)]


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
