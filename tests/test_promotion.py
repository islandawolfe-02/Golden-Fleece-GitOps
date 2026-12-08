"""Promotion checks (plan 3 and section 11, step 17): the allow-list, the updater config, the overlays and the
three scripts that handle digests. Static only: no Docker, no network; `imagetools` is a stub (test seam).
Run from the repo root: python3 -m unittest tests.test_promotion
"""
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
# IMAGETOOLS is split on spaces, and this repo's folder name has one, so the stub is copied to a path without spaces.
STUB = Path(tempfile.mkdtemp(prefix="stub")) / "imagetools-stub.sh"
shutil.copy(ROOT / "tests" / "fixtures" / "promotion" / "imagetools-stub.sh", STUB)
PLACEHOLDER = "sha256:" + "0" * 64
REAL_DIGEST = "sha256:" + "b" * 64
STUB_DIGEST = "sha256:" + "a" * 64
SERVICES = "ghcr.io/islandawolfe-02/golden-fleece-quest-services/"
EXPECTED_ALLOWED = {
    "ghcr.io/islandawolfe-02/golden-fleece-quest-web/harbour",
    SERVICES + "game-api", SERVICES + "session-store", SERVICES + "hint", SERVICES + "model", SERVICES + "collector",
}
EXPECTED_NAMESPACE = {
    "network-policies": None, "loki": "gf-observability", "grafana": "gf-observability",
    "collector": "gf-observability", "model": "gf-external", "egress-gateway": "gf-egress",
    "session-store": "gf-backend", "hint": "gf-backend", "game-api": "gf-backend",
    "harbour": "gf-frontend", "image-updater": "argocd",
}
CONFIG = "base/image-updater/promotion-config.yaml"


def make_copy():
    """A throw-away copy of the files the promotion checks read (no spaces in the path: the stub path is word-split)."""
    work = Path(tempfile.mkdtemp(prefix="promo"))
    for folder in ("promotion", "overlays", "base/image-updater"):
        shutil.copytree(ROOT / folder, work / folder)
    return work


def run(script, *args, work=None, env=None):
    merged = {**os.environ, "IMAGETOOLS": "bash %s" % STUB, **(env or {})}
    return subprocess.run(["bash", str(ROOT / "scripts" / script), *map(str, args)] if script.endswith(".sh")
                          else ["python3", str(ROOT / "scripts" / script), *map(str, args)],
                          capture_output=True, text=True, env=merged, cwd=work or ROOT)


