"""Component tests on the RAW base/<component> YAML (plan section 11, steps 8 to 18). No kustomize needed.
Run from the repo root: python3 -m unittest tests.test_components
"""
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "base"
FLOWS = yaml.safe_load((ROOT / "tests" / "flows.yaml").read_text(encoding="utf-8"))
PART_OF = "app.kubernetes.io/part-of"
NAME = "app.kubernetes.io/name"
SYNC_OPTIONS = "argocd.argoproj.io/sync-options"


def manifests(component):
    """Every Kubernetes document in base/<component>/*.yaml (empty list when the folder is missing)."""
    folder = BASE / component
    found = []
    for path in sorted(folder.glob("*.yaml")) if folder.is_dir() else []:
        found += [d for d in yaml.safe_load_all(path.read_text(encoding="utf-8")) if d]
    return found


def of_kind(component, kind):
    return [d for d in manifests(component) if d.get("kind") == kind]


def only(component, kind):
    found = of_kind(component, kind)
    if len(found) != 1:
        raise AssertionError("base/%s must hold exactly one %s, found %d" % (component, kind, len(found)))
    return found[0]


def pod_spec(deployment):
    return deployment["spec"]["template"]["spec"]


class TestReleasedImageUsers(unittest.TestCase):
    def test_workload_users_match_released_runtime_images(self):
        # Verified on both image architectures; a pod override must not replace the image's tested runtime user.
        for component, uid in (("game-api", 1654), ("session-store", 1654), ("hint", 1654),
                               ("model", 1000), ("collector", 10001), ("harbour", 10001)):
            with self.subTest(component=component):
                pod = pod_spec(only(component, "Deployment"))
                context = pod["securityContext"]
                self.assertEqual(uid, context["runAsUser"])
                self.assertEqual(uid, context["runAsGroup"])
                if component in ("session-store", "harbour"):
                    self.assertEqual(uid, context["fsGroup"])
                for container in pod.get("initContainers", []) + pod["containers"]:
                    if container["name"] in (component, "migrate"):
                        self.assertEqual(uid, container.get("securityContext", {}).get("runAsUser", uid))
                        self.assertEqual(uid, container.get("securityContext", {}).get("runAsGroup", uid))


class TestLoki(unittest.TestCase):
    def setUp(self):
        self.deployment = only("loki", "Deployment")
        self.pod = pod_spec(self.deployment)
        self.container = self.pod["containers"][0]

    def test_single_replica_that_stops_before_it_starts(self):
        # Recreate: two Lokis must never write the same PVC (GQ8 = B).
        self.assertEqual(1, self.deployment["spec"]["replicas"])
        self.assertEqual("Recreate", self.deployment["spec"]["strategy"]["type"])

    def test_pod_is_labelled_for_the_network_policies(self):
        labels = self.deployment["spec"]["template"]["metadata"]["labels"]
        self.assertEqual("loki", labels[NAME])
        self.assertEqual("golden-fleece", labels[PART_OF])

    def test_data_lives_on_a_pvc_not_an_emptydir(self):
        data = [v for v in self.pod["volumes"] if v["name"] == "data"]
        self.assertEqual(1, len(data))
        self.assertEqual("loki-data", data[0]["persistentVolumeClaim"]["claimName"])
        self.assertNotIn("emptyDir", data[0])

    def test_pvc_is_one_gi_and_never_pruned_or_deleted_by_argo(self):
        pvc = only("loki", "PersistentVolumeClaim")
        self.assertEqual("loki-data", pvc["metadata"]["name"])
        self.assertEqual("1Gi", pvc["spec"]["resources"]["requests"]["storage"])
        self.assertEqual(["ReadWriteOnce"], pvc["spec"]["accessModes"])
        self.assertEqual("Prune=false,Delete=false", pvc["metadata"]["annotations"][SYNC_OPTIONS])

    def test_volume_is_writable_by_the_non_root_user(self):
        self.assertTrue(self.pod["securityContext"].get("fsGroup"))

    def test_limits_match_the_memory_budget(self):
        resources = self.container["resources"]
        self.assertEqual({"cpu": "50m", "memory": "128Mi"}, resources["requests"])
        self.assertEqual({"cpu": "500m", "memory": "256Mi"}, resources["limits"])

    def test_probes_use_ready_on_3100(self):
        for probe in ("startupProbe", "readinessProbe", "livenessProbe"):
            with self.subTest(probe=probe):
                http = self.container[probe]["httpGet"]
                self.assertEqual(("/ready", 3100), (http["path"], http["port"]))

    def test_image_is_pinned_by_digest_form(self):
        self.assertRegex(self.container["image"], r"@sha256:[0-9a-f]{64}$")

    def test_service_is_cluster_ip_on_3100(self):
        service = only("loki", "Service")
        self.assertEqual("ClusterIP", service["spec"].get("type", "ClusterIP"))
        self.assertEqual("loki", service["metadata"]["name"])
        self.assertEqual("loki", service["spec"]["selector"][NAME])
        self.assertEqual([3100], [p["port"] for p in service["spec"]["ports"]])

    def test_config_comes_from_a_generated_config_map(self):
        kustomization = yaml.safe_load((BASE / "loki" / "kustomization.yaml").read_text(encoding="utf-8"))
        generator = kustomization["configMapGenerator"][0]
        self.assertEqual("loki-config", generator["name"])
        config_volume = [v for v in self.pod["volumes"] if v["name"] == "config"][0]
        self.assertEqual("loki-config", config_volume["configMap"]["name"])

    def test_loki_config_is_single_tenant_on_3100_with_short_retention(self):
        kustomization = yaml.safe_load((BASE / "loki" / "kustomization.yaml").read_text(encoding="utf-8"))
        file_entry = kustomization["configMapGenerator"][0]["files"][0]
        self.assertTrue(file_entry.startswith("loki.yaml="))
        config = yaml.safe_load((BASE / "loki" / file_entry.split("=", 1)[1]).read_text(encoding="utf-8"))
        self.assertIs(False, config["auth_enabled"])
        self.assertEqual(3100, config["server"]["http_listen_port"])
        self.assertTrue(re.fullmatch(r"\d+h", config["limits_config"]["retention_period"]))
        # Step 20b: 7 days, so the criterion-5 evidence is still there at a later demo; the 1 Gi volume covers it.
        self.assertEqual("168h", config["limits_config"]["retention_period"])
        self.assertEqual("/loki", config["common"]["path_prefix"])


