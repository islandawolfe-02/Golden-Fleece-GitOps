# ADR 0011: A new deploy repo for P5 (Kustomize-native, app-of-apps)

- Status: **Accepted** (owner, 2026-11-28) for the new repo and the decisions in "Decision record 2026-11-28" below. The sub-decision "app repo layout" is **Accepted: option 2, three repos** (owner, 2026-11-28, "as done in iHUB"). Repo names (owner, 2026-11-28): `Golden-Fleece-GitOps`, `Golden-Fleece-Quest-Web`, `Golden-Fleece-Quest-Services`.
- Date: 2026-11-28
- Relates to: ADR 0001 (Image Updater, addendum M2), ADR 0003 (extra namespaces and NetworkPolicies), ADR 0005 (NetworkPolicy, TLS Secret), ADR 0009 (Fluent Bit sidecar)

## Context
P5's desired state was planned as an extension of `ARGO-CD-GitOPS-Deployments`. That repo is shared with P1 and its design is built for the classroom flow: a Python renderer writes `resources.json` (a Kubernetes `List`), records and bootstrap files; an ownership guard and a fixed AppProject whitelist (ConfigMap, Service, Deployment, Pod, ReplicaSet, PVC; `render_stack.py:17`) limit what can be created; three namespaces per installation; P1 records must stay byte-identical. Extending it for P5 needs: a Kustomize source for Image Updater (ADR 0001 verify items 1 and 5), a `NetworkPolicy` kind (ADR 0005), two more namespaces (ADR 0003), a `tls_secret_name` key and a `sidecars` key (ADR 0005, 0009), and a protected-branch flow, all without breaking P1. That is a lot of renderer and guard change to a repo whose code the owner would then need to explain live, and it must stay safe for P1.

