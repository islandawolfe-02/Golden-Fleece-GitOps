"""App-of-apps checks (plan 1.2 and section 11, step 18). Static only. Run from the repo root:
python3 -m unittest tests.test_apps
Each rule is proved on a temporary copy of the real apps/, overlays/ and base PVC files with one thing broken.
"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CHECKER = ROOT / "scripts" / "check_apps.py"
SYNC_WAVE = "argocd.argoproj.io/sync-wave"
# The plan 1.2 table, written out again here on purpose: the checker's own table must agree with the plan, not with itself.
EXPECTED = {
    "network-policies": ("-1", "gf-backend", "p5"),
    "loki": ("0", "gf-observability", "p5"),
    "grafana": ("0", "gf-observability", "p5"),
    "collector": ("0", "gf-observability", "p5"),
    "model": ("1", "gf-external", "p5"),
    "egress-gateway": ("2", "gf-egress", "p5"),
    "session-store": ("3", "gf-backend", "p5"),
    "hint": ("3", "gf-backend", "p5"),
    "game-api": ("3", "gf-backend", "p5"),
    "harbour": ("4", "gf-frontend", "p5"),
    "image-updater": ("5", "argocd", "p5-platform"),
}


def load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def save(path, doc):
    path.write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8", newline="\n")


class TestRealApps(unittest.TestCase):
    def test_every_component_has_one_application_with_the_planned_wave_namespace_and_project(self):
        for component, (wave, namespace, project) in EXPECTED.items():
            with self.subTest(component=component):
                app = load(ROOT / "apps" / (component + ".yaml"))
                self.assertEqual("p5-" + component, app["metadata"]["name"])
                self.assertEqual("argocd", app["metadata"]["namespace"])
                self.assertEqual(wave, app["metadata"]["annotations"][SYNC_WAVE])
                self.assertEqual(namespace, app["spec"]["destination"]["namespace"])
                self.assertEqual(project, app["spec"]["project"])
                self.assertEqual("overlays/mac/" + component, app["spec"]["source"]["path"])
                self.assertEqual("main", app["spec"]["source"]["targetRevision"])

    def test_only_the_platform_app_uses_the_platform_project(self):
        platform = [f.stem for f in (ROOT / "apps").glob("*.yaml") if load(f)["spec"]["project"] == "p5-platform"]
        self.assertEqual(["image-updater"], platform)

    def test_sync_policy_is_automated_without_prune_retry_5_and_no_namespace_creation(self):
        for path in sorted((ROOT / "apps").glob("*.yaml")):
            with self.subTest(app=path.stem):
                policy = load(path)["spec"]["syncPolicy"]
                self.assertEqual({"selfHeal": True, "prune": False}, policy["automated"])
                self.assertEqual(5, policy["retry"]["limit"])
                self.assertNotIn("CreateNamespace=true", policy.get("syncOptions", []))
                self.assertNotIn("finalizers", load(path)["metadata"])

    def test_the_session_store_volume_claim_is_never_pruned_or_deleted_by_argo(self):
        claim = load(ROOT / "base" / "session-store" / "pvc.yaml")
        options = claim["metadata"]["annotations"]["argocd.argoproj.io/sync-options"]
        self.assertIn("Delete=false", options)
        self.assertIn("Prune=false", options)

    def test_the_server_side_apply_option_is_on_the_platform_app_only(self):
        for path in sorted((ROOT / "apps").glob("*.yaml")):
            options = load(path)["spec"]["syncPolicy"].get("syncOptions", [])
            self.assertEqual(path.stem == "image-updater", "ServerSideApply=true" in options, path.stem)


class TestCheckerRules(unittest.TestCase):
    def setUp(self):
        # A space in the folder name on purpose (the real repo's folder has one).
        self.work = Path(tempfile.mkdtemp(prefix="apps test "))
        self.addCleanup(shutil.rmtree, self.work, True)
        for folder in ("apps", "overlays"):
            if (ROOT / folder).is_dir():
                shutil.copytree(ROOT / folder, self.work / folder)
        (self.work / "base" / "session-store").mkdir(parents=True)
        shutil.copy(ROOT / "base" / "session-store" / "pvc.yaml", self.work / "base" / "session-store" / "pvc.yaml")

    def run_checker(self, expect_rule=None):
        result = subprocess.run([sys.executable, str(CHECKER), str(self.work)], capture_output=True, text=True)
        if expect_rule is None:
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        else:
            self.assertEqual(1, result.returncode, result.stdout + result.stderr)
            self.assertIn("rule=" + expect_rule, result.stdout)

    def edit_app(self, component, change):
        path = self.work / "apps" / (component + ".yaml")
        doc = load(path)
        change(doc)
        save(path, doc)

    def test_the_real_repo_passes(self):
        self.run_checker()

    def test_an_overlay_with_no_application_fails(self):
        (self.work / "apps" / "hint.yaml").unlink()
        self.run_checker("overlay-has-no-application")

    def test_an_application_with_no_overlay_fails(self):
        shutil.rmtree(self.work / "overlays" / "mac" / "hint")
        self.run_checker("application-has-no-overlay")

    def test_a_wave_out_of_the_planned_order_fails(self):
        self.edit_app("harbour", lambda d: d["metadata"]["annotations"].update({SYNC_WAVE: "2"}))
        self.run_checker("sync-wave")

    def test_a_destination_namespace_that_does_not_match_the_component_fails(self):
        self.edit_app("model", lambda d: d["spec"]["destination"].update({"namespace": "gf-backend"}))
        self.run_checker("destination-namespace")

    def test_a_game_app_in_the_platform_project_fails(self):
        self.edit_app("hint", lambda d: d["spec"].update({"project": "p5-platform"}))
        self.run_checker("project")

    def test_a_source_path_that_is_not_the_components_overlay_fails(self):
        self.edit_app("loki", lambda d: d["spec"]["source"].update({"path": "base/loki"}))
        self.run_checker("source-path")

    def test_prune_on_fails(self):
        self.edit_app("loki", lambda d: d["spec"]["syncPolicy"]["automated"].update({"prune": True}))
        self.run_checker("sync-policy")

    def test_a_missing_retry_fails(self):
        self.edit_app("loki", lambda d: d["spec"]["syncPolicy"].pop("retry"))
        self.run_checker("sync-policy")

    def test_create_namespace_fails(self):
        self.edit_app("loki", lambda d: d["spec"]["syncPolicy"].update({"syncOptions": ["CreateNamespace=true"]}))
        self.run_checker("sync-policy")

    def test_an_unknown_overlay_with_its_own_application_fails(self):
        shutil.copytree(self.work / "overlays" / "mac" / "hint", self.work / "overlays" / "mac" / "extra")
        shutil.copy(self.work / "apps" / "hint.yaml", self.work / "apps" / "extra.yaml")
        self.run_checker("unknown-component")

    def test_a_pvc_without_delete_false_fails(self):
        path = self.work / "base" / "session-store" / "pvc.yaml"
        doc = load(path)
        doc["metadata"]["annotations"]["argocd.argoproj.io/sync-options"] = "Prune=false"
        save(path, doc)
        self.run_checker("pvc-delete-false")

    def test_a_base_with_no_volume_claim_at_all_fails_instead_of_passing_vacuously(self):
        (self.work / "base" / "session-store" / "pvc.yaml").unlink()
        self.run_checker("pvc-delete-false")

    def test_no_apps_folder_fails_instead_of_passing_vacuously(self):
        shutil.rmtree(self.work / "apps")
        result = subprocess.run([sys.executable, str(CHECKER), str(self.work)], capture_output=True, text=True)
        self.assertNotEqual(0, result.returncode)


if __name__ == "__main__":
    unittest.main()
