"""CI checks (plan section 10 and section 11, step 19). Static only: nothing here contacts GitHub or a registry.
Run from the repo root: python3 -m unittest tests.test_ci
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
FIXTURES = ROOT / "tests" / "fixtures"
ZERO_SHA = "0" * 40
# Words that would let CI touch a cluster, push, or run with more rights than reading. CI validates; it never deploys.
FORBIDDEN_IN_WORKFLOWS = (
    "kubectl", "helm ", "argocd ", "kubeconfig", "git push", "pull_request_target", "workflow_run",
    "contents: write", "packages: write", "id-token", "{{ secrets.", "docker push",
)
# The guards of steps 1 to 4 that validate.yml must run, each with a fixture that must make it fail.
GUARDS = {
    "scripts/check-no-attribution.sh": FIXTURES / "attribution-files",
    "scripts/check-no-secrets.sh": FIXTURES / "secret-kind",
    "scripts/check-actions-pinned.sh": FIXTURES / "unpinned",
    "scripts/check-lf.sh": FIXTURES / "crlf",
}
REQUIRED_COMMANDS = list(GUARDS) + [
    "scripts/install-tools.sh", "scripts/build-all.sh", "scripts/policy_check.py", "scripts/check_apps.py",
    "scripts/check_netpol.py", "scripts/check-digests.sh", "scripts/check-action-shas-real.sh",
]
PLACEHOLDER_DIGEST = "sha256:" + "0" * 64
REAL_DIGEST = "sha256:" + "c" * 64


def load(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def triggers(doc):
    return doc.get("on", doc.get(True))  # PyYAML reads the key `on` as the boolean True


def all_steps(doc):
    return [step for job in doc["jobs"].values() for step in job.get("steps", [])]


def run_lines(doc):
    return [step["run"] for step in all_steps(doc) if "run" in step]


class TestWorkflowsNeverDeploy(unittest.TestCase):
    def setUp(self):
        self.files = sorted(WORKFLOWS.glob("*.yml")) if WORKFLOWS.is_dir() else []

    def test_both_workflows_exist(self):
        self.assertEqual(["scan.yml", "validate.yml"], [f.name for f in self.files])

    def test_no_forbidden_word_appears_in_any_workflow(self):
        self.assertTrue(self.files)
        for path in self.files:
            text = path.read_text(encoding="utf-8")
            for word in FORBIDDEN_IN_WORKFLOWS:
                with self.subTest(file=path.name, word=word):
                    self.assertNotIn(word, text)

    def test_every_workflow_reads_only_and_every_job_has_a_timeout_and_the_file_a_concurrency_group(self):
        self.assertTrue(self.files)
        for path in self.files:
            doc = load(path)
            with self.subTest(file=path.name):
                self.assertEqual({"contents": "read"}, doc["permissions"])
                self.assertIn("concurrency", doc)
                for name, job in doc["jobs"].items():
                    self.assertIsInstance(job.get("timeout-minutes"), int, name)
                    self.assertNotIn("permissions", job, "%s: a job must not widen the file-level read-only token" % name)

    def test_no_expression_is_pasted_into_a_shell_line(self):
        # Inputs reach a script only through env: (a pasted ${{ }} is a shell-injection hole).
        self.assertTrue(self.files)
        for path in self.files:
            for line in run_lines(load(path)):
                with self.subTest(file=path.name):
                    self.assertNotIn("${{", line)

    def test_every_action_is_pinned_by_a_full_sha_even_while_the_sha_is_still_to_be_read(self):
        self.assertTrue(self.files)
        for path in self.files:
            for step in all_steps(load(path)):
                if "uses" in step:
                    with self.subTest(file=path.name, uses=step["uses"]):
                        self.assertRegex(step["uses"], r"@[0-9a-f]{40}$")

    def test_triggers_are_the_planned_ones(self):
        validate, scan = triggers(load(WORKFLOWS / "validate.yml")), triggers(load(WORKFLOWS / "scan.yml"))
        self.assertEqual({"pull_request", "push"}, set(validate))
        self.assertEqual(["main", "image-updates"], validate["push"]["branches"])
        self.assertEqual({"schedule", "workflow_dispatch"}, set(scan))


class TestValidateRunsTheGuards(unittest.TestCase):
    def setUp(self):
        self.doc = load(WORKFLOWS / "validate.yml")
        self.commands = "\n".join(run_lines(self.doc))

    def test_every_required_command_is_run_by_a_job(self):
        for command in REQUIRED_COMMANDS:
            with self.subTest(command=command):
                self.assertIn(command, self.commands)

    def test_the_planned_jobs_exist(self):
        self.assertEqual({"validate", "commit-check", "repo-guards", "build", "policy", "digests", "images", "scan", "grafana-native"}, set(self.doc["jobs"]))

    def test_required_validation_check_rejects_any_failed_cancelled_or_skipped_job(self):
        jobs = self.doc["jobs"]
        gate = jobs["validate"]
        self.assertEqual(set(jobs) - {"validate"}, set(gate["needs"]))
        self.assertEqual("${{ always() }}", gate["if"])
        step, = gate["steps"]
        self.assertEqual("${{ toJSON(needs) }}", step["env"]["JOB_RESULTS"])
        successful = {name: {"result": "success"} for name in gate["needs"]}
        cases = [(successful, 0)]
        for name in successful:
            for outcome in ("failure", "cancelled", "skipped"):
                cases.append(({**successful, name: {"result": outcome}}, 1))
        for results, expected in cases:
            with self.subTest(results=results):
                result = subprocess.run(["bash", "-e", "-c", step["run"]], capture_output=True, text=True,
                                        env={**os.environ, "JOB_RESULTS": json.dumps(results)})
                self.assertEqual(expected, result.returncode, result.stdout + result.stderr)

    def test_grafana_job_requires_native_budget_and_scans_without_a_waiver(self):
        job = self.doc["jobs"]["grafana-native"]
        self.assertEqual("ubuntu-latest", job["runs-on"])
        self.assertNotIn("needs", job)
        commands = "\n".join(step.get("run", "") for step in job["steps"])
        for required in ("x86_64", "prepare.py amd64", "--target evidence", "--list-all-pkgs", "--ignorefile /dev/null",
                         "--scanners vuln,secret", "--severity HIGH,CRITICAL", "--exit-code 1", "check-grafana-scan.py", "check-grafana-runtime.py"):
            self.assertIn(required, commands)
        for forbidden in ("--push", "--ignore-unfixed", "continue-on-error", "--skip-db-update"):
            self.assertNotIn(forbidden, str(job))

    def test_grafana_scanner_uses_the_directory_owner_and_socket_group(self):
        steps = self.doc["jobs"]["grafana-native"]["steps"]
        scan = next(step["run"] for step in steps if step.get("name", "").startswith("Scan the exact image"))
        for required in ('--user "$(id -u):$(id -g)"', '--group-add "$(stat -c %g /var/run/docker.sock)"',
                         '--cap-drop ALL', '--security-opt no-new-privileges'):
            self.assertIn(required, scan)
        self.assertNotIn("chmod 777", scan)
        self.assertNotIn("--privileged", scan)

    def test_image_scans_cover_both_platforms_with_the_reviewed_engine(self):
        for name in ("validate.yml", "scan.yml"):
            scan = load(WORKFLOWS / name)["jobs"]["scan"]
            self.assertEqual(["linux/amd64", "linux/arm64"], scan["strategy"]["matrix"]["platform"])
            step, = scan["steps"]
            self.assertEqual("${{ matrix.platform }}", step["env"]["TRIVY_PLATFORM"])
            self.assertEqual("v0.77.0", step["with"]["version"])
            self.assertEqual("vuln,secret", step["with"]["scanners"])

    def test_native_grafana_job_tests_the_actual_published_pin(self):
        steps = self.doc["jobs"]["grafana-native"]["steps"]
        published, = [s for s in steps if s.get("name", "").startswith("Test the published Grafana")]
        self.assertNotIn("if", published)
        self.assertIn("overlays/mac/grafana/kustomization.yaml", published["run"])
        self.assertIn('docker pull --platform linux/amd64 "$published_grafana"', published["run"])
        self.assertIn('check-grafana-runtime.py "$published_grafana"', published["run"])

    def test_grafana_cache_uses_only_exact_build_inputs_and_keeps_checks_fresh(self):
        steps = self.doc["jobs"]["grafana-native"]["steps"]
        restore, = [s for s in steps if "actions/cache/restore@" in s.get("uses", "")]
        save, = [s for s in steps if "actions/cache/save@" in s.get("uses", "")]
        self.assertNotIn("restore-keys", restore["with"])
        for source in ("images/grafana/**", "scripts/cache-grafana-image.py", ".github/workflows/validate.yml"):
            self.assertIn(source, restore["with"]["key"])
        self.assertEqual(restore["with"]["path"], save["with"]["path"])
        self.assertNotIn("trivy", restore["with"]["path"])
        self.assertNotIn("runtime", restore["with"]["path"])
        self.assertIn("cacheable == 'true'", save["if"])
        for step in steps:
            if step.get("name", "").startswith(("Scan the exact", "Real Loki", "Test the published")):
                self.assertNotIn("if", step)
        cold, = [s for s in steps if s.get("name") == "Prepare pinned source and build the candidate locally"]
        warm, = [s for s in steps if s.get("name") == "Load the matching cached image and inventories"]
        self.assertIn("cache-hit != 'true'", cold["if"])
        self.assertIn("cache-hit == 'true'", warm["if"])
        self.assertGreater(steps.index(save), steps.index(next(s for s in steps if s.get("name", "").startswith("Test the published"))))

    def test_grafana_cache_rejects_invalid_budget_and_changed_inventory(self):
        result = subprocess.run(["python3", str(ROOT / "scripts/cache-grafana-image.py"), "--self-test"], capture_output=True, text=True)
        self.assertEqual(0, result.returncode, result.stdout + result.stderr)

    def test_each_guard_the_workflow_runs_fails_on_its_bad_fixture(self):
        # The workflow would be green on anything if a guard could not fail, so prove each one can.
        for script, fixture in GUARDS.items():
            with self.subTest(script=script):
                result = subprocess.run(["bash", str(ROOT / script), str(fixture)], capture_output=True, text=True, cwd=ROOT)
                self.assertEqual(1, result.returncode, result.stdout + result.stderr)

    def test_the_policy_checker_the_workflow_runs_fails_on_a_bad_fixture(self):
        bad = FIXTURES / "policy" / "bad-app-prune.yaml"
        result = subprocess.run(["python3", str(ROOT / "scripts" / "policy_check.py"), str(bad)], capture_output=True, text=True)
        self.assertEqual(1, result.returncode, result.stdout)

    def test_the_digest_check_on_a_stale_proposal_is_only_for_the_image_updates_branch(self):
        text = (WORKFLOWS / "validate.yml").read_text(encoding="utf-8")
        self.assertRegex(text, r"EQUALS_RELEASE")
        self.assertIn("image-updates", text)

    def test_the_trivy_step_fails_the_job_on_high_or_critical(self):
        for name in ("validate.yml", "scan.yml"):
            steps = [s for s in all_steps(load(WORKFLOWS / name)) if "trivy-action" in s.get("uses", "")]
            with self.subTest(file=name):
                self.assertEqual(1, len(steps))
                self.assertEqual("1", str(steps[0]["with"]["exit-code"]))
                self.assertEqual("HIGH,CRITICAL", steps[0]["with"]["severity"])
                self.assertIn("matrix.image", steps[0]["with"]["image-ref"])


class TestListImages(unittest.TestCase):
    def setUp(self):
        self.work = Path(tempfile.mkdtemp(prefix="list images "))
        self.addCleanup(shutil.rmtree, self.work, True)
        for component, digest in (("a", PLACEHOLDER_DIGEST), ("b", REAL_DIGEST), ("c", REAL_DIGEST)):
            folder = self.work / "overlays" / "mac" / component
            folder.mkdir(parents=True)
            image = "ghcr.io/example/b" if component != "a" else "ghcr.io/example/a"
            (folder / "kustomization.yaml").write_text(
                "images:\n  - name: %s\n    digest: %s\n" % (image, digest), encoding="utf-8", newline="\n")

    def list_images(self, *flags):
        return subprocess.run(["bash", str(ROOT / "scripts" / "list-images.sh"), *flags, str(self.work)], capture_output=True, text=True)

    def test_placeholders_are_skipped_and_the_same_image_is_listed_once(self):
        result = self.list_images()
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(["ghcr.io/example/b@" + REAL_DIGEST], result.stdout.split())

    def test_json_output_is_a_list_a_matrix_can_read(self):
        result = self.list_images("--json")
        self.assertEqual(["ghcr.io/example/b@" + REAL_DIGEST], json.loads(result.stdout))

    def write_overlay(self, component, text):
        folder = self.work / "overlays" / "mac" / component
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "kustomization.yaml").write_text(text, encoding="utf-8", newline="\n")

    def test_an_entry_with_a_new_tag_between_name_and_digest_is_still_listed(self):
        self.write_overlay("d", "images:\n  - name: ghcr.io/example/d\n    newTag: v1\n    digest: %s\n" % REAL_DIGEST)
        self.assertIn("ghcr.io/example/d@" + REAL_DIGEST, self.list_images().stdout.split())

    def test_an_images_entry_without_a_digest_is_an_error_not_a_dropped_line(self):
        self.write_overlay("d", "images:\n  - name: ghcr.io/example/d\n    newTag: v1\n")
        result = self.list_images()
        self.assertEqual(1, result.returncode)
        self.assertIn("ghcr.io/example/d", result.stderr)

    def test_overlays_with_no_images_entry_at_all_are_an_error_not_an_empty_list(self):
        shutil.rmtree(self.work / "overlays")
        self.write_overlay("d", "resources: []\n")
        self.assertEqual(1, self.list_images("--json").returncode)

    def test_no_overlay_folder_is_an_error_not_an_empty_list(self):
        shutil.rmtree(self.work / "overlays")
        self.assertEqual(2, self.list_images().returncode)

    def write_probe(self, text):
        promotion = self.work / "promotion"
        promotion.mkdir(exist_ok=True)
        (promotion / "probe-image.txt").write_text(text, encoding="utf-8")
        (promotion / "third-party-images.txt").write_text("docker.io/example/probe\n", encoding="utf-8")

    def test_the_recorded_probe_is_in_both_scan_output_formats(self):
        probe = "docker.io/example/probe@" + REAL_DIGEST
        self.write_probe(probe + "\n")
        self.assertIn(probe, self.list_images().stdout.split())
        self.assertIn(probe, json.loads(self.list_images("--json").stdout))

    def test_the_probe_cannot_be_unpinned_a_placeholder_or_outside_the_allow_list(self):
        for pin in ("docker.io/example/probe:latest", "docker.io/example/probe@" + PLACEHOLDER_DIGEST,
                    "docker.io/other/probe@" + REAL_DIGEST, "", "docker.io/example/probe@sha256:bad"):
            with self.subTest(pin=pin):
                self.write_probe(pin + "\n")
                self.assertEqual(1, self.list_images().returncode)

    def test_multiple_probe_pins_cannot_silently_drop_an_image_from_scanning(self):
        self.write_probe(("docker.io/example/probe@" + REAL_DIGEST + "\n") * 2)
        self.assertEqual(1, self.list_images().returncode)


class TestScanJobsNeverSkipSilently(unittest.TestCase):
    def test_an_empty_image_list_fails_the_images_job_and_no_scan_job_is_skipped(self):
        for name in ("validate.yml", "scan.yml"):
            doc = load(WORKFLOWS / name)
            with self.subTest(file=name):
                self.assertNotIn("if", doc["jobs"]["scan"])
                text = "\n".join(run_lines({"jobs": {"images": doc["jobs"]["images"]}}))
                self.assertIn("list-images.sh", text)
                self.assertIn("[]", text)  # the step compares the list with [] and fails

    def test_the_repo_guards_job_runs_the_real_sha_gate(self):
        doc = load(WORKFLOWS / "validate.yml")
        self.assertIn("scripts/check-action-shas-real.sh", "\n".join(run_lines({"jobs": {"g": doc["jobs"]["repo-guards"]}})))


class TestPinnedActionGate(unittest.TestCase):
    def check(self, sha):
        work = Path(tempfile.mkdtemp(prefix="action pins "))
        self.addCleanup(shutil.rmtree, work, True)
        (work / ".github" / "workflows").mkdir(parents=True)
        (work / ".github" / "workflows" / "x.yml").write_text("      - uses: actions/checkout@%s # v\n" % sha, encoding="utf-8", newline="\n")
        return subprocess.run(["bash", str(ROOT / "scripts" / "check-action-shas-real.sh"), str(work)], capture_output=True, text=True).returncode

    def test_the_gate_fails_while_a_pin_is_the_all_zero_placeholder(self):
        self.assertEqual(1, self.check(ZERO_SHA))

    def test_the_gate_passes_for_a_real_looking_sha(self):
        self.assertEqual(0, self.check("a1" * 20))


class TestOtherFiles(unittest.TestCase):
    def test_dependabot_watches_github_actions_weekly(self):
        doc = load(ROOT / ".github" / "dependabot.yml")
        self.assertEqual(2, doc["version"])
        ecosystems = {u["package-ecosystem"]: u for u in doc["updates"]}
        self.assertEqual({"github-actions"}, set(ecosystems))
        self.assertEqual("weekly", ecosystems["github-actions"]["schedule"]["interval"])

    def test_pull_request_template_asks_for_the_review_points(self):
        text = (ROOT / ".github" / "pull_request_template.md").read_text(encoding="utf-8").lower()
        for word in ("digest", "allow-list", "secret", "scan"):
            self.assertIn(word, text)

    def test_unrun_scan_rows_cannot_claim_a_pass(self):
        text = (ROOT / "evidence" / "scan-results.md").read_text(encoding="utf-8")
        self.assertIn("pending scan", text)
        for line in text.splitlines():
            if line.startswith("|") and "TBD" in line:
                self.assertNotRegex(line.lower(), r"\bpass(?:ed)?\b")


if __name__ == "__main__":
    unittest.main()
