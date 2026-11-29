# ADR 0001: Deploy route for P5: Argo CD Image Updater with promotion controls

- Status: **Accepted** (owner, 2026-11-28): option 2, Argo CD Image Updater, with the controls (a) to (c) below. The P1 dispatch route stays unchanged. Still open: Image Updater version, digest and scan (`pending scan (needs network)`), the install method (owner choice, recommendation below), and the checks marked "verify".
- Date: 2026-11-28
- Supersedes: the earlier Proposed text of this ADR (option 1, dispatch route for P5). Nothing was built from it.

## Context
P5 must reach the owner's minikube on a MacBook Air M2. GitHub-hosted runners cannot reach the laptop. The app repo is public. The deploy repo (`ARGO-CD-GitOPS-Deployments`) has a receiver `deploy-stack.yml` (used by P1), a renderer, a parent Argo Application and an ownership guard. The child Application for a P5 stack is a plain **directory** source: `directory: {include: resources.json}`, `targetRevision: main` (`render.py:196-198`), automated sync with `prune: false`, `selfHeal: true` (`render.py:200`).
The owner does not want a dispatch token (`CD_DISPATCH_TOKEN`) in the P5 app repo, and wants tight control over what is promoted.

## Options
1. **Dispatch route (the existing P1 route).** The app repo pushes images, then dispatches `deploy-stack.yml` with a token; the deploy repo renders and commits to `main`.
2. **Argo CD Image Updater (chosen).** A controller in the cluster watches GHCR, and writes the new image to Git; Argo pulls it. The app repo holds no deploy credential.
3. **Self-hosted runner on the Mac applying with `kubectl`.** Rejected: a public-repo PR could run code on the Mac, it bypasses Argo and Git history, and there is no drift correction.
4. **Classroom `release.py` only.** No Argo; weak GitOps evidence. May still produce the labelled baseline evidence.
Skipped, one line: Flux image automation (a second GitOps engine on a 3 GB cluster), a Renovate or Dependabot bot opening digest PRs (an option for later, not designed here).

## Trade-offs
| | 1 Dispatch | 2 Image Updater | 3 Self-hosted runner |
|---|---|---|---|
| Credential in the app repo | `CD_DISPATCH_TOKEN` | none | none, but a runner on the Mac |
| Credential in the cluster | none | one SSH deploy key (write to the deploy repo only) | the kubeconfig |
| Extra pod on the 3 GB cluster | none | one controller in `argocd` (limits `TBD (measure)`) | the runner |
| Deploy repo change | none | P5 stack path becomes a Kustomize source (verify below) | none |
| Public-repo PR can run code on the Mac | no | no | yes |
| Goes through Argo and Git history | yes | yes (via a branch and a PR) | no |
| Easy to explain | yes | harder (diagram 4.4, paragraph below) | yes |

## Decision (accepted 2026-11-28)
Option 2, with these controls. Each is a decision unless it says "option".

**Control over what is promoted**
- **(a) Promotion is a deliberate act.** The P5 app repo's CI tags an image `vMAJOR.MINOR.PATCH` only when the owner publishes a GitHub release (from a tagged, reviewed commit on `main`, after the tests and the vulnerability gate pass). Every other build is tagged `sha-<commit>`. Image Updater ignores `sha-` tags through an allow-tags regex that matches only release versions, for example `^v[0-9]+\.[0-9]+\.[0-9]+$` (so `-rc` and `sha-` tags never match; exact regex `TBD`, tested).
- **(b) The digest is pinned in Git, not the tag.** Tags in GHCR are mutable, so the commit must record `@sha256:...`. **Verify against the Image Updater docs for the pinned version (needs network):** I recall that the `semver` strategy writes the tag, and the `digest` strategy follows the digest of one mutable tag. If semver cannot write a digest, the fallback is: the release workflow also moves one mutable tag (for example `release`), only on a published release, and Image Updater uses the digest strategy on that tag; the `vX.Y.Z` tag is still pushed for humans. Decide after the Mac test; either way the PR shows a digest.
- **(c) Write-back goes to a separate branch** (for example `image-updates`), never `main`. Branch protection on `main` requires a PR with passing CI checks and the owner's review comment before merge. Argo tracks `main` only, so nothing reaches the cluster until the merge. Verify by test that the deploy key is refused when it pushes to `main`; keep the output as failure evidence.
- **Option, not decided: auto-merge after CI** for full automation. It removes the owner's review comment, so criterion 6's review evidence would move to the release itself. Not chosen now.
- Reviewing the PR: check that the digest equals the one the P5 release workflow printed for that release. This is the human step that catches a retagged or foreign image.