class TestGrafana(unittest.TestCase):
    def setUp(self):
        self.deployment = only("grafana", "Deployment")
        self.pod = pod_spec(self.deployment)
        self.container = self.pod["containers"][0]
        self.env = {e["name"]: e.get("value") for e in self.container["env"]}

    def test_anonymous_viewer_and_no_login_form(self):
        # GQ9 = A: no admin password to keep; dashboards only.
        self.assertEqual("true", self.env["GF_AUTH_ANONYMOUS_ENABLED"])
        self.assertEqual("Viewer", self.env["GF_AUTH_ANONYMOUS_ORG_ROLE"])
        self.assertEqual("true", self.env["GF_AUTH_DISABLE_LOGIN_FORM"])

    def test_password_auth_and_initial_admin_creation_are_disabled(self):
        self.assertEqual("false", self.env.get("GF_AUTH_BASIC_ENABLED"))
        self.assertEqual("true", self.env.get("GF_SECURITY_DISABLE_INITIAL_ADMIN_CREATION"))

    def test_pod_is_labelled_for_the_network_policies_and_has_one_replica(self):
        self.assertEqual(1, self.deployment["spec"]["replicas"])
        self.assertEqual("grafana", self.deployment["spec"]["template"]["metadata"]["labels"][NAME])

    def test_limits_match_the_memory_budget(self):
        resources = self.container["resources"]
        self.assertEqual({"cpu": "50m", "memory": "96Mi"}, resources["requests"])
        self.assertEqual({"cpu": "500m", "memory": "256Mi"}, resources["limits"])

    def test_probe_is_api_health_on_3000(self):
        for probe in ("startupProbe", "readinessProbe", "livenessProbe"):
            with self.subTest(probe=probe):
                http = self.container[probe]["httpGet"]
                self.assertEqual(("/api/health", 3000), (http["path"], http["port"]))

    def test_provisioning_volumes_are_read_only_config_maps(self):
        mounts = {m["name"]: m for m in self.container["volumeMounts"]}
        for name in ("datasources", "dashboard-provider", "dashboards"):
            with self.subTest(volume=name):
                self.assertIs(True, mounts[name]["readOnly"])
        self.assertEqual("/var/lib/grafana/dashboards", mounts["dashboards"]["mountPath"])  # the supplied provider path

    def test_service_is_cluster_ip_on_3000(self):
        service = only("grafana", "Service")
        self.assertEqual("ClusterIP", service["spec"].get("type", "ClusterIP"))
        self.assertEqual([3000], [p["port"] for p in service["spec"]["ports"]])


