#!/usr/bin/env python3
"""Expands tests/flows.yaml into one probe per line for scripts/netpol-probe.sh (plan 4.4, the Mac check V5).

Usage: netpol_probe_plan.py [flows.yaml]
Prints tab-separated: probe-id, expect (allow or deny), source namespace, source labels (k=v,k=v), target host, port.
Only TCP application probes are made. Each hostname must resolve, but this does not separately verify both
DNS transports in F11; those remain an additional live check.
Reads only; touches no cluster.
"""
import sys
from pathlib import Path

import yaml

DEFAULT_FLOWS = Path(__file__).resolve().parent.parent / "tests" / "flows.yaml"
DNS_POD = "coredns"
OUTSIDE_HOSTS = {"internet": "1.1.1.1", "kube-api": "kubernetes.default.svc.cluster.local"}


def as_list(value):
    return value if isinstance(value, list) else [value]


def host_of(pods, name):
    """A pod is reached through the Service that has the component name; outside addresses have fixed hosts."""
    if name in OUTSIDE_HOSTS:
        return OUTSIDE_HOSTS[name]
    return "%s.%s.svc.cluster.local" % (name, pods[name]["namespace"])


def labels_of(pod):
    return ",".join("%s=%s" % pair for pair in sorted((pod.get("labels") or {}).items()))


def plan(flows_path):
    data = yaml.safe_load(Path(flows_path).read_text(encoding="utf-8"))
    pods, lines = data["pods"], []
    for flow in data["flows"]:
        count = 0
        for source in as_list(flow["from"]):
            for target in as_list(flow["to"]):
                if target == DNS_POD:
                    continue
                for port in as_list(flow["port"]):
                    count += 1
                    probe_id = "netpol-probe-%s-%d" % (flow["id"].lower(), count)
                    lines.append("\t".join([probe_id, flow["expect"], pods[source]["namespace"], labels_of(pods[source]),
                                            host_of(pods, target), str(port)]))
    return lines


def main(arguments):
    flows = arguments[0] if arguments else DEFAULT_FLOWS
    if not Path(flows).is_file():
        print("netpol_probe_plan: no such file: %s" % flows, file=sys.stderr)
        return 2
    lines = plan(flows)
    if not lines:
        print("netpol_probe_plan: no probes in %s" % flows, file=sys.stderr)  # planning nothing must not pass
        return 2
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