**Git credential in the cluster**
- An **SSH deploy key** with write access to the deploy repo only, created by hand on the Mac as a Secret in `argocd` (never in Git, the same pattern as the TLS Secret, ADR 0005). Rotation note: rotate when the owner suspects exposure, and at least once per project phase (period is the owner's choice); rotating means a new key in GitHub, a new Secret, then removing the old key. Because `main` is protected, a leaked key cannot change what Argo deploys; it can only push to unprotected branches such as `image-updates`, which Argo ignores until a reviewed merge.
- GHCR images are public, so the updater needs no registry credential.

**Extra component**
- One controller pod in `argocd`, with tight limits (`TBD (blocked: measure with kubectl top on the Mac)`; the 3 GB total is re-checked before it ships, section 8). Version and digest: `pending scan (needs network: Mac or CI)`.
- **Install method (owner choice).**
  - (i) A pinned release manifest, vendored into the deploy repo and applied once by `setup-mac.sh`. Simple, no change to the parent AppProject, the same kind of admin step as the TLS Secret. Less GitOps: the controller itself is not reconciled by Argo.
  - (ii) An Argo Application in the deploy repo. More GitOps, but the parent AppProject would need wider permissions (the controller manifest has cluster-scoped kinds and a CRD), which loosens the ownership guard.
  - **Recommendation: (i)**, because it widens no permission. Upgrade to (ii) only if the owner wants the controller itself under GitOps.

**Verify before building (all need network; "verify against the Image Updater docs for the pinned version")**
1. **Kustomize or Helm only.** I recall that Image Updater updates only Applications whose source is Kustomize or Helm, not plain directory sources. The P5 stack child Application is a directory source today, so the P5 stack path needs a `kustomization.yaml` listing `resources.json` plus an `images:` section (or the write-back target file the updater uses). Open sub-question: whether Kustomize accepts `resources.json` (a `v1 List`) as a resource; if not, the renderer must write one object per file. The P1 foundation path stays a directory source and its records stay byte-identical (`render.py:182` writes both shapes, so the change must apply to the P5 shape only).
2. **Configuration style.** Whether the pinned release is configured with Application annotations (`image-list`, update strategy, allow-tags, write-back method, git branch: names to be confirmed) or with a newer `ImageUpdater` custom resource. This changes where the settings live (the child Application JSON from the renderer, or a separate manifest).
3. **Existing write-back branch.** What the updater does when `image-updates` already exists and `main` has moved (after a merge or a rollback).
4. **Who opens the PR.** I believe the updater only pushes the branch. Then the owner opens the PR by hand (recommended: it is the deliberate gate), or a small workflow in the deploy repo opens it on push to `image-updates` (it touches no cluster). Confirm.
5. **Renderer clobbering.** A later render of the P5 stack must not overwrite the `images:` section the updater maintains.

**Bootstrap.** The first deploy needs a stack record rendered once with the initial digests: the owner runs `deploy-stack.yml` once from the deploy repo's Actions page (the owner supplies the `images` input; no token in the P5 repo), or renders on the Mac. After that Image Updater takes over. `CD_DISPATCH_TOKEN` is removed from the P5 design (P1 keeps its own).

**In plain words (for the walkthrough).** The owner publishes a release in the P5 repo. CI builds the image, tests it, scans it and pushes it to GHCR with a version tag. A small controller inside minikube checks GHCR now and then, sees a new version tag, and writes the image's digest into a branch of the deploy repo using a key that can write only to that repo. The owner reviews the pull request, CI checks it, and the owner merges to `main`. Argo CD, which watches `main`, then applies the change. Nothing outside the cluster ever reaches in, and nothing reaches `main` without a review.

## Consequences
- Manual steps on the Mac: `scripts/setup-mac.sh` (once, and after guard or profile changes), the TLS Secret (ADR 0005), and the deploy-key Secret (new). Protect `main` in the deploy repo (owner, GitHub settings).
- Deploy-repo change, added to the deferred pass: P5 stack path as a Kustomize source; controller install (option i or ii); updater settings; tests (RED then GREEN) that a P5 profile renders a `kustomization.yaml` and that a P1 profile still renders byte-identical records.
- P5 app repo change: a publish workflow that tags `sha-<commit>` on every build and `vX.Y.Z` only on a published release after tests and the vulnerability gate, both platforms (amd64 and arm64); it prints the digest. No dispatch step.
- Promotion latency: the updater polls GHCR (interval `TBD`), so a release reaches the PR after minutes, not seconds. Merging is the owner's step.
- Rollback is a Git commit: revert the merge on `main` (or merge a PR pinning the previous digest). The updater may then propose the newer release again on its branch; that is harmless until someone merges. To stop it, tighten the allow-tags rule or pause the updater by a Git change. Never edit the live cluster.
- Failure modes and threats are in ARCHITECTURE.md sections 9 and 10. Updater down: no new promotions, the running app is unaffected.
- Supply chain: updater image, `kustomize` behaviour and Fluent Bit are scanned in CI or on the Mac: `pending scan (needs network)`. No NuGet or npm package is added.
- The route must be re-confirmed if verify items 1 or 2 fail (for example, if Kustomize cannot load the renderer's output).

## Addendum 2026-11-28: mitigations for the Image Updater caveats (the Accepted decision above is not rewritten)
Status of this addendum, part by part:
- **M1 (moving `release` tag plus digest strategy): ACCEPTED** by the owner on 2026-11-28, "as the basis of the accepted rollback". It supersedes control (a) and the fallback in control (b) above for P5 only.
- **M3 (rollback workflow and expand-then-contract rule): ACCEPTED** by the owner on 2026-11-28, with one decision: the retag tool is **`docker buildx imagetools create`**, not crane (the `crane tag` alternative below is dropped). Pinned version and scan: `pending scan (needs network: Mac or CI)`.
- **M2 (old repo and Kustomize): stays tied to ADR 0011** (ADR 0011 accepted by the owner, 2026-11-28).

**M1. Digest pinning through a moving `release` tag.**
- CI moves the tag `release` **only** when the owner publishes a GitHub release, after tests and the vulnerability gate. Every other build keeps `sha-<commit>`. The `vX.Y.Z` tag is still pushed for humans.
- Image Updater uses the **digest** strategy on `release` and writes the resolved `@sha256:...` into Git. This is the fallback that control (b) already named. It replaces the allow-tags regex of control (a): the only tag the updater follows is `release`. Verify against the docs for the pinned version (needs network): that the digest strategy writes the digest into the Kustomize `images:` entry, and what happens to the branch when the digest changes twice before a merge.
- New check on the deploy-repo PR (CI): the digest exists in the registry for **linux/amd64 and linux/arm64** (the idea of `validate_platforms`, `render.py:58` in the old deploy repo; in the new repo, ADR 0011, it is a small script with its own tests). Optional stricter check, recommended: the PR digest equals what `release` points to now, so a stale proposal fails CI.
- Why: the tag can still be moved by anyone with GHCR write access, so the human step stays: compare the PR digest with the one the release workflow printed.

**M2. Shared P1 code and Kustomize.** Solved by ADR 0011: a new deploy repo with Kustomize-native YAML. There is no JSON `List`, no renderer to clobber the `images:` section, and no byte-identical P1 constraint. Verify items 1 and 5 above fall away for P5; items 2 to 4 (annotations or `ImageUpdater` resource, existing write-back branch, who opens the PR) stay open.

**M3. Rollback and re-proposal (expanded 2026-11-28; ACCEPTED by the owner 2026-11-28; tool: `docker buildx imagetools create`).**

*The problem.* The digest strategy watches the `release` tag. Say v1.3 is bad and the owner reverts `main` to the v1.2 digest. The `release` tag still points at v1.3, so Image Updater sees a difference from `main` and writes v1.3 to `image-updates` again, which re-opens or updates the PR. Nothing deploys without a merge, but the proposal is noisy and one careless merge re-deploys the bad build.

*The fix.* Treat the registry `release` tag as the **intended release**. Main and the registry must agree.
- **Rollback = a manual `rollback` workflow in the app repo** with a `version` input (for example `v1.2.0`). It resolves that version's digest, checks it is the same on both platforms, and retags `release` to it with `docker buildx imagetools create` (decided; pinned version `TBD`, scan pending). Image Updater then proposes v1.2 on `image-updates`, a PR opens, the owner merges, Argo deploys v1.2.
- **Roll forward:** cut v1.3.1 instead. Same path as any release.
- **Emergency path (fastest):** a direct revert PR on `main` (or a PR pinning the old digest), merged at once. **Then** retag `release` to v1.2 and close the stale PR. Skipping the retag brings the noisy re-proposal back.
- **Audit:** a retag is not a Git change. The trail is (1) the `rollback` workflow's run record (who, when, from digest, to digest; the workflow prints both and writes them to the run summary) and (2) the deploy-repo PR that shows the digest change. The workflow input is limited to a version that already exists as a `vX.Y.Z` tag.
- **Honest limit:** anyone with GHCR write can also move `release`. The control is the PR gate (digest compared with the run summary) and no auto-merge.
- **Data (acceptance 6):** an image rollback never rolls back the database (the PVC is kept, prune off). So **migrations must be backward-compatible (expand then contract)**: a release may add columns or tables but must not drop or rename what the previous release reads; a later release removes the old shape once no rollback target needs it. Rule for the backend agent: v(N-1) must run against the schema of v(N). Test: roll back one version with the newer schema in place, and GET the stored game.

```mermaid
sequenceDiagram
  participant O as Owner
  participant AR as App repo rollback workflow
  participant REG as GHCR release tag
  participant IU as Image Updater
  participant DR as Deploy repo
  participant AC as Argo CD
  participant K as minikube
  O->>AR: run rollback with version v1.2.0
  AR->>REG: read digest of v1.2.0, check amd64 and arm64
  AR->>REG: retag release to that digest
  AR->>AR: run summary records who, when, from v1.3 digest, to v1.2 digest
  IU->>REG: poll release, digest changed
  IU->>DR: write v1.2 digest to branch image-updates
  O->>DR: PR gate: CI, digest check, compare with run summary, merge
  AC->>DR: pull main
  AC->>K: deploy v1.2 (PVC kept, backward-compatible schema)
  Note over REG,DR: main and the registry agree again, no stale PR
```

- Test (RED then GREEN, on the Mac): publish a bad test release, merge, roll back with the workflow, see v1.2 proposed (not v1.3), merge, check the stored game survives. Also RED: revert `main` only, and keep the output showing the re-proposal of v1.3; then retag and see it stop.
