#!/usr/bin/env python3
"""NetworkPolicy simulator (plan 4.4): says allow or deny for every flow in tests/flows.yaml.

Declared, not proven: this reads the manifests; only the Mac probe (V5) proves the CNI enforces them.
shortcut: handles only podSelector (matchLabels), namespaceSelector (matchLabels), TCP/UDP numeric ports.
Anything else (ipBlock, endPort, named ports, matchExpressions, SCTP, unknown keys) raises Unsupported:
the simulator fails loudly and never guesses. Upgrade: a real CNI test on the Mac.

Usage: check_netpol.py <policy-folder> <flows.yaml> [--only allow|deny]
Exit: 0 every flow as expected, 1 a flow differs, 2 usage error or unsupported field.
"""
import sys
from pathlib import Path

import yaml

NAMESPACE_NAME_LABEL = "kubernetes.io/metadata.name"  # Kubernetes puts this label on every namespace
SUPPORTED_PROTOCOLS = ("TCP", "UDP")
DEFAULT_PROTOCOL = "TCP"
ALLOWED_KEYS = {
    "spec": {"podSelector", "policyTypes", "ingress", "egress"},
    "rule": {"from", "to", "ports"},
    "peer": {"podSelector", "namespaceSelector"},
    "port": {"port", "protocol"},
    "selector": {"matchLabels"},
}
DIRECTIONS = (("Ingress", "ingress", "from"), ("Egress", "egress", "to"))


class Unsupported(Exception):
    pass


def only_keys(where, mapping, kind):
    if not isinstance(mapping, dict):
        raise Unsupported("%s: expected a mapping, got %r" % (where, mapping))
    extra = set(mapping) - ALLOWED_KEYS[kind]
    if extra:
        raise Unsupported("%s: unsupported field(s) %s" % (where, sorted(extra)))


def selector_matches(where, selector, labels):
    # {} matches everything; only matchLabels is understood.
    only_keys(where, selector, "selector")
    wanted = selector.get("matchLabels") or {}
    return all(labels.get(key) == value for key, value in wanted.items())


def check_policy_fields(policy):
    """Raises Unsupported for any field the simulator does not model, so it is never silently ignored."""
    where = "NetworkPolicy/%s" % policy["metadata"]["name"]
    spec = policy.get("spec") or {}
    only_keys(where, spec, "spec")
    only_keys(where + " podSelector", spec.get("podSelector") or {}, "selector")
    for kind in spec.get("policyTypes") or []:
        if kind not in ("Ingress", "Egress"):
            raise Unsupported("%s: policyType %r" % (where, kind))
    for _, rules_key, peers_key in DIRECTIONS:
        for rule in spec.get(rules_key) or []:
            only_keys(where, rule, "rule")
            for peer in rule.get(peers_key) or []:
                only_keys(where + " peer", peer, "peer")
                for sel in ("podSelector", "namespaceSelector"):
                    if sel in peer:
                        only_keys(where + " " + sel, peer[sel] or {}, "selector")
            for port in rule.get("ports") or []:
                only_keys(where + " port", port, "port")
                number = port.get("port")
                if not isinstance(number, int) or isinstance(number, bool):
                    raise Unsupported("%s: only numeric ports, got %r" % (where, number))
                if port.get("protocol", DEFAULT_PROTOCOL) not in SUPPORTED_PROTOCOLS:
                    raise Unsupported("%s: protocol %r" % (where, port.get("protocol")))


def policy_types(policy):
    spec = policy.get("spec") or {}
    if spec.get("policyTypes"):
        return spec["policyTypes"]
    return ["Ingress", "Egress"] if "egress" in spec else ["Ingress"]  # the Kubernetes default


def peer_matches(peer, own_namespace, other):
    # One peer item: both selectors present mean AND; one present means just that one (plan 4.1 rule 3).
    # An outside address (no namespace) is never a pod, so no pod or namespace selector can match it.
    if other["namespace"] is None:
        return False
    if "namespaceSelector" in peer:
        ns_labels = {NAMESPACE_NAME_LABEL: other["namespace"]}
        if not selector_matches("namespaceSelector", peer["namespaceSelector"] or {}, ns_labels):
            return False
    elif other["namespace"] != own_namespace:
        return False  # a bare podSelector means the policy's own namespace only
    if "podSelector" in peer and not selector_matches("podSelector", peer["podSelector"] or {}, other["labels"]):
        return False
    return True