class TestCollector(unittest.TestCase):
    def setUp(self):
        self.deployment = only("collector", "Deployment")
        self.pod = pod_spec(self.deployment)
        self.container = self.pod["containers"][0]

    def test_pod_is_labelled_for_the_network_policies_and_has_one_replica(self):
        self.assertEqual(1, self.deployment["spec"]["replicas"])
        self.assertEqual("collector", self.deployment["spec"]["template"]["metadata"]["labels"][NAME])

    def test_probes_use_healthz_on_4319(self):
        for probe in ("startupProbe", "readinessProbe", "livenessProbe"):
            with self.subTest(probe=probe):
                http = self.container[probe]["httpGet"]
                self.assertEqual(("/healthz", 4319), (http["path"], http["port"]))

    def test_command_is_set_because_args_would_replace_the_image_cmd(self):
        # The collector image sets CMD and no ENTRYPOINT, so `args` alone replaces CMD and the container would try to
        # exec "--port". The command must name the program.
        self.assertEqual(["python", "collector.py"], self.container.get("command"))

    def test_args_point_the_collector_at_the_cluster_loki_and_its_port(self):
        # The supplied flags are --port, --out and --loki (collector.py). Without --loki it is a local mock, which is
        # not Grafana evidence, so the Loki URL is the one thing this test must see.
        args = self.container["args"]
        self.assertEqual("http://loki.gf-observability.svc.cluster.local:3100", args[args.index("--loki") + 1])
        self.assertEqual("4319", args[args.index("--port") + 1])

    def test_spans_file_is_written_under_the_tmp_volume(self):
        args = self.container["args"]
        out = args[args.index("--out") + 1]
        mounts = {m["mountPath"] for m in self.container["volumeMounts"]}
        self.assertTrue(out.startswith("/tmp/") and "/tmp" in mounts, "read-only root: the file must go to the /tmp emptyDir")

    def test_limits_match_the_memory_budget(self):
        resources = self.container["resources"]
        self.assertEqual({"cpu": "10m", "memory": "24Mi"}, resources["requests"])
        self.assertEqual({"cpu": "100m", "memory": "64Mi"}, resources["limits"])

    def test_image_is_pinned_by_digest_form_and_is_the_services_collector(self):
        self.assertRegex(self.container["image"], r"golden-fleece-quest-services/collector@sha256:[0-9a-f]{64}$")

    def test_listens_on_all_interfaces_inside_the_pod(self):
        # Backend step 11b (O19): the collector binds 127.0.0.1 unless LISTEN_HOST says otherwise, and a Service
        # cannot reach a loopback-only pod.
        self.assertIn({"name": "LISTEN_HOST", "value": "0.0.0.0"}, self.container["env"])

    def test_service_is_cluster_ip_on_4319(self):
        service = only("collector", "Service")
        self.assertEqual("ClusterIP", service["spec"].get("type", "ClusterIP"))
        self.assertEqual("collector", service["spec"]["selector"][NAME])
        self.assertEqual([4319], [p["port"] for p in service["spec"]["ports"]])


