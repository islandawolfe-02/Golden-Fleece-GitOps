"""Network policy tests (plan 4.4, declared not proven). Run from the repo root: python3 -m unittest tests.test_netpol"""
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import check_netpol  # noqa: E402

POLICY_FOLDER = ROOT / "base" / "network-policies"
FLOWS = check_netpol.expand_flows(yaml.safe_load((ROOT / "tests" / "flows.yaml").read_text(encoding="utf-8")))
# A missing or empty folder gives no policies, so every flow is allowed (the step-6 RED).
POLICIES = check_netpol.load_policies(POLICY_FOLDER) if POLICY_FOLDER.is_dir() else []
FIVE_NAMESPACES = {"gf-frontend", "gf-backend", "gf-egress", "gf-external", "gf-observability"}


def verdict(flow):
    return check_netpol.allowed(POLICIES, flow["source"], flow["target"], flow["port"], flow["protocol"])


def flows_expecting(expected):
    return [flow for flow in FLOWS if flow["expect"] == expected]


def first_flow(source, target):
    return next(flow for flow in FLOWS if flow["from"] == source and flow["to"] == target)


class TestDenied(unittest.TestCase):
    def test_every_denied_flow_is_denied(self):
        for flow in flows_expecting("deny"):
            with self.subTest(flow=flow["id"], source=flow["from"], target=flow["to"], port=flow["port"]):
                self.assertFalse(verdict(flow), "reported ALLOWED")

    def test_default_deny_exists_in_all_five_namespaces(self):
        found = set()
        for policy in POLICIES:
            spec = policy["spec"]
            is_deny_all = (spec["podSelector"] == {} and set(spec.get("policyTypes", [])) == {"Ingress", "Egress"}
                           and not spec.get("ingress") and not spec.get("egress"))
            if is_deny_all:
                found.add(policy["metadata"]["namespace"])
        self.assertEqual(FIVE_NAMESPACES, found)


class TestAllowed(unittest.TestCase):
    def test_every_allowed_flow_is_allowed(self):
        for flow in flows_expecting("allow"):
            with self.subTest(flow=flow["id"], source=flow["from"], target=flow["to"], port=flow["port"], protocol=flow["protocol"]):
                self.assertTrue(verdict(flow), "reported DENIED")

    def test_only_game_api_may_call_session_store(self):
        # Plan 4.3: hint is refused (D1), game-api is allowed (F2).
        self.assertFalse(verdict(first_flow("hint", "session-store")))
        self.assertTrue(verdict(first_flow("game-api", "session-store")))

    def test_gateway_is_the_only_egress_to_the_external_namespace(self):
        external_callers = {flow["from"] for flow in FLOWS if flow["to"] == "model" and verdict(flow)}
        self.assertEqual({"egress-gateway"}, external_callers)


def policy(namespace, selector, ingress=None, egress=None, types=None):
    spec = {"podSelector": {"matchLabels": selector} if selector else {}}
    if ingress is not None:
        spec["ingress"] = ingress
    if egress is not None:
        spec["egress"] = egress
    if types:
        spec["policyTypes"] = types
    return {"kind": "NetworkPolicy", "metadata": {"name": "t", "namespace": namespace}, "spec": spec}


def namespace_is(name):
    return {"matchLabels": {"kubernetes.io/metadata.name": name}}


