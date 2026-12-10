"""Docs checks (plan section 11, step 20). Static only. Run from the repo root: python3 -m unittest tests.test_docs
The runbooks are for the owner to run ON THE MAC; these tests only read the text.
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
RUNBOOKS = ("bootstrap.md", "operations.md", "rollback.md", "private-switch.md", "key-rotation-log.md")
BOOTSTRAP_STEPS = 13  # steps 0 to 12 of plan section 8
EXPECTED_ADRS = (
    "0001-deploy-route-pull-based-gitops.md", "0003-egress-gateway-for-hint-path.md", "0005-https-for-the-apis.md",
    "0009-ship-nginx-logs-to-loki.md", "0011-new-deploy-repo-for-p5-kustomize-app-of-apps.md", "0017-tooling-and-third-party-images-for-the-deploy-repo.md",
)


def text_of(path):
    return path.read_text(encoding="utf-8")


class TestReadme(unittest.TestCase):
    def setUp(self):
        self.text = text_of(ROOT / "README.md")

    def test_port_forward_commands_are_bound_to_loopback_on_the_mac(self):
        for service in ("svc/harbour", "svc/grafana"):
            with self.subTest(service=service):
                self.assertRegex(self.text, r"port-forward --address 127\.0\.0\.1 .*" + service)

    def test_grafana_is_opened_by_ip_and_the_hsts_reason_is_given(self):
        self.assertIn("http://127.0.0.1:3000", self.text)
        self.assertIn("HSTS", self.text)
        self.assertIn("localhost", self.text)

    def test_no_wildcard_address_appears_in_the_readme(self):
        self.assertNotIn("0.0.0.0", self.text)

    def test_the_readme_names_local_checks_the_owner_runbook_and_the_ci_boundary(self):
        self.assertIn("scripts/run-tests.sh all", self.text)
        self.assertIn("docs/operations.md", self.text)
        self.assertIn("CI never deploys", self.text)


class TestRunbooks(unittest.TestCase):
    def test_every_runbook_exists_and_says_it_is_run_on_the_mac_by_the_owner(self):
        for name in RUNBOOKS:
            with self.subTest(doc=name):
                text = text_of(DOCS / name)
                self.assertIn("owner", text.lower())
                self.assertIn("Mac", text)

    def test_bootstrap_has_all_thirteen_steps_and_marks_the_destructive_one(self):
        text = text_of(DOCS / "bootstrap.md")
        for number in range(BOOTSTRAP_STEPS):
            with self.subTest(step=number):
                self.assertIn("\n| %d |" % number, text)
        self.assertIn("DESTRUCTIVE", text)
        self.assertIn("owner's call", text)
        self.assertIn("scripts/check-no-placeholders.sh", text)
        self.assertIn("executed on Mac", text)

    def test_the_bootstrap_gate_row_names_both_placeholder_gates(self):
        row = [line for line in text_of(DOCS / "bootstrap.md").splitlines() if line.startswith("| 8 |")][0]
        self.assertIn("check-no-placeholders.sh", row)
        self.assertIn("check-action-shas-real.sh", row)

    def test_bootstrap_names_the_pinned_inputs_and_their_verification(self):
        text = text_of(DOCS / "bootstrap.md")
        for word in ("tools.lock", "check-action-shas-real.sh", "bootstrap/argocd", "40-character"):
            with self.subTest(word=word):
                self.assertIn(word, text)

    def test_bootstrap_requires_reviewed_goldens_and_explains_the_egress_restart(self):
        text = text_of(DOCS / "bootstrap.md")
        for word in ("build-all.sh --bless", "review", "check-image-updater.sh", "ALL GATES PASS", "host not found"):
            with self.subTest(word=word):
                self.assertIn(word, text)

    def test_rollback_keeps_the_database_and_goes_through_git(self):
        text = text_of(DOCS / "rollback.md")
        for word in ("rollback.yml", "imagetools create", "Delete=false", "image-updates"):
            with self.subTest(word=word):
                self.assertIn(word, text)

    def test_private_switch_names_the_read_key_and_the_ghcr_decision(self):
        text = text_of(DOCS / "private-switch.md")
        for word in ("argocd.argoproj.io/secret-type: repository", "GHCR", "imagePullSecret"):
            with self.subTest(word=word):
                self.assertIn(word, text)

    def test_key_rotation_log_is_a_table_with_no_key_material(self):
        text = text_of(DOCS / "key-rotation-log.md")
        self.assertIn("| Date | Key | Reason |", text)
        self.assertNotIn("BEGIN", text)
        self.assertNotIn("ssh-ed25519 AAAA", text)


class TestCopies(unittest.TestCase):
    def test_the_safe_adr_copies_exist(self):
        for name in EXPECTED_ADRS:
            with self.subTest(adr=name):
                self.assertGreater(len(text_of(ROOT / "adr" / name)), 500)


if __name__ == "__main__":
    unittest.main()