class TestModel(unittest.TestCase):
    def setUp(self):
        self.deployment = only("model", "Deployment")
        self.pod = pod_spec(self.deployment)
        self.container = self.pod["containers"][0]
        kustomization = yaml.safe_load((BASE / "model" / "kustomization.yaml").read_text(encoding="utf-8"))
        generator = kustomization["configMapGenerator"][0]
        self.generator_name = generator["name"]
        self.settings = dict(item.split("=", 1) for item in generator["literals"])

    def _env_entry(self, name):
        return [e for e in self.container["env"] if e["name"] == name][0]

    def test_pod_is_labelled_for_the_network_policies_and_has_one_replica(self):
        self.assertEqual(1, self.deployment["spec"]["replicas"])
        self.assertEqual("model", self.deployment["spec"]["template"]["metadata"]["labels"][NAME])

    def test_hint_mode_and_deadline_come_from_the_generated_config_map(self):
        # GQ5 = A: the mode is switched by a small Git PR that edits one literal, so it must not be set inline.
        for name in ("HINT_MODE", "HINT_DEADLINE_MS"):
            with self.subTest(env=name):
                reference = self._env_entry(name)["valueFrom"]["configMapKeyRef"]
                self.assertEqual(self.generator_name, reference["name"])
                self.assertEqual(name, reference["key"])
                self.assertIn(name, self.settings)

    def test_the_mode_is_one_the_supplied_server_accepts_and_the_deadline_is_400(self):
        self.assertIn(self.settings["HINT_MODE"], ("success", "validation", "timeout"))
        self.assertEqual("400", self.settings["HINT_DEADLINE_MS"])  # the gateway read timeout (300 ms) sits below it

    def test_listens_on_all_interfaces_inside_the_pod(self):
        # Backend step 11b (O19): without LISTEN_HOST the model binds 127.0.0.1 and the gateway cannot reach it.
        self.assertEqual("0.0.0.0", self._env_entry("LISTEN_HOST")["value"])

    def test_port_is_5056(self):
        self.assertEqual("5056", self._env_entry("HINT_PORT")["value"])
        self.assertEqual([5056], [p["containerPort"] for p in self.container["ports"]])

    def test_probes_use_healthz_on_5056(self):
        for probe in ("startupProbe", "readinessProbe", "livenessProbe"):
            with self.subTest(probe=probe):
                http = self.container[probe]["httpGet"]
                self.assertEqual(("/healthz", 5056), (http["path"], http["port"]))

    def test_limits_match_the_memory_budget(self):
        resources = self.container["resources"]
        self.assertEqual({"cpu": "20m", "memory": "40Mi"}, resources["requests"])
        self.assertEqual({"cpu": "200m", "memory": "96Mi"}, resources["limits"])

    def test_image_is_pinned_by_digest_form_and_is_the_services_model(self):
        self.assertRegex(self.container["image"], r"golden-fleece-quest-services/model@sha256:[0-9a-f]{64}$")

    def test_service_is_cluster_ip_on_5056(self):
        service = only("model", "Service")
        self.assertEqual("ClusterIP", service["spec"].get("type", "ClusterIP"))
        self.assertEqual("model", service["spec"]["selector"][NAME])
        self.assertEqual([5056], [p["port"] for p in service["spec"]["ports"]])


class TestEgressGateway(unittest.TestCase):
    def setUp(self):
        self.deployment = only("egress-gateway", "Deployment")
        self.pod = pod_spec(self.deployment)
        self.containers = {c["name"]: c for c in self.pod["containers"]}

    def test_pod_is_labelled_for_the_network_policies_and_has_one_replica(self):
        self.assertEqual(1, self.deployment["spec"]["replicas"])
        self.assertEqual("egress-gateway", self.deployment["spec"]["template"]["metadata"]["labels"][NAME])

    def test_two_containers_the_gateway_and_the_log_shipper(self):
        self.assertEqual({"egress-gateway", "log-shipper"}, set(self.containers))

    def test_gateway_listens_on_8080_and_answers_healthz_itself(self):
        gateway = self.containers["egress-gateway"]
        self.assertEqual([8080], [p["containerPort"] for p in gateway["ports"]])
        for probe in ("startupProbe", "readinessProbe", "livenessProbe"):
            with self.subTest(probe=probe):
                http = gateway[probe]["httpGet"]
                self.assertEqual(("/healthz", 8080), (http["path"], http["port"]))

    def test_shipper_probes_never_depend_on_loki(self):
        # ADR 0009: a Loki outage must not make the pod NotReady, so no probe uses the output-sensitive health path.
        for probe in ("startupProbe", "readinessProbe", "livenessProbe"):
            with self.subTest(probe=probe):
                self.assertEqual("/api/v1/uptime", self.containers["log-shipper"][probe]["httpGet"]["path"])

    def test_shipper_mounts_the_log_volume_read_only_and_the_gateway_writes_it(self):
        shipper = [m for m in self.containers["log-shipper"]["volumeMounts"] if m["name"] == "logs"][0]
        gateway = [m for m in self.containers["egress-gateway"]["volumeMounts"] if m["name"] == "logs"][0]
        self.assertIs(True, shipper["readOnly"])
        self.assertNotIn("readOnly", gateway)

    def test_access_log_key_is_requestId_like_the_services_and_harbour(self):
        # Step 20b, ADR 0009: one key name for the request id in every log; the dashboards search the id as text.
        text = (BASE / "egress-gateway" / "nginx.conf").read_text(encoding="utf-8")
        log_format = [line for line in text.splitlines() if "log_format" in line][0]
        self.assertIn('"requestId":"$trace_id"', log_format)
        self.assertNotIn("request_id", log_format)

    def test_limits_match_the_memory_budget(self):
        for name in ("egress-gateway", "log-shipper"):
            with self.subTest(container=name):
                resources = self.containers[name]["resources"]
                self.assertEqual({"cpu": "10m", "memory": "16Mi"}, resources["requests"])
                self.assertEqual({"cpu": "150m", "memory": "48Mi"}, resources["limits"])

    def test_images_are_pinned_by_digest_form(self):
        for name, container in self.containers.items():
            with self.subTest(container=name):
                self.assertRegex(container["image"], r"@sha256:[0-9a-f]{64}$")

    def test_configs_come_from_generated_config_maps(self):
        kustomization = yaml.safe_load((BASE / "egress-gateway" / "kustomization.yaml").read_text(encoding="utf-8"))
        generated = {g["name"] for g in kustomization["configMapGenerator"]}
        used = {v["configMap"]["name"] for v in self.pod["volumes"] if "configMap" in v}
        self.assertEqual(generated, used)

    def test_service_is_cluster_ip_on_8080(self):
        service = only("egress-gateway", "Service")
        self.assertEqual("ClusterIP", service["spec"].get("type", "ClusterIP"))
        self.assertEqual("egress-gateway", service["spec"]["selector"][NAME])
        self.assertEqual([8080], [p["port"] for p in service["spec"]["ports"]])