## Options
1. **Extend the old repo** (the status quo of ADR 0001's original plan). Keeps one repo and the prepared guard and tests. Cost: every P5 need above changes shared code; P1 byte-identity and the renderer clobbering `images:` stay problems; a JSON `List` is harder to read than YAML files.
2. **A new deploy repo for P5, Kustomize-native plain YAML** (proposed). `base/` per component, one overlay per installation, an app-of-apps root. The old repo stays for P1 only.
3. **A `p5/` directory inside the old repo.** Shares CI and the guard, so a P5 mistake can break P1 checks; the same shared-code problem in a smaller form.
4. **Manifests in the P5 app repo.** Rejected: it breaks "app source and deployment state in separate repos", and Image Updater write-back would commit into the app repo that CI builds from (a loop).
Skipped, one line: Helm charts (templates are harder to read line by line than plain Kustomize); a Python renderer in the new repo (the point is to have none); ApplicationSet (generators add a layer to explain; the root app with a few files is enough).

## Trade-offs
| | 1 Extend old repo | 2 New repo | 3 Directory in old repo |
|---|---|---|---|
| P1 risk | shared code changes | none (P1 untouched) | CI and guard shared |
| Readability for the walkthrough | JSON `List` plus renderer | plain YAML, no generator | mixed |
| Image Updater fit | needs Kustomize shim and `images:` protection | native | shim needed |
| One-time cost | renderer and guard work | write the repo, new bootstrap | both |
| Two repos to look after | no | yes (small, P1 one is frozen) | no |
| NetworkPolicy, extra namespaces, sidecars | new renderer and guard features | just YAML | same as 1 |

## Design (proposed)
Repo name: **owner decision** (placeholder here: `<p5-deploy-repo>`).

```
<p5-deploy-repo>/
  bootstrap/              applied once by hand: Namespaces, AppProject p5, root Application
  apps/                   children of the root app: one Application per namespace or component
  base/
    frontend/             NGINX + React image, Fluent Bit sidecar container, its ConfigMap, emptyDir, TLS Secret reference
    backend/              API (and hint service), PVC, Deployment (Recreate), migrate initContainer
    egress/               gateway Deployment, Service, ConfigMap (ADR 0003)
    external/             simulated model Deployment, Service (ADR 0003)
    observability/        Loki, Grafana
    network-policies/     default-deny and allow rules, one file per namespace
  overlays/
    <installation>/       one directory per installation, one kustomization per component (namespace, images, replicas)
  scripts/                digest and platform check, policy check (small, with tests)
  .github/workflows/      validate.yml (pinned Actions)
```
- **Kustomize-native.** Each `base/<component>` is a handful of plain YAML files (Deployment, Service, ConfigMap) plus `kustomization.yaml`. The overlay sets the `namespace:`, the `images:` entries (digests) and resource patches. Namespace names are literal in the overlay; a second installation means copying an overlay. Shortcut: no variables, because Kustomize has none; upgrade to a component or generator only if installations multiply.
- **App-of-apps.** One root Application (`p5-root`, project `p5`) reads `apps/` on `main`. Children: one per namespace or component, each pointing at `overlays/<installation>/<component>`. Sync waves, lowest first: network policies -1 (applied together, so default-deny and its allow rules land in one sync), observability 0, external 1, egress 2, backend 3, frontend 4 (Argo health gates each wave; verify that the pinned Argo CD version waits on child Application health). Automated sync, `selfHeal: true`, `prune: false`. The PVC is never pruned.
- **Image Updater write-back target.** Each overlay component's `kustomization.yaml` `images:` section (or the updater's own override file; settings by annotation or custom resource are an ADR 0001 verify item). Branch `image-updates`; `main` protected (PR, passing CI, owner review).
- **NetworkPolicies** as plain YAML in `base/network-policies/` (ADR 0003 and 0005). The AppProject whitelists `networking.k8s.io/NetworkPolicy`.
- **TLS Secret** (ADR 0005): referenced by name in the NGINX Deployment volume, created by hand on the Mac after the first sync. No any Kubernetes Secret object (a manifest whose kind is Secret) in Git; CI fails if one appears. The deploy-key Secret for Image Updater is also by hand.
- **Fluent Bit sidecar** (ADR 0009): a second container in the NGINX Deployment plus ConfigMap and `emptyDir`, as plain YAML. The old `sidecars` renderer key is not needed.
- **AppProject `p5`**, scoped to the P5 namespaces only: destinations are exactly the five namespaces (`-frontend`, `-backend`, `-egress`, `-external`, `-observability`) plus `argocd` for the child Applications; source repo is this repo only; namespaced kinds whitelisted: ConfigMap, Service, Deployment, PVC, NetworkPolicy, ServiceAccount (if needed), and Application in `argocd`; **no cluster-scoped kinds**. Namespaces are created by the one-time bootstrap (hand-applied), so Argo needs no right to create namespaces (recommended). Option: allow `Namespace` in the project so Argo creates them; cost: the project can then create any namespace, and Argo cannot restrict Namespace by name.
- **Guarding the project boundary.** An Application in `apps/` could name another project. Argo does not forbid that, so the CI policy check fails a PR if any Application in `apps/` has a project other than `p5` or a destination outside the five namespaces. This replaces the old ownership guard with one small tested script.
- **CI (`validate.yml`, runs on every PR, pinned Actions, read-only token):** `kustomize build` of every overlay; kubeconform-style schema validation of the output; the digest and platform check (each `@sha256` exists for linux/amd64 and linux/arm64; the idea of `validate_platforms`); the policy check above; no any Kubernetes Secret object (a manifest whose kind is Secret); no image without a digest. Tool versions pinned and each scanned (`pending scan (needs network: Mac or CI)`). CI never touches the cluster.
- **Image Updater install (D, still open).** (i) A pinned release manifest, vendored in this repo and applied once by the bootstrap. (ii) An Argo Application managed by the root app (**the parent now suggests (ii)**: there is no legacy parent to widen). Honest caveat for (ii): the controller's install may carry cluster-scoped kinds (a CRD, ClusterRole); if so it needs a separate small AppProject (`p5-platform`) that allows only those kinds from the one pinned upstream source into `argocd`, so `p5` stays namespace-only. Verify the manifest contents for the pinned version (needs network) before choosing.