def port_matches(rule, port, protocol):
    ports = rule.get("ports")
    if not ports:
        return True  # no ports listed = every port
    return any(p["port"] == port and p.get("protocol", DEFAULT_PROTOCOL) == protocol for p in ports)


def side_allows(policies, direction, me, other, port, protocol):
    """One end of a flow: me is the pod the policies are looked up for, other is the far end."""
    kind, rules_key, peers_key = next(d for d in DIRECTIONS if d[0] == direction)
    selecting = []
    if me["namespace"] is not None:  # an outside address has no policies
        for policy in policies:
            spec = policy.get("spec") or {}
            if policy["metadata"].get("namespace") != me["namespace"] or kind not in policy_types(policy):
                continue
            if selector_matches("podSelector", spec.get("podSelector") or {}, me["labels"]):
                selecting.append(spec)
    if not selecting:
        return True  # no policy selects the pod: not isolated in this direction
    for spec in selecting:
        for rule in spec.get(rules_key) or []:
            peers = rule.get(peers_key)
            peer_ok = peers is None or any(peer_matches(p, me["namespace"], other) for p in peers)
            if peer_ok and port_matches(rule, port, protocol):
                return True
    return False


def allowed(policies, source, destination, port, protocol=DEFAULT_PROTOCOL):
    """A flow needs both ends: the source's egress and the destination's ingress (plan 4.1 rule 2)."""
    return (side_allows(policies, "Egress", source, destination, port, protocol)
            and side_allows(policies, "Ingress", destination, source, port, protocol))


def load_policies(folder):
    policies = []
    for path in sorted(Path(folder).rglob("*.yaml")):
        for doc in yaml.safe_load_all(path.read_text(encoding="utf-8")):
            if isinstance(doc, dict) and doc.get("kind") == "NetworkPolicy":
                check_policy_fields(doc)
                policies.append(doc)
    return policies


def as_list(value):
    return value if isinstance(value, list) else [value]


def expand_flows(data):
    """flows.yaml: pods (name -> namespace, labels) and flows; from, to, port and protocol may be lists."""
    pods = {}
    for name, pod in data["pods"].items():
        pods[name] = {"namespace": pod.get("namespace"), "labels": pod.get("labels") or {}}
    flows = []
    for flow in data["flows"]:
        for s in as_list(flow["from"]):
            for t in as_list(flow["to"]):
                for number in as_list(flow["port"]):
                    for proto in as_list(flow.get("protocol", DEFAULT_PROTOCOL)):
                        flows.append({"id": flow["id"], "expect": flow["expect"], "from": s, "to": t,
                                      "port": number, "protocol": proto, "source": pods[s], "target": pods[t]})
    return flows


def main(arguments):
    only = None
    if "--only" in arguments:
        index = arguments.index("--only")
        only = arguments[index + 1] if index + 1 < len(arguments) else None
        arguments = arguments[:index] + arguments[index + 2:]
    if len(arguments) != 2 or only not in (None, "allow", "deny"):
        print("usage: check_netpol.py <policy-folder> <flows.yaml> [--only allow|deny]")
        return 2
    folder, flows_file = arguments
    if not Path(folder).is_dir() or not Path(flows_file).is_file():
        print("check_netpol: no such policy folder or flows file")
        return 2
    try:
        policies = load_policies(folder)
        flows = expand_flows(yaml.safe_load(Path(flows_file).read_text(encoding="utf-8")))
    except Unsupported as error:
        print("check_netpol: UNSUPPORTED: %s" % error)
        return 2
    wrong = 0
    checked = 0
    for flow in flows:
        if only and flow["expect"] != only:
            continue
        checked += 1
        verdict = "allow" if allowed(policies, flow["source"], flow["target"], flow["port"], flow["protocol"]) else "deny"
        status = "ok" if verdict == flow["expect"] else "WRONG"
        wrong += status == "WRONG"
        print("%s %s %s->%s %d/%s: %s (expected %s)" % (status, flow["id"], flow["from"], flow["to"],
                                                      flow["port"], flow["protocol"], verdict, flow["expect"]))
    if checked == 0:
        print("check_netpol: no flows checked")  # checking nothing proves nothing
        return 2
    print("check_netpol: %d flow(s), %d wrong" % (checked, wrong))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
