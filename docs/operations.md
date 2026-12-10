# Operations runbook

The owner runs these commands on the Mac against the existing `minikube` profile. They cover daily access and inspection; [bootstrap](bootstrap.md) covers an intentionally new installation. Keep the game, Grafana and any local tooling on loopback.

## Start, stop and access

Start Docker Desktop, wait for it to be ready, then:

```bash
minikube start -p minikube
kubectl --context=minikube get nodes
kubectl --context=minikube get pods -A
```

For normal shutdown, stop the foreground tunnels with Ctrl-C, then use `minikube stop -p minikube`. This retains the profile; deleting the profile/storage can lose sessions. Use `minikube profile list` to distinguish an existing stopped profile from a missing installation. Starting the profile should configure its kubectl context; do not run commands against an unrelated context.

Keep each tunnel in a separate terminal:

```bash
kubectl config use-context minikube
bash scripts/play.sh
```

```bash
kubectl --context=minikube -n gf-observability port-forward --address 127.0.0.1 svc/grafana 3000:3000
```

Open https://localhost:8443 and http://127.0.0.1:3000/d/p5-request-trace. The IP avoids the game's HSTS rule for localhost. The reconnecting play helper stops its tunnel with Ctrl-C; it does not shut down the game.

## Desired state, revisions and images

```bash
kubectl --context=minikube -n argocd get applications
kubectl --context=minikube -n gf-frontend rollout status deployment/harbour --timeout=120s
kubectl --context=minikube -n gf-backend get deployments
kubectl --context=minikube -n gf-frontend rollout history deployment/harbour
kubectl --context=minikube -n gf-backend rollout history deployment/game-api
kubectl --context=minikube -n gf-frontend get deployment harbour -o 'jsonpath={.spec.template.spec.containers[*].image}{"\n"}'
kubectl --context=minikube -n gf-backend get deployment game-api session-store hint -o 'custom-columns=NAME:.metadata.name,IMAGES:.spec.template.spec.containers[*].image'
kubectl --context=minikube -n gf-observability get deployment collector -o 'jsonpath={.spec.template.spec.containers[*].image}{"\n"}'
kubectl --context=minikube -n gf-external get deployment model -o 'jsonpath={.spec.template.spec.containers[*].image}{"\n"}'
```

A Healthy application can still be OutOfSync because an older generated ConfigMap remains when pruning is disabled. Inspect the application's resource diff and the active workload references before deciding whether any retained object is obsolete. The 2026-12-10 release already had this condition in Grafana before promotion; its active Deployment was healthy. Do not enable blanket pruning or delete claims to clear a status display.

Argo's sync revision identifies the Git source, a Deployment's revision identifies a pod-template rollout, and a container image digest identifies registry content. Only workloads whose pod template changes need a new Deployment revision. A running pod's architecture-specific `imageID` may differ from the multi-platform index configured on the Deployment.

Before a release, save dated outputs and screenshots of Argo health/revision, workload revisions/images and the session claim identity. After the reviewed rollout, repeat the same queries and compare. Retain full digests alongside shortened screenshot labels. Inspect both init-container and regular-container images when checking session-store migrations.

## Release promotion

1. In the backend and frontend repositories, publish the intended version releases from reviewed green source revisions. Each release starts its own CI/publication run.
2. After those checks and both-platform publication succeed, approve each guarded `release` environment. That job promotes registry tags; it does not apply Kubernetes manifests.
3. Image Updater polls the six `release` references and writes changed digests to `image-updates`. It does not open or merge the PR. Wait until the proposal reflects the intended approved versions.
4. Compare the proposed digests with the release summaries and GHCR indexes. Open the GitOps PR, require green `validate`, review and merge.
5. Inspect Argo sync/health, the actual rollout/image identities and the same saved voyage before calling the deployment verified.

CI sets `EQUALS_RELEASE=1` automatically only for the `image-updates` branch. A manually prepared application-promotion branch needs the same comparison explicitly:

```bash
EQUALS_RELEASE=1 bash scripts/check-digests.sh
```

This also verifies the supported architecture indexes. The ordinary digest gate without that setting does not establish that a manually chosen application digest equals the approved release. Platform-image updates are reviewed against their own build/scan receipts and the platform allow-list.

## Logs and Grafana

```bash
kubectl --context=minikube -n gf-frontend logs deployment/harbour -c harbour --since=10m --timestamps
kubectl --context=minikube -n gf-egress logs deployment/egress-gateway -c egress-gateway --since=10m --timestamps
kubectl --context=minikube -n gf-backend logs deployment/game-api --since=10m --timestamps
kubectl --context=minikube -n gf-backend logs deployment/session-store -c session-store --since=10m --timestamps
kubectl --context=minikube -n gf-backend logs deployment/session-store -c migrate
kubectl --context=minikube -n gf-observability logs deployment/collector --since=10m --timestamps
```

The NGINX access records are files shipped by the Fluent Bit sidecars, so container stdout is not the complete access-log history. Use Grafana for indexed edge/egress records and collector action spans; use kubectl for general service stdout and startup errors. Request IDs connect these views. Inspect sidecar container names with `kubectl get pod` before selecting their logs.

Request trace totals and status bars follow the selected time range; traffic uses a rolling one-minute window and latency graphs use five minutes. Request ID filters every panel. These charts derive from access logs, not pod resource metrics or unique players. For resource measurements, use `kubectl --context=minikube top pods -A` when metrics-server is available.

## Sessions and retained storage

```bash
kubectl --context=minikube -n gf-backend get pvc session-data -o 'custom-columns=NAME:.metadata.name,UID:.metadata.uid,PHASE:.status.phase,PV:.spec.volumeName,SIZE:.status.capacity.storage'
kubectl --context=minikube -n gf-backend exec deployment/session-store -c session-store -- ls -lh /data
```

Session-store owns `/data/game.db` on the 1 GiB `session-data` claim. Rows have no automatic expiry. A normal Minikube stop/start retains storage, while deleting the profile/PVC can destroy it. `Prune=false,Delete=false` protects the claim during Argo's lifecycle; it does not protect against explicit storage deletion or provide a backup.

An unchanged PVC UID and bound PV are storage-identity evidence, not proof of unchanged database rows. Record a session id and its confirmed position, score and remaining moves before the rollout, then resume that same session afterwards. Browser local storage and the 30-minute in-memory secure-key lifetime are separate from server-side session persistence.

SQLite uses WAL files. Copying only a live `game.db` can omit recent committed writes; use a SQLite-aware backup procedure and verify a restore on separate storage. Keep the original claim while validating any candidate restore. Image rollback does not roll back the database.

## Troubleshooting

| Symptom | Inspect |
|---|---|
| No minikube context | Check the existing profile and Docker status; start that profile and verify context before accessing resources. |
| Argo is OutOfSync or Degraded | The application's source revision, sync result, events, pod readiness and dependency endpoints. |
| Proposal is stale | Compare all six approved release digests and refresh the proposal before review. |
| New image scan is red | Read the affected package/image and its inventory; fix and assess a replacement before merging. A historical green run is not a waiver. |
| Game works but trace is empty | Time range, Request ID, Fluent Bit delivery, collector forwarding and Loki ingestion/query responses. |
| A pod repeatedly restarts | Current and previous container logs, events, resource limits and its dependency DNS/endpoints. |

Use [rollback](rollback.md), [credential rotation](key-rotation-log.md) and the [scan ledger](../evidence/scan-results.md) for their separate evidence and controls.