class TestSessionStore(unittest.TestCase):
    """Step 13: the only pod that owns the SQLite file (acceptance criterion 3 depends on it)."""

    def setUp(self):
        self.deployment = only("session-store", "Deployment")
        self.pod = pod_spec(self.deployment)
        self.container = self.pod["containers"][0]
        self.init = self.pod["initContainers"][0] if self.pod.get("initContainers") else {}

    def _env(self, container, name):
        return [e for e in container.get("env") or [] if e["name"] == name]

    def test_one_replica_that_stops_before_the_next_starts(self):
        # Recreate: two pods must never open the same SQLite file on the volume.
        self.assertEqual(1, self.deployment["spec"]["replicas"])
        self.assertEqual("Recreate", self.deployment["spec"]["strategy"]["type"])

    def test_pod_is_labelled_for_the_network_policies(self):
        labels = self.deployment["spec"]["template"]["metadata"]["labels"]
        self.assertEqual("session-store", labels[NAME])
        self.assertEqual("golden-fleece", labels[PART_OF])

    def test_pvc_is_one_gi_and_never_pruned_or_deleted_by_argo(self):
        pvc = only("session-store", "PersistentVolumeClaim")
        self.assertEqual("session-data", pvc["metadata"]["name"])
        self.assertEqual("1Gi", pvc["spec"]["resources"]["requests"]["storage"])
        self.assertEqual(["ReadWriteOnce"], pvc["spec"]["accessModes"])
        self.assertEqual("Prune=false,Delete=false", pvc["metadata"]["annotations"][SYNC_OPTIONS])

    def test_data_volume_is_the_pvc_and_is_mounted_at_data_in_both_containers(self):
        data = [v for v in self.pod["volumes"] if v["name"] == "data"]
        self.assertEqual(1, len(data))
        self.assertEqual("session-data", data[0]["persistentVolumeClaim"]["claimName"])
        for container in (self.container, self.init):
            mounts = {m["name"]: m["mountPath"] for m in container.get("volumeMounts") or []}
            self.assertEqual("/data", mounts.get("data"), "%s does not mount the data volume at /data" % container.get("name"))

    def test_volume_is_writable_by_the_non_root_user(self):
        self.assertTrue(self.pod["securityContext"].get("fsGroup"))

    def test_migrate_init_container_runs_the_same_image_with_migrate_flag(self):
        self.assertEqual("migrate", self.init.get("name"))
        self.assertEqual(["--migrate"], self.init.get("args"))
        self.assertEqual(self.container["image"], self.init.get("image"))
        self.assertEqual(self._env(self.container, "GAME_DB"), self._env(self.init, "GAME_DB"))

    def test_database_path_is_on_the_volume(self):
        self.assertEqual("/data/game.db", self._env(self.container, "GAME_DB")[0]["value"])

    def test_training_failures_switch_is_not_in_base_the_mac_overlay_sets_it(self):
        # GQ6 = A: on for the project, but set in overlays/mac (step 17), so base stays safe by default.
        self.assertEqual([], self._env(self.container, "TRAINING_FAILURES"))

    def test_readiness_uses_health_and_liveness_only_checks_the_port(self):
        # Step 20b: /health reads the database, so a transient SQLite error must only make the pod Not Ready.
        # Liveness is a plain TCP check on the service port: it restarts the pod only when the process is gone.
        for probe in ("startupProbe", "readinessProbe"):
            with self.subTest(probe=probe):
                http = self.container[probe]["httpGet"]
                self.assertEqual(("/health", 8080), (http["path"], http["port"]))
        liveness = self.container["livenessProbe"]
        self.assertEqual({"port": 8080}, liveness["tcpSocket"])
        self.assertNotIn("httpGet", liveness)

    def test_limits_match_the_memory_budget_and_the_init_container_uses_the_same(self):
        for container in (self.container, self.init):
            resources = container.get("resources")
            self.assertEqual({"cpu": "50m", "memory": "96Mi"}, resources["requests"])
            self.assertEqual({"cpu": "500m", "memory": "192Mi"}, resources["limits"])

    def test_image_is_pinned_by_digest_form_and_is_the_services_session_store(self):
        self.assertRegex(self.container["image"], r"golden-fleece-quest-services/session-store@sha256:[0-9a-f]{64}$")

    def test_service_is_cluster_ip_on_8080(self):
        service = only("session-store", "Service")
        self.assertEqual("ClusterIP", service["spec"].get("type", "ClusterIP"))
        self.assertEqual("session-store", service["spec"]["selector"][NAME])
        self.assertEqual([8080], [p["port"] for p in service["spec"]["ports"]])


