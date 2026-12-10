# Bootstrap runbook

The owner runs cluster setup on the Mac. An existing installation normally needs [operations](operations.md), not a new bootstrap. Keep output labelled `executed on Mac` with `scripts/capture-evidence.sh` only after reviewing it for credentials and local paths.

## Existing profile

Start Docker Desktop, then reuse the existing profile:

```bash
minikube profile list
minikube start -p minikube
kubectl --context=minikube get nodes
kubectl --context=minikube get pods -A
```

Do not repeat the fresh-install sequence to recover a stopped profile. **DESTRUCTIVE recreation is the owner's call**: deleting a profile or its storage can remove every workload and retained PVC. Preserve and verify a backup before any deliberate recreation. A Git checkout does not restore game data.

## Pinned inputs and preflight

The committed inputs are populated. Update them through reviewed branches when versions change; do not replace them with floating tags or reuse an earlier scan for a different build.

| Input | Source of truth | Verification |
|---|---|---|
| Kustomize 5.8.3 / kubeconform 0.8.0 | `tools.lock` | `bash scripts/install-tools.sh` checks archive SHA-256 before extraction. |
| Argo CD 3.6.3 | `bootstrap/argocd/kustomization.yaml` | The remote base uses a full 40-character commit; render and check the three intentionally removed controllers. |
| GitHub Actions | `.github/workflows` | `bash scripts/check-action-shas-real.sh` and the pin/CI fixtures. |
| Image Updater | `base/image-updater` and its overlay | Versioned remote manifests, controller presence, policy/schema checks and a reviewed runtime image digest. |
| Installation images | `overlays/mac` and `promotion` | Approved digests, allow-lists, both platform indexes and current vulnerability scans. |
| Golden renders | `tests/golden` | `bash scripts/build-all.sh`; use `build-all.sh --bless` only to review and commit intentional differences. |
| Python YAML support | The selected interpreter and CI log | `python3 -c 'import yaml; print(yaml.__version__)'`; CI currently uses the runner-provided package rather than an exact repository package pin. |

The render fixtures and controller checks are required even when an upstream commit exists. An Application that deploys only configuration is not proof that its controller runs.

## Fresh installation

This table is for an intentionally new installation, not daily startup. Run from the GitOps repository after the application releases and public registry access are ready.

| # | Step | Command or action | Verification |
|---|---|---|---|
| 0 | Inventory and preserve data | Inspect `minikube profile list`, `sysctl hw.memsize`, current claims and backups. Confirm repository access and approved application images. | Reuse an existing profile unless a new installation is intentional. |
| 1 | Provision the cluster | For a new profile: `minikube start -p minikube --driver=docker --memory=4608 --cpus=4 --cni=calico`. Docker Desktop needs enough memory for this profile. | **DESTRUCTIVE replacement is the owner's call**; deletion is not part of this command or the normal restart path. |
| 2 | Check infrastructure | `kubectl --context=minikube get sc`; inspect Calico in `kube-system`; enable metrics-server if pod metrics are needed. | A default StorageClass and an enforcing CNI must be available. |
| 3 | Install Argo CD | Create `argocd` if absent, then `kubectl --context=minikube apply --server-side -n argocd -k bootstrap/argocd`. | Confirm the pinned and trimmed installation becomes ready. |
| 4 | Configure GitHub controls | Require reviewed PRs and stable status `validate` on main; retain no-force-push protection, read-only workflow defaults and the configured secret controls. | Matrix job names change with image digests; protect the stable aggregator. |
| 5 | Create namespaces/projects | `kubectl --context=minikube apply -f bootstrap/namespaces.yaml -f bootstrap/projects.yaml`. | Review the namespace Pod Security labels and project scope. |
| 6 | Supply credentials | The owner creates `harbour-tls` in `gf-frontend` and the repository-limited updater write credential in `argocd`. | Never commit or print private material. See the credential contract below. |
| 7 | Review initial image pins | Use the first-pin helper only for a new installation; review its PR and separately assess maintained platform pins. | Digest/platform checks and image scans must pass; templates in `base` alone are not deployable installation output. |
| 8 | Require readiness gates | `bash scripts/check-no-placeholders.sh`, `bash scripts/check-action-shas-real.sh`, `bash scripts/check-image-updater.sh`, then `bash scripts/run-tests.sh all`. | Expect `ALL GATES PASS`; incomplete or failing verification does not authorize applying the root. |
| 9 | Start GitOps | `kubectl --context=minikube apply -f bootstrap/root-app.yaml`; watch Applications in `argocd`. | Root and children follow main; the controller proposes changes on another branch. |
| 10 | Check the game | Inspect pods, rollout status, storage and Argo health; open the loopback game tunnel and play the reference board. | East, East, South, South wins with score 10. |
| 11 | Verify controls | Run the NetworkPolicy probe with the pinned image, then the separately planned credential and logging failure drills. | Keep positive controls and refused-path output; a declared policy alone is not live enforcement proof. |
| 12 | Rehearse recovery | Follow the release, rollback, retained-data and key-rotation procedures. Privacy changes are optional and separately reviewed. | Record the actual outcome and scope; do not infer an unrun drill passed. |

## Credential contract

Image Updater's write credential is named `image-updater-deploy-key` in `argocd`. Its private-key field is `sshPrivateKey`; `insecure` is the string `false`, retaining SSH host-key verification against Argo CD's known-hosts configuration. Its public key has write access only to this GitOps repository. The committed controller ConfigMap supplies the owner's Git identity and message template.

The [promotion resource](../base/image-updater/promotion-config.yaml) uses `forceUpdate` for six explicit images because Argo can omit `status.summary.images`. It still writes only the proposal branch. It does not add arbitrary images or remove the owner review.

Harbour waits for `harbour-tls`. Missing credentials, inaccessible images and storage failures can still cause `ContainerCreating` or `ImagePullBackOff` after static checks pass; inspect events and access rather than assuming readiness gates prove runtime availability.

## Expected dependency startup

NGINX resolves its configured upstream hostname at startup. The egress gateway can report `host not found` until the model Service exists; Harbour similarly depends on game-api DNS. A retry can recover once the Service is available. Inspect the actual dependency and events if restarts persist; an upstream application need not be healthy merely because a Service name resolves.

Sync-wave annotations express intended Application order. They are not a substitute for checking child health, readiness probes and the dependency's endpoints. Use [operations](operations.md) for inspection and [rollback](rollback.md) for a reviewed recovery.