class TestSimulator(unittest.TestCase):
    """The simulator itself: it must be able to say yes, say no, and combine selectors correctly."""
    A = {"namespace": "a", "labels": {"n": "one"}}
    B = {"namespace": "b", "labels": {"n": "two"}}

    def test_a_pod_no_policy_selects_is_open(self):
        self.assertTrue(check_netpol.allowed([], self.A, self.B, 80))

    def test_default_deny_blocks_each_end(self):
        self.assertFalse(check_netpol.allowed([policy("b", None, types=["Ingress"])], self.A, self.B, 80))
        self.assertFalse(check_netpol.allowed([policy("a", None, types=["Egress"])], self.A, self.B, 80))

    def test_a_flow_needs_both_ends(self):
        # Ingress on b allows a, but a's egress is denied by default.
        deny_a = policy("a", None, types=["Egress"])
        allow_b = policy("b", None, ingress=[{"from": [{"namespaceSelector": namespace_is("a")}]}], types=["Ingress"])
        self.assertFalse(check_netpol.allowed([deny_a, allow_b], self.A, self.B, 80))
        allow_a = policy("a", None, egress=[{"to": [{"namespaceSelector": namespace_is("b")}]}], types=["Egress"])
        self.assertTrue(check_netpol.allowed([deny_a, allow_a, allow_b], self.A, self.B, 80))

    def test_namespace_and_pod_selector_in_one_item_mean_and(self):
        rule = policy("b", None, ingress=[{"from": [{"namespaceSelector": namespace_is("a"), "podSelector": {"matchLabels": {"n": "one"}}}]}], types=["Ingress"])
        self.assertTrue(check_netpol.allowed([rule], self.A, self.B, 80))
        self.assertFalse(check_netpol.allowed([rule], {"namespace": "a", "labels": {"n": "nope"}}, self.B, 80))

    def test_two_items_mean_or(self):
        rule = policy("b", None, ingress=[{"from": [{"namespaceSelector": namespace_is("a")}, {"podSelector": {"matchLabels": {"n": "zzz"}}}]}], types=["Ingress"])
        self.assertTrue(check_netpol.allowed([rule], {"namespace": "a", "labels": {"n": "nope"}}, self.B, 80))

    def test_bare_pod_selector_means_own_namespace_only(self):
        rule = policy("b", None, ingress=[{"from": [{"podSelector": {"matchLabels": {"n": "one"}}}]}], types=["Ingress"])
        self.assertFalse(check_netpol.allowed([rule], self.A, self.B, 80))  # same labels, other namespace
        self.assertTrue(check_netpol.allowed([rule], {"namespace": "b", "labels": {"n": "one"}}, self.B, 80))

    def test_ports_and_protocols_are_matched(self):
        rule = policy("b", None, ingress=[{"ports": [{"port": 80, "protocol": "TCP"}]}], types=["Ingress"])
        self.assertTrue(check_netpol.allowed([rule], self.A, self.B, 80, "TCP"))
        self.assertFalse(check_netpol.allowed([rule], self.A, self.B, 80, "UDP"))
        self.assertFalse(check_netpol.allowed([rule], self.A, self.B, 81, "TCP"))

    def test_an_outside_address_matches_no_selector(self):
        outside = {"namespace": None, "labels": {}}
        rule = policy("a", None, egress=[{"to": [{"podSelector": {}}]}], types=["Egress"])
        self.assertFalse(check_netpol.allowed([rule], self.A, outside, 443))


class TestSimulatorRejectsUnsupportedFields(unittest.TestCase):
    """Plan 4.4: an unsupported field must make the simulator fail loudly, never be ignored."""

    def check(self, spec_extra):
        bad = {"kind": "NetworkPolicy", "metadata": {"name": "bad", "namespace": "a"}, "spec": dict({"podSelector": {}}, **spec_extra)}
        return check_netpol.check_policy_fields(bad)

    def assert_unsupported(self, spec_extra):
        with self.assertRaises(check_netpol.Unsupported):
            self.check(spec_extra)

    def test_ip_block(self):
        self.assert_unsupported({"egress": [{"to": [{"ipBlock": {"cidr": "10.0.0.0/8"}}]}]})

    def test_end_port(self):
        self.assert_unsupported({"egress": [{"ports": [{"port": 80, "endPort": 90}]}]})

    def test_named_port(self):
        self.assert_unsupported({"ingress": [{"ports": [{"port": "http"}]}]})

    def test_sctp(self):
        self.assert_unsupported({"ingress": [{"ports": [{"port": 80, "protocol": "SCTP"}]}]})

    def test_match_expressions(self):
        self.assert_unsupported({"podSelector": {"matchExpressions": [{"key": "a", "operator": "Exists"}]}})
        self.assert_unsupported({"ingress": [{"from": [{"podSelector": {"matchExpressions": []}}]}]})

    def test_unknown_spec_key(self):
        self.assert_unsupported({"somethingNew": 1})

    def test_a_supported_policy_loads(self):
        self.check({"policyTypes": ["Ingress"], "ingress": [{"from": [{"podSelector": {}}], "ports": [{"port": 80}]}]})


if __name__ == "__main__":
    unittest.main()
