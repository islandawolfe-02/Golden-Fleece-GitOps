<h1 align="center">Golden Fleece Quest · GitOps</h1>

<p align="center">
  <strong>Git records what runs.</strong><br>
  Reviewed image digests · Pull-based delivery · Retained sessions · Observable requests
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/islandawolfe-02/Golden-Fleece-Quest/main/assets/quest-banner.svg" alt="Golden Fleece Quest: the Argo sailing a navy sea" width="1200">
</p>

<p align="center">
  <a href="https://github.com/islandawolfe-02/Golden-Fleece-GitOps/actions/workflows/validate.yml"><img src="https://img.shields.io/github/actions/workflow/status/islandawolfe-02/Golden-Fleece-GitOps/validate.yml?branch=main&amp;event=push&amp;label=GitOps%20CI&amp;logo=githubactions&amp;logoColor=white&amp;labelColor=0B1B33" alt="GitOps main validation status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache--2.0-E6B530?labelColor=0B1B33" alt="License: Apache-2.0"></a>
  <a href="bootstrap/argocd/kustomization.yaml"><img src="https://img.shields.io/badge/Argo%20CD-3.6.3-EF7B4D?logo=argo&amp;logoColor=white&amp;labelColor=0B1B33" alt="Argo CD 3.6.3, pinned by commit"></a>
  <a href="tools.lock"><img src="https://img.shields.io/badge/Kustomize-5.8.3-326CE5?labelColor=0B1B33" alt="Kustomize 5.8.3"></a>
  <a href="docs/bootstrap.md"><img src="https://img.shields.io/badge/Kubernetes-Minikube-326CE5?logo=kubernetes&amp;logoColor=white&amp;labelColor=0B1B33" alt="Kubernetes deployment on Minikube"></a>
  <a href=".github/dependabot.yml"><img src="https://img.shields.io/badge/Dependabot-Actions%20weekly-025E8C?logo=dependabot&amp;logoColor=white&amp;labelColor=0B1B33" alt="Weekly Dependabot updates for GitHub Actions"></a>
</p>

<p align="center">
  <a href="#what-runs-here">Components</a> ·
  <a href="#from-release-to-rollout">Delivery</a> ·
  <a href="#local-access">Play</a> ·
  <a href="#checks-and-ci">Checks</a> ·
  <a href="#verification-and-progress">Progress</a> ·
  <a href="#documentation-and-layout">Runbooks</a>
</p>

---