class TestHint(unittest.TestCase):
    """Step 14: the hint adapter. It may reach the simulated model only through the egress gateway."""

    def setUp(self):
        self.deployment = only("hint", "Deployment")
        self.pod = pod_spec(self.deployment)
        self.container = self.pod["containers"][0]
        self.env = {e["name"]: e.get("value") for e in self.container.get("env") or []}

    def test_pod_is_labelled_for_the_network_policies_and_has_one_replica(self):
        self.assertEqual(1, self.deployment["spec"]["replicas"])
        self.assertEqual("hint", self.deployment["spec"]["template"]["metadata"]["labels"][NAME])

    def test_model_url_names_the_egress_gateway_service_and_never_the_model(self):
        url = self.env["MODEL_URL"]
        self.assertEqual("http://egress-gateway.gf-egress.svc.cluster.local:8080", url)
        self.assertNotIn("model", url.replace("egress-gateway", ""))
        self.assertNotIn("5056", url)

    def test_it_does_not_know_the_session_store(self):
        # Design choice Q5: game-api sends the state, so hint has no store address (and policy D1 refuses it anyway).
        self.assertFalse([k for k in self.env if "SESSION_STORE" in k or "GAME_DB" in k])
        self.assertEqual([], [v for v in self.pod.get("volumes") or [] if "persistentVolumeClaim" in v])

    def test_port_and_probes_use_health_on_8080(self):
        self.assertEqual([8080], [p["containerPort"] for p in self.container["ports"]])
        for probe in ("startupProbe", "readinessProbe", "livenessProbe"):
            with self.subTest(probe=probe):
                http = self.container[probe]["httpGet"]
                self.assertEqual(("/health", 8080), (http["path"], http["port"]))

    def test_limits_match_the_memory_budget(self):
        resources = self.container["resources"]
        self.assertEqual({"cpu": "50m", "memory": "80Mi"}, resources["requests"])
        self.assertEqual({"cpu": "500m", "memory": "160Mi"}, resources["limits"])

    def test_image_is_pinned_by_digest_form_and_is_the_services_hint(self):
        self.assertRegex(self.container["image"], r"golden-fleece-quest-services/hint@sha256:[0-9a-f]{64}$")

    def test_service_is_cluster_ip_on_8080(self):
        service = only("hint", "Service")
        self.assertEqual("ClusterIP", service["spec"].get("type", "ClusterIP"))
        self.assertEqual("hint", service["spec"]["selector"][NAME])
        self.assertEqual([8080], [p["port"] for p in service["spec"]["ports"]])