def edit(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text, "the edit would change nothing: %s not in %s" % (old, path)
    path.write_text(text.replace(old, new), encoding="utf-8")


class TestPromotionConfig(unittest.TestCase):
    def setUp(self):
        self.work = make_copy()
        self.addCleanup(shutil.rmtree, self.work, True)

    def check(self):
        return run("check_promotion.py", self.work)

    def test_allow_list_names_exactly_the_six_release_images(self):
        names = {l.strip() for l in (ROOT / "promotion/allowed-images.txt").read_text().splitlines()
                 if l.strip() and not l.startswith("#")}
        self.assertEqual(EXPECTED_ALLOWED, names)

    def test_the_real_promotion_files_pass(self):
        result = self.check()
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_configured_images_are_considered_when_argo_reports_no_image_summary(self):
        document = yaml.safe_load((ROOT / CONFIG).read_text())
        self.assertIs(True, document["spec"]["commonUpdateSettings"].get("forceUpdate"))

    def test_missing_disabled_or_non_boolean_image_discovery_is_rejected(self):
        path = self.work / CONFIG
        original = path.read_text()
        for value in (None, False, "true", 1):
            with self.subTest(value=value):
                document = yaml.safe_load(original)
                settings = document["spec"]["commonUpdateSettings"]
                if value is None:
                    settings.pop("forceUpdate", None)
                else:
                    settings["forceUpdate"] = value
                path.write_text(yaml.safe_dump(document, sort_keys=False))
                result = self.check()
                self.assertEqual(1, result.returncode)
                self.assertIn("rule=updater-image-discovery", result.stdout)

    def test_an_image_cannot_disable_the_common_discovery_setting(self):
        path = self.work / CONFIG
        document = yaml.safe_load(path.read_text())
        document["spec"]["applicationRefs"][0]["images"][0]["commonUpdateSettings"] = {"forceUpdate": False}
        path.write_text(yaml.safe_dump(document, sort_keys=False))
        result = self.check()
        self.assertEqual(1, result.returncode)
        self.assertIn("rule=updater-application", result.stdout)

    def test_an_overlay_image_outside_the_allow_list_is_rejected(self):
        overlay = self.work / "overlays/mac/hint/kustomization.yaml"
        edit(overlay, "images:\n", "images:\n  - name: ghcr.io/someone-else/evil\n    digest: %s\n" % REAL_DIGEST)
        result = self.check()
        self.assertEqual(1, result.returncode)
        self.assertIn("rule=overlay-image-not-allowed", result.stdout)

    def test_a_tag_other_than_release_is_rejected(self):
        edit(self.work / CONFIG, 'allowTags: "regexp:^release$"', 'allowTags: "regexp:^latest$"')
        result = self.check()
        self.assertEqual(1, result.returncode)
        self.assertIn("rule=updater-tag", result.stdout)

    def test_a_strategy_other_than_digest_is_rejected(self):
        edit(self.work / CONFIG, "updateStrategy: digest", "updateStrategy: semver")
        result = self.check()
        self.assertEqual(1, result.returncode)
        self.assertIn("rule=updater-strategy", result.stdout)

    def test_a_write_branch_other_than_image_updates_is_rejected(self):
        edit(self.work / CONFIG, "branch: main:image-updates", "branch: main")
        result = self.check()
        self.assertEqual(1, result.returncode)
        self.assertIn("rule=updater-branch", result.stdout)

    def test_automatic_pr_creation_is_rejected(self):
        edit(self.work / CONFIG, "writeBackTarget: kustomization", "writeBackTarget: kustomization\n      pullRequest: {github: {}}")
        result = self.check()
        self.assertEqual(1, result.returncode)
        self.assertIn("rule=updater-review", result.stdout)

    def test_application_overrides_cannot_bypass_the_global_promotion_route(self):
        edit(self.work / CONFIG, "namePattern: p5-hint", "namePattern: p5-hint\n      writeBackConfig: {method: argocd}")
        result = self.check()
        self.assertEqual(1, result.returncode)
        self.assertIn("rule=updater-application", result.stdout)

    def test_missing_or_duplicate_applications_are_rejected(self):
        path = self.work / CONFIG
        document = yaml.safe_load(path.read_text())
        refs = document["spec"]["applicationRefs"]
        for changed in (refs[:-1], refs[:-1] + [refs[0]]):
            with self.subTest(refs=len(changed)):
                document["spec"]["applicationRefs"] = changed
                path.write_text(yaml.safe_dump(document))
                self.assertEqual(1, self.check().returncode)

    def test_a_controller_identity_other_than_the_owner_is_rejected(self):
        path = self.work / "base/image-updater/controller-config.yaml"
        edit(path, "git.user: islandawolfe-02", "git.user: someone-else")
        result = self.check()
        self.assertEqual(1, result.returncode)
        self.assertIn("rule=updater-controller-config", result.stdout)

    def test_direct_application_write_back_is_rejected(self):
        edit(self.work / CONFIG, "method: git:secret:argocd/image-updater-deploy-key", "method: argocd")
        result = self.check()
        self.assertEqual(1, result.returncode)
        self.assertIn("rule=updater-write-back", result.stdout)

    def test_the_config_is_a_real_custom_resource_not_an_inert_config_map(self):
        document = yaml.safe_load((ROOT / CONFIG).read_text())
        self.assertEqual("ImageUpdater", document["kind"])
        self.assertEqual("argocd-image-updater.argoproj.io/v1alpha1", document["apiVersion"])

    def test_an_image_in_the_updater_config_outside_the_allow_list_is_rejected(self):
        edit(self.work / CONFIG, SERVICES + "hint", "ghcr.io/someone-else/evil")
        result = self.check()
        self.assertEqual(1, result.returncode)
        self.assertIn("rule=updater-image-not-allowed", result.stdout)


class TestOverlays(unittest.TestCase):
    def test_every_component_has_an_overlay_with_its_namespace(self):
        for component, namespace in EXPECTED_NAMESPACE.items():
            with self.subTest(component=component):
                path = ROOT / "overlays/mac" / component / "kustomization.yaml"
                self.assertTrue(path.is_file(), "missing %s" % path)
                document = yaml.safe_load(path.read_text(encoding="utf-8"))
                self.assertEqual(namespace, document.get("namespace"))
                self.assertIn("../../../base/%s" % component, document["resources"])

    def test_training_failures_is_set_in_the_overlay_and_not_in_base(self):
        for component in ("game-api", "session-store"):
            with self.subTest(component=component):
                self.assertNotIn("TRAINING_FAILURES", (ROOT / "base" / component / "deployment.yaml").read_text())
                self.assertIn("TRAINING_FAILURES", (ROOT / "overlays/mac" / component / "kustomization.yaml").read_text())


class TestPinFirstDigests(unittest.TestCase):
    def setUp(self):
        self.work = make_copy()
        self.addCleanup(shutil.rmtree, self.work, True)
        # Test the bootstrap state even after the real repository has been pinned.
        for path in (self.work / "overlays").rglob("kustomization.yaml"):
            document = yaml.safe_load(path.read_text())
            for image in document.get("images", []):
                if image["name"] in EXPECTED_ALLOWED:
                    image["digest"] = PLACEHOLDER
            path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    def count_placeholders(self):
        return sum(p.read_text().count(PLACEHOLDER) for p in (self.work / "overlays").rglob("kustomization.yaml"))

    def test_it_replaces_the_placeholders_of_the_six_release_images_only(self):
        before = self.count_placeholders()
        result = run("pin-first-digests.sh", self.work)
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        after = self.count_placeholders()
        self.assertEqual(before - len(EXPECTED_ALLOWED), after)  # one entry per image; third-party digests stay
        hint = (self.work / "overlays/mac/hint/kustomization.yaml").read_text()
        self.assertIn(STUB_DIGEST, hint)

    def test_it_changes_nothing_when_the_registry_cannot_be_read(self):
        before = (self.work / "overlays/mac/hint/kustomization.yaml").read_text()
        result = run("pin-first-digests.sh", self.work, env={"STUB_FAIL": "1"})
        self.assertEqual(1, result.returncode)
        self.assertEqual(before, (self.work / "overlays/mac/hint/kustomization.yaml").read_text())

    def test_it_refuses_a_digest_that_is_not_sixty_four_hex_characters(self):
        before = self.count_placeholders()
        result = run("pin-first-digests.sh", self.work, env={"STUB_RELEASE_DIGEST": "sha256:zzz"})
        self.assertEqual(1, result.returncode)
        self.assertEqual(before, self.count_placeholders())
        self.assertIn(PLACEHOLDER, (self.work / "overlays/mac/hint/kustomization.yaml").read_text())


class TestCheckNoPlaceholders(unittest.TestCase):
    def setUp(self):
        self.work = make_copy()
        self.addCleanup(shutil.rmtree, self.work, True)
        path = self.work / "overlays/mac/hint/kustomization.yaml"
        document = yaml.safe_load(path.read_text())
        document["images"][0]["digest"] = PLACEHOLDER
        path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")

    def test_it_fails_while_a_placeholder_digest_is_present(self):
        result = run("check-no-placeholders.sh", self.work)
        self.assertEqual(1, result.returncode)
        self.assertIn("placeholder", result.stdout)

    def test_it_passes_once_every_digest_is_real(self):
        for path in (self.work / "overlays").rglob("kustomization.yaml"):
            path.write_text(path.read_text().replace(PLACEHOLDER, REAL_DIGEST), encoding="utf-8")
        result = run("check-no-placeholders.sh", self.work)
        self.assertEqual(0, result.returncode, result.stdout)

    def test_it_never_passes_when_there_are_no_overlays(self):
        shutil.rmtree(self.work / "overlays")
        result = run("check-no-placeholders.sh", self.work)
        self.assertEqual(2, result.returncode)


class TestCheckDigests(unittest.TestCase):
    def setUp(self):
        self.work = make_copy()
        self.addCleanup(shutil.rmtree, self.work, True)
        for path in (self.work / "overlays").rglob("kustomization.yaml"):
            path.write_text(re.sub(r"sha256:[0-9a-f]{64}", STUB_DIGEST, path.read_text()), encoding="utf-8")

    def test_it_passes_when_every_digest_has_both_platforms(self):
        result = run("check-digests.sh", self.work)
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_it_fails_when_a_platform_is_missing(self):
        result = run("check-digests.sh", self.work, env={"STUB_ARCHS": "amd64"})
        self.assertEqual(1, result.returncode)
        self.assertIn("arm64", result.stdout)

    def test_it_skips_placeholders_in_the_existence_check(self):
        hint = self.work / "overlays/mac/hint/kustomization.yaml"
        hint.write_text(hint.read_text().replace(STUB_DIGEST, PLACEHOLDER), encoding="utf-8")
        result = run("check-digests.sh", self.work, env={"STUB_ARCHS": "amd64,arm64"})
        self.assertEqual(0, result.returncode, result.stdout)
        self.assertIn("skipped placeholder", result.stdout)

    def test_for_an_image_updates_pr_the_digest_must_equal_release_now(self):
        stale = run("check-digests.sh", self.work, env={"EQUALS_RELEASE": "1", "STUB_RELEASE_DIGEST": REAL_DIGEST})
        self.assertEqual(1, stale.returncode)
        self.assertIn("release", stale.stdout)
        fresh = run("check-digests.sh", self.work, env={"EQUALS_RELEASE": "1", "STUB_RELEASE_DIGEST": STUB_DIGEST})
        self.assertEqual(0, fresh.returncode, fresh.stdout)

    def test_it_is_pending_not_passed_when_the_tool_is_missing(self):
        result = run("check-digests.sh", self.work, env={"IMAGETOOLS": "no-such-tool-here imagetools"})
        self.assertEqual(3, result.returncode)
        self.assertIn("pending", result.stdout)


if __name__ == "__main__":
    unittest.main()