## Decision (proposed)
Option 2. The owner decides; also the repo name, and the Image Updater install method (ii or i).

## Consequences
- **The old repo stays for P1 only, untouched.** The P1 byte-identical records, the shared-code constraint and the Kustomize shim no longer apply to P5. Everything in ARCHITECTURE.md about the old deploy repo's P5 changes (M5b, `tls_secret_name`, `sidecars`, NetworkPolicy kind in the old whitelist) is marked P1-only or superseded.
- **The already-sent branch `p5-deploy-prep`.** Options: (i) merge only the P1-safe hygiene fixes (F1 path fix, push retry, pin script, tests) and drop the P5 stack parts (`render_stack.py`, `projects/p5-game.json`, the `setup-mac.sh` P5 path); (ii) merge it as is; (iii) do not merge it. **Recommendation: (i)**: P1 keeps the hygiene wins, and no P5 code sits in a repo that will not deploy P5. Owner decides; the audit agent would do the cut.
- **New one-time bootstrap** on the Mac, replacing the old `setup-mac.sh` path for P5: apply `bootstrap/` (namespaces, AppProject, root app), then create the TLS Secret and the deploy-key Secret. After that, every change is a PR. Without ADR 0011 the first deploy needed a manual `deploy-stack.yml` run; here the first digests are one reviewed PR to the overlay.
- **Two repos, one Argo.** Separate AppProjects keep them from overlapping. Check once on the Mac that the old ownership guard does not reject or reclaim the new project and Applications, and that the new namespace names do not collide with the old reserved names and ports (blocked: Mac).
- **Memory:** no new pod from this ADR (the root app is not a pod). The extra namespaces from ADR 0003 add pods; see section 8.
- **P5 deploy tests** move into this repo: overlays build, policy check passes and has one failing fixture per rule (RED then GREEN), digest check has one failing fixture (missing platform).
- **Evidence:** the old repo's classroom evidence stays valid for P1 and the basic GitOps baseline; P5 evidence comes from this repo.
- Cost: write and defend one more repo; the owner needs to confirm the facilitator accepts the deploy repo changing for P5 (Q29).

## Decision record 2026-11-28 (owner decisions, batch 2)
The text above is kept as written (history). Where it says "Proposed", "recommended" or "options", this section is what the owner decided. Where it conflicts, this section wins.

1. **Option 2 accepted: a new P5 deploy repo.** Name: TBD (the parent is proposing names).
2. **The `p5-deploy-prep` branch of the old repo is ABANDONED, not merged** (this settles the "already-sent branch" bullet: neither (i), (ii) nor (iii) of that bullet is a merge; the branch and `p5-deploy-prep.bundle` are history only). Everything the branch added for P5 is obsolete: the P5 stack path, `deploy-stack.yml`, `render_stack.py`, `projects/p5-game.json`, the guard and RBAC changes, and the old `setup-mac.sh` path. The P1-safe hygiene fixes (F1 path fix, push retry, pin script) are not carried by this decision; whether to redo them in the old repo is a separate P1 matter, not a P5 one.
3. **Fresh cluster.** minikube is recreated at about 4.5 GB / 4 CPUs with `--cni=calico`; Argo CD is reinstalled from scratch (exact version `TBD (blocked: network)`, scan `pending scan (needs network: Mac or CI)`). P1 is gone from this cluster, so there is no old guard, no old `cd-bootstrap` parent and no collision to check (Q33 is moot). The bootstrap of the new repo, in order: (a) install Argo CD, (b) create the namespaces and the hand-made Secrets (TLS, deploy key), (c) apply the root Application. Everything after that is a PR.
4. **Image Updater is an Argo Application** managed by the new repo (install method (ii) from the Design section; Q24 closed). It needs a small `p5-platform` AppProject only if its install carries CRDs or cluster-scoped kinds. **Verify** against the pinned release manifest (needs network): the parent's expectation is that it does (a CRD and a ClusterRole), so plan for `p5-platform`, allowing only those kinds from the one pinned upstream source into `argocd`, with `p5` staying namespace-only. Bootstrap order caveat: the Application that installs the CRD must sync before any resource that uses the CRD (sync wave, verify).
5. **Deploy key rotation: every 90 days, or immediately on a leak.** Rotation is by hand: make a new key, replace the GitHub deploy key and the cluster Secret, then delete the old key; record the date in the run notes. Leak means the same steps at once, then check the branches for commits the key wrote.
6. **The repos go private after the demo.** Two separate things (package visibility is set apart from repo visibility; verify in the GitHub docs, needs network):
   - Argo then needs a read credential for the deploy repo: a repository Secret created by hand in `argocd` (read-only deploy key or token; never in Git). The Image Updater already uses its write deploy key. Prefer one read-only key for Argo and one write key for the updater (least privilege).
   - If the GHCR packages also turn private, every pod namespace needs an `imagePullSecret` (created by hand, a read-only token scoped to read packages), and the Image Updater needs registry credentials too. If the packages stay public, no pull Secret is needed. Decide package visibility on its own, at the time.
   - Do the switch and a full sync on the Mac before the live demo, not after.
