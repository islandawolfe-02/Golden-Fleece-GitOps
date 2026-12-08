# Bootstrap runbook (the owner runs this on the Mac)

Nothing here runs from the work laptop and no agent runs it. **DESTRUCTIVE** steps are marked and are the owner's call.
Record every output with `scripts/capture-evidence.sh` (it labels it `executed on Mac (date)`). Source: plan section 8.

## Before the first push: fill in what the work laptop could not read

These are `TBD (blocked: network)` in the repo. Do them on a branch on the Mac, before branch protection is switched on
(the first pull request could not pass `validate` otherwise):

| What | File | How |
|---|---|---|
| kustomize and kubeconform checksums | `tools.lock` | download each archive, compare with the release page CHECKSUMS file, write the SHA-256 |
| The Argo CD commit | `bootstrap/argocd/kustomization.yaml` | replace `?ref=TBD` with the full 40-character commit of the release you chose; render with `kustomize build bootstrap/argocd` and confirm the deleted Deployment names exist |
| Action SHAs | `.github/workflows/*.yml` | replace each all-zero pin with the real commit SHA; `bash scripts/check-action-shas-real.sh` must exit 0 |
| Image Updater pin and kinds | `base/image-updater`, `bootstrap/projects.yaml` | pin the upstream remote base by commit, list its kinds, fix the `p5-platform` whitelist, check the config keys (V8) |
| The golden files | `tests/golden/<component>.yaml` | `bash scripts/install-tools.sh`, then `bash scripts/build-all.sh --bless` (renders every overlay and writes its golden file; only this flag writes them). Read `git diff tests/golden` line by line, then commit the goldens on this branch. **Do this BEFORE branch protection is switched on and the first pull request is opened**: until the goldens exist, `build-all.sh` fails (it never compares against nothing), so the first PR could not pass `validate` |
| The Image Updater controller | `base/image-updater` | write the controller Deployment, or list the upstream manifests as a remote base pinned to a 40-character commit; until then `bash scripts/check-image-updater.sh` prints NOT READY (an Application that deploys only a ConfigMap would look Healthy with nothing installed) |
| The probe image | `promotion/probe-image.txt` | the verified multi-platform Alpine 3.25.0 pin with nc; also included in the CI image scan list |

## Steps

| # | Step | Command or action | Notes |
|---|---|---|---|
| 0 | **Before anything** | `sysctl hw.memsize` (expect about 8 GB); copy out any evidence you need from the old cluster; confirm the three repos are pushed from the bundles and `release` has been published once from each app repo | |
| 1 | **DESTRUCTIVE (owner's call): recreate the cluster.** Blast radius: every installation and all PVC data. Not reversible for PVC data. Rollback: rebuild from Git | set Docker Desktop memory to about 5 to 5.5 GB; `minikube delete`; `minikube start --driver=docker --memory=4608 --cpus=4 --cni=calico` | the decided sequence |
| 2 | Check the basics | `kubectl get sc` (a default StorageClass must exist); `kubectl get pods -n kube-system` shows Calico; `minikube addons enable metrics-server` | V1 |
| 3 | Install Argo CD, pinned and trimmed | `kubectl create namespace argocd`; `kubectl apply --server-side -n argocd -k bootstrap/argocd` | needs the commit pin above |
| 4 | GitHub settings (in the browser) | protect `main` (require a PR and the `validate` check, no force-push, applies to admins); enable secret scanning and push protection; Actions default token read-only | Require the stable `validate` job, which checks every job including both-platform scans. Do not require image-specific matrix names: they change with digests. V6 tests the protection |
| 5 | Namespaces and projects | `kubectl apply -f bootstrap/namespaces.yaml -f bootstrap/projects.yaml` | an admin step, not an app change |
| 6 | Secrets, by hand | `harbour-tls` (`mkcert`, then `kubectl create secret tls`, then delete the loose files); the updater deploy key (`ssh-keygen -t ed25519`, public half added in GitHub with write access to this repo only) | never committed; see `docs/key-rotation-log.md` |
| 7 | First digests | `scripts/pin-first-digests.sh`, open one PR, CI green, review comment, merge; pin the four third-party digests by hand | plan 3.5 |
| 8 | Gate | `scripts/check-no-placeholders.sh` and `scripts/check-action-shas-real.sh` must both exit 0, and so must `scripts/check-image-updater.sh`; `bash scripts/run-tests.sh all` must end with `ALL GATES PASS` (exit 0; exit 3 means NOT DEPLOYABLE YET) | the root app must not be applied before this |
| 9 | Start GitOps | `kubectl apply -f bootstrap/root-app.yaml`; watch `kubectl -n argocd get applications -w` | waves in plan 1.2 |
| 10 | First checks | all pods Ready; `kubectl top pods -A` (fills plan section 6 with real numbers); port-forward harbour (README) and play East, East, South, South on `?boardId=reference` | V2 |
| 11 | Prove the controls | `PROBE_IMAGE="$(cat promotion/probe-image.txt)" bash scripts/netpol-probe.sh` (V5); the deploy-key refusal on `main` (V6); shipper kill and Loki-down tests (V7) | keep failure output |
| 12 | Rehearse | one release round trip, one rollback (`docs/rollback.md`), one key rotation, the private switch (`docs/private-switch.md`) | V8 to V10 |

Order matters at steps 6 to 9: `harbour` waits in `ContainerCreating` until the Secret `harbour-tls` exists, and no
pod can sit in `ImagePullBackOff` because no Application is applied until the placeholders are gone.

For Image Updater v1.5.1, the manual deploy-key credential in step 6 must be named
image-updater-deploy-key in argocd, with the private-key field sshPrivateKey and
insecure set to the string "false". The latter enables SSH host-key verification
against Argo CD's known-hosts ConfigMap. The controller's committed ConfigMap
sets the owner's Git identity and commit-message template.

The six explicitly configured images use `forceUpdate: true` because Argo CD can leave `status.summary.images`
empty even for a healthy Application. This enables image discovery; writes still go to `image-updates` for review.

## Expected noise at first start

- The egress gateway (`gf-egress`) looks up `model.gf-external` once, when NGINX starts. If the model Service does not
  exist yet, NGINX exits ("host not found") and the pod restarts (`CrashLoopBackOff`) until the model Service is there. It
  heals itself once the `model` Application has synced; no action is needed and no resolver is configured on purpose.
  Check with `kubectl -n gf-egress get pods -w`.
- The harbour edge proxy (`gf-frontend`) resolves `game-api` once, when NGINX starts, and the egress gateway does the same for
  `model`. Either pod may restart a few times until game-api and model are Ready; this also heals itself. Argo CD sync waves
  order the Applications, so it settles once the upstream Services exist. The NGINX config is not changed on purpose.
