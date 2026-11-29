# ADR 0005: HTTPS for the APIs

- Status: **Accepted** (owner, 2026-11-28): option (a)
- Date: 2026-11-28 (proposed and accepted the same day)

## Context
The owner wants the APIs served over HTTPS. Today everything is plain HTTP: the browser reaches components by
`kubectl port-forward` on localhost, and services call each other at `http://<name>.<ns>.svc.cluster.local:<port>`
(`render_stack.py:152-155`). The deploy repo has no Secret support ("Existing renderer does not implement Kubernetes
Secrets", `deploy_repo.md` line 286), no Ingress or TLS, and no NetworkPolicy. Hard rule from GitOps: no secret material
(private keys, certificates with keys, tokens) in Git. NGINX (ADR 0002 Accepted 2026-11-28) is the natural TLS endpoint.

## Options
- **(a) TLS terminated at NGINX with a local CA from mkcert.** mkcert's root CA is trusted by the Mac browser. The leaf
  certificate and key are stored as a Kubernetes Secret created by hand on the Mac, in the frontend namespace. Never in Git.
- **(b) cert-manager with a self-signed ClusterIssuer.** Adds cert-manager pods and CRDs to a 3 GB cluster; the
  `ClusterIssuer` is cluster-scoped, outside what the child AppProject may create (`render.py:191`); the browser does not
  trust the issuer by default.
- **(c) Sealed Secrets.** Encrypted Secret in Git, decrypted by a controller. A controller pod and CRD for one certificate.
- **(d) End-to-end TLS or mTLS between services** (a Kestrel certificate per service, or a service mesh). Strongest, but
  too heavy for 3 GB and hard to explain line by line.

## Trade-offs
- (a): smallest and clearest, adds no pods, trusted lock icon. Costs: one manual Mac step, manual renewal, and it is not GitOps-managed.
- (b), (c), (d): more pods, CRDs or dependencies for little gain on a single-user laptop cluster.

## Decision
**Accepted by the owner on 2026-11-28: option (a).**
- HTTPS ends at NGINX with an mkcert certificate for `localhost` and `127.0.0.1`.
- The Kubernetes TLS Secret is created on the Mac (`kubectl create secret tls ...` in the NGINX namespace, after Argo has
  created that namespace) and is never in Git. The mkcert root CA key never leaves the Mac.
- Inside the cluster traffic is plain HTTP, restricted by a NetworkPolicy.
- mTLS or a mesh is a recorded later upgrade (too heavy for 3 GB).
- This is the one deliberate non-GitOps step in the design (a secret). Upgrade path: Sealed Secrets or External Secrets.

HSTS: `Strict-Transport-Security` at NGINX with a short `max-age`, no `includeSubDomains`, no `preload`. Browsers scope HSTS to
the host name and ignore the port, so on `https://localhost:<port>` it would force HTTPS on every other `http://localhost:<port>`
port-forward in that browser (Grafana on 3001, Loki, other installations, the P1 demo). Exact value: `TBD (owner decision)`.

## Consequences
- **Secret is not Argo-managed**, so `Secret` does NOT go into the AppProject whitelist, and the guard's RBAC needs no Secret access.
- **Renderer change (small):** one optional profile key (name proposed: `tls_secret_name`) on a component. When set, the
  renderer adds a read-only Secret volume and mount to that component's pod. Mount path: `TBD (pending deep dive)`.
- **Ordering (runbook):** sync creates the namespaces and the NGINX pod; the pod waits in `ContainerCreating` until the Secret
  exists; the owner creates the Secret; the pod starts. Runbook order: first sync, create Secret, check pod Ready.
- **NetworkPolicy is a new managed kind.** `networking.k8s.io/NetworkPolicy` must be added to: the AppProject whitelist
  (`STACK_KINDS`, `render_stack.py:17`; `render.py:24`), the guard's RESOURCES and RBAC, and the renderer (new manifests).
  `scripts/setup-mac.sh` must then be re-run. Enforcement depends on the minikube CNI; whether the Mac's CNI enforces it is
  `TBD (blocked: Mac check)`. Changing the CNI restarts the owner's cluster, which is the owner's call. Until verified, the
  policy is declared but not proven, and the document must say so.
- Port-forward: the browser opens `https://localhost:<local port>`.
- No secret material in Git, in a ConfigMap (`environment` values are public, `deploy_repo.md` line 286) or in an image.
- Failure test: delete the Secret (or let the certificate expire) on a test installation and record what happens (not Ready,
  or the old pod keeps serving during a rollout).
- Supply chain: mkcert is a Mac-side tool, not shipped in an image. Its version and any advisory check: `pending scan (needs network)`.

## Addendum 2026-11-28: mTLS upgrade path through Istio ambient (note only; the decision above is not rewritten)
If the owner accepts Istio ambient in ADR 0003 (still Proposed), ztunnel gives **automatic mTLS between all meshed pods** with no per-service certificates. That delivers the "mTLS later upgrade" named above, so option (d) becomes cheaper than this ADR assumed. What does not change: browser HTTPS still ends at NGINX with the mkcert Secret (option a), and the Secret stays out of Git. Open: which namespaces are meshed, and the RAM cost (ARCHITECTURE.md section 8). On an 8 GB Mac, no Istio, so no mesh mTLS. Verify on the Mac (blocked).

## Consequences added 2026-11-28 (owner-directed addition; the decision above is unchanged)
- **Dependency:** this decision assumes NGINX at the edge (ADR 0002 Accepted 2026-11-28). If NGINX is ever replaced, HTTPS needs another terminating component and this ADR must be superseded by a new one.
- **NetworkPolicy may not be enforced.** minikube's default CNI may not enforce NetworkPolicy; enforcement needs a policy-capable CNI (for example `minikube start --cni=calico`). Whether the Mac enforces it is `TBD (blocked: Mac check)`. The check is read-only to run: look at the CNI pods in `kube-system`, then curl the API from a throwaway pod that the policy should block (expect refusal).
- **Options, owner's call, nothing assumed:**
  1. **Accept "not enforced" as a documented limitation.** The policy is still declared and reviewed in Git, the document says it is not proven, and the in-cluster plain-HTTP risk stays (ARCHITECTURE.md section 10). No cluster change.
  2. **Recreate the cluster with Calico** after the owner approves. Switching the CNI on an existing minikube cluster most likely means deleting and recreating it. **That is DESTRUCTIVE:** target the Mac minikube cluster; blast radius is everything in it (Argo CD, every installation, all PVC data including game sessions and the other installations); not reversible; rollback is to rebuild from Git (`setup-mac.sh`, re-dispatch the digests) and re-create the Secret by hand, with PVC data lost unless copied out first. Calico also adds pods to a 3 GB cluster (cost `TBD (measure)`). This ADR does not authorise it, and no agent runs it.
  3. Skipped: another CNI such as Cilium (heavier), and a service mesh.
- Recommendation (owner decides): option 1 until the Mac check shows the real state; choose option 2 only if the owner wants the policy proven for the walkthrough.