class TestGameApi(unittest.TestCase):
    """Step 15: game-api. Env names come from the services plan 3.1; the release label is NOT set here (GQ7 = A)."""

    def setUp(self):
        self.deployment = only("game-api", "Deployment")
        self.pod = pod_spec(self.deployment)
        self.container = self.pod["containers"][0]
        self.env = {e["name"]: e.get("value") for e in self.container.get("env") or []}

    def test_pod_is_labelled_for_the_network_policies_and_has_one_replica(self):
        self.assertEqual(1, self.deployment["spec"]["replicas"])
        self.assertEqual("game-api", self.deployment["spec"]["template"]["metadata"]["labels"][NAME])

    def test_env_names_match_the_services_plan_and_point_at_cluster_services(self):
        self.assertEqual("http://session-store.gf-backend.svc.cluster.local:8080", self.env["SESSION_STORE_URL"])
        self.assertEqual("http://hint.gf-backend.svc.cluster.local:8080", self.env["HINT_URL"])
        # the full path, because the supplied telemetry code posts to this URL as it is
        self.assertEqual("http://collector.gf-observability.svc.cluster.local:4319/v1/action-spans", self.env["COLLECTOR_URL"])
        self.assertEqual("p5-team-a", self.env["LAB_SESSION"])  # the same value as the other senders
        for name in ("LAB_ENV", "ASPNETCORE_URLS"):
            self.assertIn(name, self.env)
        self.assertNotIn("TRAINING_FAILURES", self.env)  # GQ6: set by overlays/mac (step 17)

    def test_release_label_is_absent_because_the_image_carries_it(self):
        # GQ7 = A: the label is baked into the image, so the digest and the X-Lab-Release header cannot disagree.
        self.assertNotIn("RELEASE_LABEL", self.env)

    def test_it_keeps_no_database_of_its_own(self):
        # Sessions live in session-store; the game-api must not get GAME_DB or a volume that holds data.
        self.assertNotIn("GAME_DB", self.env)
        self.assertEqual([], [v for v in self.pod.get("volumes") or [] if "persistentVolumeClaim" in v])

    def test_dotnet_is_tuned_for_the_memory_budget(self):
        self.assertEqual("0", self.env["DOTNET_gcServer"])
        self.assertEqual("1", self.env["DOTNET_PROCESSOR_COUNT"])
        self.assertIn("DOTNET_GCHeapHardLimit", self.env)

    def test_probes_readiness_on_health_liveness_on_healthz_startup_30_by_5(self):
        self.assertEqual(("/health", 8080), (self.container["readinessProbe"]["httpGet"]["path"], self.container["readinessProbe"]["httpGet"]["port"]))
        self.assertEqual(("/healthz", 8080), (self.container["livenessProbe"]["httpGet"]["path"], self.container["livenessProbe"]["httpGet"]["port"]))
        startup = self.container["startupProbe"]
        self.assertEqual(("/health", 30, 5), (startup["httpGet"]["path"], startup["failureThreshold"], startup["periodSeconds"]))

    def test_limits_match_the_memory_budget(self):
        resources = self.container["resources"]
        self.assertEqual({"cpu": "50m", "memory": "96Mi"}, resources["requests"])
        self.assertEqual({"cpu": "500m", "memory": "192Mi"}, resources["limits"])

    def test_image_is_pinned_by_digest_form_and_is_the_services_game_api(self):
        self.assertRegex(self.container["image"], r"golden-fleece-quest-services/game-api@sha256:[0-9a-f]{64}$")

    def test_service_is_cluster_ip_on_8080(self):
        service = only("game-api", "Service")
        self.assertEqual("ClusterIP", service["spec"].get("type", "ClusterIP"))
        self.assertEqual("game-api", service["spec"]["selector"][NAME])
        self.assertEqual([8080], [p["port"] for p in service["spec"]["ports"]])