This is the deployment repository for [Golden Fleece Quest](https://github.com/islandawolfe-02/Golden-Fleece-Quest), an academy capstone built around a sea-chart puzzle. The [frontend](https://github.com/islandawolfe-02/Golden-Fleece-Quest-Web) publishes Harbour, and the [backend](https://github.com/islandawolfe-02/Golden-Fleece-Quest-Services) publishes the game services. This repository defines what the owner's local Minikube cluster runs.

| Desired state | Promotion | Network boundary | Saved voyages |
|:---:|:---:|:---:|:---:|
| **Kustomize + Argo CD** | **Reviewed digest PRs** | **Calico default deny** | **SQLite on a retained PVC** |

## What runs here

| Namespace | Components | Purpose |
|---|---|---|
| `gf-frontend` | Harbour + Fluent Bit sidecar | TLS, built browser assets, API proxy and edge access records. |
| `gf-backend` | game-api, session-store, hint | Authoritative game state, SQLite persistence and validated advice. |
| `gf-external` | Simulated model | Controlled provider success, validation and timeout behaviour. |
| `gf-egress` | NGINX gateway + Fluent Bit sidecar | The permitted hint-to-model route and its access records. |
| `gf-observability` | collector, Loki, Grafana | Action spans, indexed logs and provisioned Viewer dashboards. |
| `argocd` | Argo CD and Image Updater | Reconcile reviewed Git state and propose approved image changes. |

The simulated model is inside Minikube; the enforced gateway route represents the boundary to an outside provider. The root Application `p5-root` creates 11 child Applications. Child manifests track `main`, reference `overlays/mac/<component>` and use automated sync with self-heal and pruning disabled. Sync-wave annotations express the intended order; inspect actual health when dependencies are starting.

## From release to rollout

**CI never deploys.** Images remain in GHCR; Git stores the immutable digests selected for the cluster.

```mermaid
flowchart TD
    Apps["Frontend and backend CI"] --> Registry["GHCR · versioned images"]
    Approval["Owner approves release tags"] --> Registry
    Registry -->|"Watch six release images"| Updater["Image Updater"]
    Updater --> Proposal["GitOps image-updates branch"]
    Proposal -->|"CI + owner-reviewed PR"| Main["GitOps main"]
    Main --> Argo["Argo CD"]
    Argo --> Cluster["Minikube workloads"]
    Cluster -. "Pull exact digests" .-> Registry
```

1. The application repositories test, scan and publish amd64/arm64 images. A main push publishes commit tags; an approved version release moves `release`.
2. [Image Updater's configuration](base/image-updater/promotion-config.yaml) watches Harbour and the five backend images using the digest strategy, the `release` tag and both supported platforms. `forceUpdate` enables discovery when Argo omits its image summary; the six-image allow-list still bounds the scope.
3. The controller writes Kustomization changes to **`image-updates`**. The owner opens its PR; the controller does not create or merge it automatically.
4. CI verifies names, platforms, manifests, policy and fresh image scans. Proposals from `image-updates` must also match what the approved `release` tags currently reference.
5. Merging `main` lets Argo reconcile the new pod templates. Kubernetes pulls the selected images and rolls out the workloads.

Maintained NGINX, Fluent Bit, Grafana and Image Updater images have their own [recipes and review process](images/README.md). They are updated through reviewed manual pins, separately from the six application release streams. A documentation branch does not promote an image.

## Local access

For an existing installation, use the [operations runbook](docs/operations.md). Start Docker Desktop, then resume the existing profile:

```bash
minikube start -p minikube
kubectl --context=minikube get pods -A
```

Reach the game with the reconnecting loopback tunnel:

```bash
kubectl config use-context minikube
bash scripts/play.sh
```

Open **https://localhost:8443**. Every visit opens the title: Play creates a new voyage; Resume reads the saved voyage. The reference board at `?boardId=reference` wins after East, East, South, South with score 10.

For manual tunnels, keep each command in its own terminal:

```bash
kubectl --context=minikube -n gf-frontend port-forward --address 127.0.0.1 svc/harbour 8443:443
kubectl --context=minikube -n gf-observability port-forward --address 127.0.0.1 svc/grafana 3000:3000
```

Open Grafana at **http://127.0.0.1:3000/d/p5-request-trace**. The IP avoids the browser's HSTS rule for `localhost`, which can otherwise upgrade Grafana's HTTP port to HTTPS. Anonymous access is Viewer-only; dashboards are provisioned from Git.

The trace dashboard includes edge/egress request totals, traffic per minute, p95 response times, HTTP-status bars and request logs. Leave Request ID blank for all traffic, or supply an id to filter every panel. These are log-derived measurements, not unique-player counts or pod CPU/memory. An empty chart can mean an empty time range or missing log delivery.

## Checks and CI

The local tools are pinned by version and archive checksum in `tools.lock`. Python with PyYAML parses manifests; Docker Buildx reads registry indexes for the digest gate. Run from this checkout:

```bash
bash scripts/install-tools.sh
bash scripts/run-tests.sh checks
bash scripts/run-tests.sh all
```

| Command or job | What it establishes |
|---|---|
| `run-tests.sh checks` | Repository guards, policy and component tests, negative fixtures, workflow rules and documentation checks; no cluster access. |
| `run-tests.sh gates` | Placeholder/action checks, real registry indexes, tool installation, render/schema/golden validation and controller presence. Needs downloads and registry access. |
| `run-tests.sh all` | Both groups: exit 0 / `ALL GATES PASS` only when all local gates pass; exit 3 means incomplete verification, exit 1 means a broken check/gate. |
| [validate.yml](.github/workflows/validate.yml) | Required PR/main/proposal validation, including both-platform image scans and native AMD64 Grafana checks. The stable required status is `validate`. |
| [scan.yml](.github/workflows/scan.yml) | Weekly or manual vulnerability/secret scans of main's selected images on both platforms; the full render and native Grafana runtime gates are separate. |

A local `ALL GATES PASS` does not run the workflow's full vulnerability-scan matrix or establish live cluster acceptance. The normal render command compares against committed goldens:

```bash
bash scripts/build-all.sh
```

Use `bash scripts/build-all.sh --bless` only for an intentional, reviewed render update. Base manifests retain template image placeholders; the checked `overlays/mac` outputs must contain real digest pins. Checksums establish download integrity, not a CVE assessment of the tool binary.

Dependabot proposes weekly **GitHub Actions** updates. It does not maintain the Kubernetes image pins or the derived platform builds. A successful bot update job is separate from the proposed PR's CI result.

## Verification and progress

On 2026-12-10, [GitOps PR 10](https://github.com/islandawolfe-02/Golden-Fleece-GitOps/pull/10) adopted **backend v0.1.1**, **frontend v1.0.1** and the patched Image Updater at main source `8775bf1`. [Post-merge validation 48487845406](https://github.com/islandawolfe-02/Golden-Fleece-GitOps/actions/runs/48487845406) passed all 24 image/platform scan jobs, the native AMD64 Grafana job and the required `validate` status. The [scan ledger](evidence/scan-results.md) preserves earlier findings and their assessed replacements. A later vulnerability database can still fail an unchanged image.

Read-only rollout checks verified all seven updated Deployments ready on the expected image identities. All 12 Argo Applications were Healthy at that source; 11 were Synced. Grafana retained a pre-existing OutOfSync dashboard ConfigMap with pruning disabled, while its active Deployment remained healthy. The session and Loki claims kept their UIDs, bound volumes and capacities. This establishes retained storage identity; it does not establish unchanged session contents. See the [release and rollout record](evidence/mac/2026-12-10-release-rollout-docs.txt).

| What got in the way | What changed | Evidence |
|---|---|---|
| Unverified tool archives and remote bases prevented rendering | Archive checksums, action commits, Argo CD and Image Updater sources were pinned and rendered. | [Tool checks](evidence/mac/2026-12-01-pinned-tool-checks-20261201-204122.txt), [Argo render](evidence/mac/2026-12-01-argocd-render-20261201-205555.txt) |
| Upstream images failed the security gate | Maintain assessed derived images, preserve the severity gate and bind publication to tested config identities. New advisories require another scan/fix cycle. | [Published platform images](evidence/mac/2026-12-06-published-platform-images.txt), [scan ledger](evidence/scan-results.md) |
| Later SQLite/Python advisories failed previously green pins | Update assessed runtime packages, publish approved application releases and merge their exact indexes with the patched controller. | [Approved promotion](evidence/mac/2026-12-10-approved-release-promotion.txt), [main validation](https://github.com/islandawolfe-02/Golden-Fleece-GitOps/actions/runs/48487845406) |
| Argo omitted an image summary for healthy applications | Bound `forceUpdate` to six explicitly configured release images; keep Git write-back on the reviewed proposal branch. | [Discovery regression](evidence/mac/2026-12-08-updater-discovery-green.txt) |
| Request traces were difficult to compare visually | Add log-derived totals, traffic, latency and status charts while retaining request-id filtering and Viewer controls. | [Chart/runtime checks](evidence/mac/2026-12-08-grafana-request-charts.txt) |
| Declared policies needed live evidence | Record all 110 TCP matrix checks with a reachable positive control under Calico. | [NetworkPolicy run](evidence/mac/2026-12-08-netpol-full-20261208-180329.txt) |

Separate acceptance evidence is still required for DNS UDP/TCP coverage, protected-main deploy-key refusal, live shipper/Loki outage drills, retained-PVC restore/rollback and key rotation. The session PVC has `Prune=false,Delete=false`; the single-node volume remains persistence, not a backup. Stop/start preserves the existing profile; deleting the profile or storage can destroy sessions.

## Documentation and layout

| Path | Purpose |
|---|---|
| [docs/operations.md](docs/operations.md) | Existing-profile startup/shutdown, access, revisions, logs, storage and release promotion. |
| [docs/bootstrap.md](docs/bootstrap.md) | Fresh installation, pinned inputs, manual prerequisites and recovery boundaries. |
| [docs/rollback.md](docs/rollback.md) | Approved registry rollback followed by reviewed GitOps changes and retained-data checks. |
| [docs/key-rotation-log.md](docs/key-rotation-log.md), [docs/private-switch.md](docs/private-switch.md) | Credential lifecycle and optional visibility changes. |
| [bootstrap](bootstrap), [apps](apps) | Initial Argo installation/projects and root/child Applications. |
| [base](base), [overlays/mac](overlays/mac) | Reusable components and the installation's reviewed image selections. |
| [promotion](promotion) | Application/platform allow-lists and the NetworkPolicy probe image. |
| [images](images), [scripts](scripts), [tests](tests) | Platform recipes, validation/runtime helpers and failure fixtures. |
| [evidence](evidence) | Dated execution records; raw historical results retain their original outcomes. |
| [adr/README.md](adr/README.md) | Index of accepted historical project decisions and links to current implementation. |

Raw local logs, before/after snapshots and credentials belong outside normal staging. Public evidence uses reviewed, redacted summaries; `scripts/capture-evidence.sh` labels its records `executed on Mac`. The [project overview](https://github.com/islandawolfe-02/Golden-Fleece-Quest) connects all three implementations.

---

<p align="center"><strong>Golden Fleece Quest</strong> · <a href="LICENSE">Apache-2.0</a><br>The browser asks. The server decides. Git records what runs.</p>
