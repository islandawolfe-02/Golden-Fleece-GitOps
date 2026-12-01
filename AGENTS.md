# AGENTS.md — Golden-Fleece-GitOps (P5 "Golden Fleece Quest")

Guidance for an AI coding agent (e.g. Codex) working in this repository on the owner's Mac. Read it before
changing anything.

## What this repo is
The **deploy repo**: Kustomize manifests and **Argo CD** Applications (app-of-apps) for **minikube on the Mac**,
plus policy checks and runbooks. It deploys the three services and the harbour edge. Calico default-deny
NetworkPolicies; an egress gateway is the only way out; Loki/Grafana/Fluent Bit for logs. Argo CD Image Updater
watches GHCR and writes digests back to Git via a PR the owner reviews.

## Golden rules (do not break)
- **Commit as the owner, locally only:** `git config user.name "islandawolfe-02"` and
  `git config user.email "353726955+islandawolfe-02@users.noreply.github.com"`. **Never `--global`.**
- **Never add attribution:** no `Co-Authored-By:` trailer, no "Generated with …" line, no tool or agent names in any
  commit, PR or file.
- **One branch per change:** `<type>/<short-summary>`, commit, run the checks, then `git merge --no-ff`.
  **Keep** merged branches. Conventional Commits.
- **No secrets in Git, ever.** TLS (`harbour-tls`, mkcert) and any deploy key are created by hand on the Mac. The
  `tests/fixtures/secret-*` files are deliberate DUMMY placeholders for the guard tests — never replace them with
  real values.
- Beginner-readable YAML and scripts with why-comments; named values, not magic strings.
- **CI never deploys.** Git is the desired state; only a merge to `main` changes what runs.

## Checks & build
- Run the checks: `bash scripts/run-tests.sh all`.
  - On the laptop/CI the expected result is **exit 3** with a `NOT DEPLOYABLE YET: N gates PENDING` summary — the
    placeholder digests and Action SHAs that only the Mac or CI can finish. That is correct, not a failure.
  - **Exit 0** means every gate passed (digests + Action SHAs pinned). **Exit 1** means a check is broken.
- On the Mac, with the pinned tools: `bash scripts/build-all.sh --bless` writes the golden render files
  (see `docs/bootstrap.md`).

## This is the Mac — cluster commands run HERE
Every `kubectl`/minikube/Argo command in this repo is for the Mac, never the work laptop. Reach the game and Grafana
on loopback only:
```bash
bash scripts/play.sh                 # port-forward harbour; open https://localhost:8443 (Safari for the demo)
kubectl -n gf-observability port-forward --address 127.0.0.1 svc/grafana 3000:3000
```
Open Grafana at `http://127.0.0.1:3000` (an IP, not `localhost`, to avoid the game's HSTS upgrade).

## Encryption note (ADR-0019)
The encrypted channel is an app-layer feature of game-api + the browser; harbour only forwards it. harbour must
pass `X-Secure-Session` through untouched and allow a body of **at least 2 KB** on `/api/`, and route
`/api/secure/handshake`. The harbour config itself lives in the **web** repo's image; this repo must not strip or
size-trip those requests. Confirm with the harbour checks during bring-up.