class TestHarbour(unittest.TestCase):
    """Step 16: the NGINX edge. TLS comes from a Secret that is only NAMED here, never contained."""

    def setUp(self):
        self.deployment = only("harbour", "Deployment")
        self.pod = pod_spec(self.deployment)
        self.containers = {c["name"]: c for c in self.pod["containers"]}
        self.edge = self.containers["harbour"]

    def test_pod_has_the_edge_and_the_log_shipper(self):
        self.assertEqual({"harbour", "log-shipper"}, set(self.containers))
        self.assertEqual("harbour", self.deployment["spec"]["template"]["metadata"]["labels"][NAME])

    def test_tls_volume_is_the_secret_by_name_and_mounted_read_only(self):
        volume = [v for v in self.pod["volumes"] if v["name"] == "tls"][0]
        self.assertEqual("harbour-tls", volume["secret"]["secretName"])
        mount = [m for m in self.edge["volumeMounts"] if m["name"] == "tls"][0]
        self.assertEqual("/etc/harbour/tls", mount["mountPath"])
        self.assertIs(True, mount["readOnly"])
        self.assertEqual([], [m for m in self.containers["log-shipper"]["volumeMounts"] if m["name"] == "tls"])
        self.assertEqual([], of_kind("harbour", "Secret"))  # the Secret is made by hand on the Mac

    def test_listens_on_8443_and_probes_use_https_healthz(self):
        self.assertEqual([8443], [p["containerPort"] for p in self.edge["ports"]])
        for probe in ("startupProbe", "readinessProbe", "livenessProbe"):
            with self.subTest(probe=probe):
                http = self.edge[probe]["httpGet"]
                self.assertEqual(("/healthz", 8443, "HTTPS"), (http["path"], http["port"], http["scheme"]))

    def test_upstream_is_the_game_api_service(self):
        env = {e["name"]: e.get("value") for e in self.edge["env"]}
        self.assertEqual("http://game-api.gf-backend.svc.cluster.local:8080", env["GAME_API_URL"])

    def test_log_volume_is_read_write_for_the_edge_and_read_only_for_the_shipper(self):
        edge_mount = [m for m in self.edge["volumeMounts"] if m["name"] == "logs"][0]
        shipper_mount = [m for m in self.containers["log-shipper"]["volumeMounts"] if m["name"] == "logs"][0]
        self.assertEqual("/var/log/harbour", edge_mount["mountPath"])
        self.assertNotIn("readOnly", edge_mount)
        self.assertIs(True, shipper_mount["readOnly"])
        self.assertEqual("/var/log/harbour", shipper_mount["mountPath"])

    def test_shipper_config_is_a_generated_configmap_with_the_nginx_source_label(self):
        names = [v["configMap"]["name"] for v in self.pod["volumes"] if "configMap" in v]
        self.assertEqual(["harbour-fluent-bit"], names)
        text = (BASE / "harbour" / "fluent-bit.conf").read_text(encoding="utf-8")
        self.assertIn("source=nginx", text)
        self.assertIn("Mem_Buf_Limit", text)
        self.assertNotIn("request_id", text.split("Labels")[1].splitlines()[0])  # the id stays in the line, not a label

    def test_shipper_probes_do_not_touch_loki(self):
        for probe in ("startupProbe", "readinessProbe", "livenessProbe"):
            self.assertEqual("/api/v1/uptime", self.containers["log-shipper"][probe]["httpGet"]["path"])

    def test_limits_match_the_memory_budget(self):
        self.assertEqual({"cpu": "10m", "memory": "16Mi"}, self.edge["resources"]["requests"])
        self.assertEqual({"cpu": "150m", "memory": "64Mi"}, self.edge["resources"]["limits"])
        self.assertEqual({"cpu": "10m", "memory": "16Mi"}, self.containers["log-shipper"]["resources"]["requests"])
        self.assertEqual({"cpu": "150m", "memory": "48Mi"}, self.containers["log-shipper"]["resources"]["limits"])

    def test_image_is_pinned_by_digest_form_and_is_the_web_harbour(self):
        self.assertRegex(self.edge["image"], r"golden-fleece-quest-web/harbour@sha256:[0-9a-f]{64}$")

    def test_service_maps_443_to_8443_and_is_cluster_ip(self):
        service = only("harbour", "Service")
        self.assertEqual("ClusterIP", service["spec"].get("type", "ClusterIP"))  # reached by port-forward only
        self.assertEqual([(443, 8443)], [(p["port"], p["targetPort"]) for p in service["spec"]["ports"]])
        self.assertEqual("harbour", service["spec"]["selector"][NAME])


class TestWorkloadsMatchTheFlowData(unittest.TestCase):
    """Plan 1.3: a Deployment's label and ports must appear in tests/flows.yaml, so workloads and policies cannot drift."""

    def test_each_deployment_label_and_port_is_in_flows(self):
        deployments = [(c.name, d) for c in sorted(BASE.iterdir()) if c.is_dir() for d in of_kind(c.name, "Deployment")]
        self.assertTrue(deployments, "no Deployment found under base/")
        for component, deployment in deployments:
            with self.subTest(component=component):
                template = deployment["spec"]["template"]["metadata"]["labels"]
                pod = FLOWS["pods"].get(template[NAME])
                self.assertIsNotNone(pod, "%s is not a pod in tests/flows.yaml" % template[NAME])
                self.assertEqual(pod["labels"], {NAME: template[NAME]})
                ports = {p["containerPort"] for c in pod_spec(deployment)["containers"] for p in c.get("ports") or []}
                targeted = {p for f in FLOWS["flows"] if template[NAME] in _as_list(f["to"]) for p in _as_list(f["port"])}
                if targeted:  # a pod nobody calls (harbour, grafana) has no port to compare
                    self.assertTrue(ports & targeted, "ports %s not in the flows %s" % (ports, targeted))


def _as_list(value):
    return value if isinstance(value, list) else [value]


if __name__ == "__main__":
    unittest.main()
