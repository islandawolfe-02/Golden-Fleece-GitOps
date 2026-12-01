"""Controller token boundary and strict custom-resource schemas; no cluster or network."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import policy_check


class TestControllerToken(unittest.TestCase):
    def test_only_the_expected_deployment_namespace_and_account_may_use_the_api(self):
        controller = "argocd-image-updater-controller"
        for kind, name, namespace, account, allowed in (
            ("Deployment", controller, "argocd", controller, True),
            ("Deployment", controller, "gf-backend", controller, False),
            ("Deployment", controller, "argocd", "default", False),
            ("Deployment", "game-api", "argocd", controller, False),
            ("Pod", controller, "argocd", controller, False),
        ):
            with self.subTest(kind=kind, name=name, namespace=namespace, account=account):
                pod = {"automountServiceAccountToken": True, "serviceAccountName": account}
                document = {"kind": kind, "metadata": {"name": name, "namespace": namespace},
                            "spec": pod if kind == "Pod" else {"template": {"spec": pod}}}
                self.assertEqual(allowed, not policy_check.rule_service_account_token(document))


class TestCustomResourceSchemas(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="updater schema ")
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.source = self.folder / "render.yaml"
        self.schemas = self.folder / "schemas"
        self.document = {
            "apiVersion": "apiextensions.k8s.io/v1", "kind": "CustomResourceDefinition",
            "spec": {"group": "example.test", "names": {"kind": "Example"},
                     "versions": [{"name": "v1", "served": True, "schema": {"openAPIV3Schema": {
                         "type": "object", "properties": {
                             "spec": {"type": "object", "properties": {"value": {"type": "string"}}},
                             "labels": {"type": "object", "additionalProperties": {"type": "string"}},
                         }}}}]},
        }

    def run_extractor(self):
        self.source.write_text(yaml.safe_dump(self.document))
        return subprocess.run([sys.executable, str(ROOT / "scripts/crd-schemas.py"), str(self.source), str(self.schemas)],
                              capture_output=True, text=True)

    def test_schemas_close_unknown_fields_but_keep_explicit_maps(self):
        self.assertEqual(0, self.run_extractor().returncode)
        schema = json.loads((self.schemas / "example.test/example_v1.json").read_text())
        self.assertIs(schema["additionalProperties"], False)
        self.assertIs(schema["properties"]["spec"]["additionalProperties"], False)
        self.assertEqual({"type": "string"}, schema["properties"]["labels"]["additionalProperties"])

    def test_a_served_version_without_a_schema_fails(self):
        del self.document["spec"]["versions"][0]["schema"]
        self.assertNotEqual(0, self.run_extractor().returncode)

    def test_an_identity_cannot_write_outside_the_schema_directory(self):
        self.document["spec"]["group"] = "../escaped"
        self.assertNotEqual(0, self.run_extractor().returncode)
        self.assertFalse((self.folder / "escaped").exists())

    def test_native_documents_do_not_create_custom_schemas(self):
        self.document = {"apiVersion": "v1", "kind": "ConfigMap"}
        self.assertEqual(0, self.run_extractor().returncode)
        self.assertFalse(self.schemas.exists())


if __name__ == "__main__":
    unittest.main()
