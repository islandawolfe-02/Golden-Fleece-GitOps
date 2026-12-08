# Golden-Fleece-GitOps

The deploy repo for the Golden Fleece Quest capstone (P5): Kustomize manifests, Argo CD
Applications, policy checks and runbooks.

- Nothing is deployed from the work laptop. This repo is only edited and checked there; the owner
  applies it to the minikube cluster on the Mac. Every cluster command in this repo is for the owner to run on the
  Mac, never from the work laptop.
- No secrets are stored here. They are created by hand on the Mac.
- The plan is `golden-fleece-gitops.md` in the base Capstone folder (build order in section 11).

## The GitOps story in one paragraph

The three repos build and publish images to GHCR. The Argo CD Image Updater (running in the cluster) watches the
`release` tag of six allow-listed images and writes the new digest to the branch `image-updates` of this repo. The owner
reviews that change in a pull request; CI (`validate`) checks it; merging it into `main` is the only thing that changes
what runs. Argo CD watches `main`, and the root Application `p5-root` creates one child Application per component
(`apps/`), each reading `overlays/mac/<component>`, which points at `base/<component>`. Nothing in CI touches the cluster.

## Layout

| Folder | What it holds |
|---|---|
| `bootstrap/` | applied once by hand on the Mac: Argo CD install, namespaces, projects, the root Application |
| `apps/` | one Argo CD Application per component, with its sync wave |
| `base/<component>/` | the hand-written manifests (probes, limits, policy) |
| `overlays/mac/<component>/` | only the namespace and the image digests (the Image Updater writes here) |
| `promotion/` | the allow-lists of image names |
| `scripts/` `tests/` | the checks, with failing fixtures |
| `docs/` | the runbooks: `bootstrap.md`, `rollback.md`, `private-switch.md`, `key-rotation-log.md` |
| `evidence/` | recorded RED and GREEN output, `scan-results.md`, and `mac/` for runs on the Mac |
| `adr/` | copies of the project's decision records |

## Run the checks (work laptop or CI, no cluster needed)

`bash scripts/run-tests.sh all` (from WSL) runs the checks and then the release-readiness gates (placeholder digests,
placeholder Action SHAs, digests on both architectures, the pinned tools, the render and golden files, the Image Updater
controller). It ends with one line:

- `ALL GATES PASS` and exit 0: ready.
- `NOT DEPLOYABLE YET: N gates PENDING or FAILING` and exit 3: a gate is pending (it names what only the Mac or CI can
  finish) and the repo must not be deployed. Exit 1 means a check or a gate is broken, which is never expected.

`bash scripts/run-tests.sh checks` and `... gates` run each half alone. Exit 3 with the PENDING summary is the expected result
on the work laptop; the earlier "exit 0 with 2 PENDING lines" no longer applies.

`bash scripts/build-all.sh --bless` (on the Mac, with the pinned tools) writes the golden files; see `docs/bootstrap.md`.

Evidence redacted 2026-11-29: the local folder path replaced with a placeholder; nothing else changed.

## Reach the game and Grafana (on the Mac only)

Both commands bind to the loopback address only, so nothing on the Mac's network can reach them:

```bash
kubectl -n gf-frontend port-forward --address 127.0.0.1 svc/harbour 8443:443
kubectl -n gf-observability port-forward --address 127.0.0.1 svc/grafana 3000:3000
```

Or, for the game, one command that reopens the tunnel when harbour restarts (Ctrl-C stops it):
`bash scripts/play.sh`

Open the game at `https://localhost:8443` (the mkcert certificate is trusted by the Mac browser). Open Grafana at
`http://127.0.0.1:3000`, **not** `http://localhost:3000`. Why: the game answers with an HSTS header (the browser rule
"always use HTTPS for this name"), and HSTS applies to the name `localhost` on every port, so the browser would upgrade
`http://localhost:3000` to HTTPS and fail. An IP address is not covered by HSTS.

Open `http://127.0.0.1:3000/d/p5-request-trace` for the Request trace dashboard. It shows edge and egress request
totals, traffic per minute, p95 response times, HTTP-status bars and the original request logs. Leave Request ID
blank for all traffic, or enter an ID to filter every panel. The time picker controls totals and status bars;
traffic uses a rolling one-minute window and latency graphs use five minutes. Refresh is every 30 seconds.

These charts measure access logs delivered to Loki, not unique players or pod CPU/memory. Edge requests include
static assets, and an outgoing model request can also appear as part of an incoming hint request; do not add the
two hops together. `No data` can mean an empty time range or missing log delivery, so it is not a health indicator.

## Evidence from the Mac

Wrap each Mac command so its output is kept with a label and never overwritten:

```bash
bash scripts/capture-evidence.sh <name> -- <command...>     # writes evidence/mac/<date>-<name>.txt
PROBE_IMAGE=<digest-pinned image with nc> bash scripts/netpol-probe.sh   # V5; add --dry-run to only print
```