7. **The log sidecars mount the log `emptyDir` read-only** (NGINX edge pod and egress gateway pod). Only NGINX writes it. Fluent Bit tails the file and keeps its own position database elsewhere (a small separate writable `emptyDir`, or none), because a read-only log mount cannot hold it. Verify on the Mac that Fluent Bit starts and ships with this mount (`TBD (blocked: Mac)`).
8. **The facilitator allows microservices and a second deploy repo** (owner-reported; no file evidence, keep the facilitator's written answer if there is one). Q29 is answered; keep the evidence.
9. **Service split B accepted** (`game-api`, `session-store`, `hint`). Recorded in ARCHITECTURE.md 17.3; no separate ADR (it is reversible to split A by a Git change, though costly in code; the owner may ask for one).

### Sub-decision: app repo layout (settled by the owner, 2026-11-28: three repos, see below)
Context: the P5 app code is a React frontend plus three C# services, each built into its own image (one image per component, pinned by digest in this deploy repo).

| Option | Repos in total | Pros | Cons |
|---|---|---|---|
| 1. **App monorepo + deploy repo** (proposed by the parent) | 2 new | one PR can change the frontend and a service together; one CI workflow builds one image per service (a build per folder); one release tag and one `release` retag for all images; one place for the vulnerability gate and Dependabot; simplest rollback story (one version number) | one workflow is bigger (a per-service build matrix); a frontend-only change still tags a release for every service unless the workflow skips unchanged folders (limit: rebuild all at the demo scale is cheap) |
| 2. **Separate frontend repo and backend repo + deploy repo** | 3 new | each repo is small; independent versions | two release tags and two rollback workflows; cross-repo changes need two PRs; the Image Updater must follow two tag streams; more to explain live |

Skipped: one repo per service (4 app repos: too much overhead for one owner), a single repo holding app and deploy files (breaks "app source and deployment state in separate repos"; ADR 0011 option 4).
Recommendation (parent, not a decision): option 1. Cost to reverse: moderate (splitting a monorepo later is a `git filter-repo` job, plus new tags and new image names). Status of this sub-decision: **Proposed**.

## Addendum 2026-11-28: repo names (the text above is not rewritten)
The owner named the three repos: `Golden-Fleece-GitOps` (this deploy repo), `Golden-Fleece-Quest-Web` (frontend: React build and the NGINX image) and `Golden-Fleece-Quest-Services` (the three C# services, one image each). Naming two app repos is option 2 of the app-repo-layout sub-decision (separate frontend and backend repos, three in total). The sub-decision's status line above still says Proposed; the owner can mark it accepted. Consequences of option 2, already in its trade-off table: two release tag streams for the Image Updater to follow, two `rollback` workflows, two Dependabot and vulnerability-gate setups, and the contract between the repos is `api-endpoints.md`.

Editorial note (2026-11-29): the literal Kubernetes field text for a Secret manifest was reworded in this ADR, with no change of meaning, so the copy kept in the deploy repo does not trip that repo's own no-secrets guard.
