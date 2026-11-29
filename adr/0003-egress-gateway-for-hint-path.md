# ADR 0003: Enforced egress gateway for the hint path

- Status: **Accepted** (owner, 2026-11-28): option 1, NGINX egress gateway, with Calico NetworkPolicy enforcement. Option 5 (Istio ambient) is a **deferred future upgrade**: "adopt later; unlikely to fit on 8 GB". The Calico recreate and the memory numbers still need the owner's go-ahead and a Mac measurement. Sub-questions E1 and E3 stay open (follow-ups below).
- Date: 2026-11-28 (accepted 2026-11-28; the Mac is an 8 GB MacBook Air M2, owner-stated)
- Rewrites: the earlier Proposed text of this ADR (recommended "no gateway, timeout in the adapter"). It was never accepted, so a rewrite is allowed. The owner's direction on 2026-11-28 is an enforced egress gateway.
- Depends on: ADR 0005 (NetworkPolicy kind), ADR 0011 (new deploy repo, which can own the extra namespaces), ADR 0006 (the C# resilience policy)

## Context
The only outbound path in the system is hint service to the simulated model. Acceptance 4 needs a validated hint plus validation and timeout fallbacks. The owner wants the pattern a company uses for outside providers: backend code never calls a provider directly; it calls a gateway that owns the destination allowlist, the timeouts, the limits and the audit log.
A gateway is only real if nothing can go around it. Without a rule that blocks the direct path, it is a convention, not a control. So this ADR is about an **enforced** design, and enforcement needs a CNI that enforces NetworkPolicy (the ADR 0005 consequence; minikube's default may not; `minikube start --cni=calico` means a destructive recreate that is the owner's decision).

## Shape (proposed)
```
hint service (<prefix>-backend) --> egress gateway (<prefix>-egress) --> simulated model (<prefix>-external)
```
- The simulated model is its **own pod** in `<prefix>-external`, to mimic an outside provider. Whether the supplied hint server can run alone as an image with its `--hint-mode` switch (success, validation, timeout): `TBD (blocked: Week 5 package)`.
- The gateway has its own namespace so that policy, limits and logs can be read per namespace.
- Namespaces `<prefix>-egress` and `<prefix>-external` are two more than the renderer in the old deploy repo creates (three per installation). The new deploy repo (ADR 0011) owns them. If ADR 0011 is not accepted, this ADR needs a renderer change as well.

## Enforcement (NetworkPolicy, all in Git)
1. `<prefix>-backend`: default-deny egress for every pod. Allow only: DNS (kube-dns, port 53 UDP and TCP); hint service pod to the egress gateway Service (one port); in-namespace calls between the API and the hint service. The rest is **open question E1** below (the API pod pushes logs to Loki).
2. `<prefix>-egress`: ingress only from `<prefix>-backend` hint pods; egress only to the model Service in `<prefix>-external`, to DNS, and to Loki if a log shipper sidecar runs here.
3. `<prefix>-external`: default-deny ingress; allow only from the gateway pods. (Egress from the model: none.)
4. Rules use namespace and pod labels, never IP addresses.
5. Without enforcement the three demos in the evidence plan do not hold. If the Mac stays on a non-enforcing CNI, the honest label is "declared, not proven" and the bypass demo is dropped (ADR 0005, Q21).

## Gateway duties
| Duty | How (proposed) | Why |
|---|---|---|
| Destination allowlist | one route for the one allowed destination; every other path or host gets 403 and a log line | a hint call cannot become a general outbound proxy (SSRF) |
| Connect and read timeouts | named constants, shorter than the hint client's own timeout | gives the acceptance 4 timeout fallback: the gateway answers 504, the hint service falls back |
| No blind retries | gateway retries off; retry lives in one place only, the C# policy (ADR 0006) | retrying in two layers multiplies load on a model that is already slow |
| Rate limit (outbound) | request rate cap per source | a bug or loop in the hint path cannot flood the model |
| Size limits | request body cap at the gateway; response size cap in the C# client | a huge reply cannot fill the small pod's memory. Limit: NGINX has no simple response size cap, so that half sits in `HttpClient` |
| Request id | pass the incoming `X-Request-Id` through (checked for safe characters), create one if missing | one id from browser to model call in Grafana |
| Outbound audit log | JSON line per call: time, requestId, destination, status, duration, bytes; shipped to Loki | proof of what left the system, including the 403 |

## Tech options (owner decides; memory numbers are not measured, so none are claimed)
| # | Option | Memory | Features | CVE posture | Explainability |
|---|---|---|---|---|---|
| 1 | **NGINX as an explicit egress gateway** (parent recommends) | smallest of the real proxies; `TBD (blocked: measure on the Mac)` | allowlist by location, connect and read timeouts, `limit_req`, body size cap, request-id header, JSON log. No circuit breaker (it lives in C#). Not a CONNECT proxy: the hint service calls it by its Service name over plain HTTP | same product as the edge (ADR 0002), so one image line to scan twice; version and scan `pending scan (needs network: Mac or CI)` | easiest: same config language as the edge, about 30 lines |
| 2 | **Envoy** | heavier; `TBD (measure)` | circuit breaking, outlier detection, retries with budgets, rich metrics | frequent security releases; `pending scan` | verbose config (clusters, listeners, filters); hard to explain line by line |
| 3 | **Squid** as a true forward proxy; `HTTP_PROXY` set on the hint service (`HttpClient` honours it) | medium; `TBD (measure)` | ACL allowlists, the classic corporate forward proxy; handles CONNECT | long CVE history; the scan is **mandatory** and a high or critical finding rejects it | familiar to ops people; ACL syntax and CONNECT details take time to explain; proxy setting leaks into every outbound call of the process |
| 4 | **C# YARP egress service** | a .NET pod, so more than NGINX; `TBD (measure)` | everything in code, so it shows the most backend skill | NuGet package: needs `dotnet list package --vulnerable` and an ADR line | clear if the owner wrote it, but one more .NET pod and more code to defend |
| 5 | **Istio ambient mode** with Calico as the CNI (owner leaning, 2026-11-28; added, not yet decided) | see "Option 5 in detail" below; the cluster must be larger than 3 GB | L4 by ztunnel; L7 allowlist, timeouts and audit by an optional waypoint (Envoy); ServiceEntry plus AuthorizationPolicy; **automatic mTLS** between meshed pods | Istio publishes security bulletins regularly: pin a patched version and scan it; `pending scan (needs network: Mac or CI)` | hardest: four new parts (istiod, ztunnel, istio-cni, waypoint) and Istio CRDs |
| 6 | Cilium egress gateway | a different CNI, heavy | | | Rejected (Calico is the CNI choice) |
Skipped, one line: Linkerd and sidecar-mode Istio (higher RAM than ambient); a cloud NAT gateway (no cloud).

### Option 5 in detail: Istio ambient (owner leaning; Proposed)
- **Parts:** `istiod` (control plane); `ztunnel` (per-node L4 proxy, written in Rust); `istio-cni` (chained with Calico); optional **waypoint** proxies (Envoy) for L7 policy. Egress control: a `ServiceEntry` for the simulated model, a waypoint or an egress gateway, and an `AuthorizationPolicy`.
- **Benefit:** ztunnel gives automatic mTLS between all meshed pods, with no per-service certificates. This delivers the "mTLS later upgrade" of ADR 0005 (dated addendum there).
- **Cost:** the stock Helm request for istiod memory is high (about 2Gi in the stock values; **verify for the pinned version**) and must be lowered for a laptop. More moving parts, so harder to explain live. A waypoint is one more Envoy pod for the L7 duties (allowlist, timeouts, audit log) that NGINX does in about 30 lines. ztunnel alone is L4 only: it cannot return a 403 by path or set a read timeout.
- **NGINX stays the edge.** ADR 0002 (Accepted) is unchanged; Istio does not replace it. Browser TLS still ends at NGINX (ADR 0005).
- **Verify on the Mac (blocked: Mac and network):** (1) ambient works on the minikube docker driver with Calico; (2) istio-cni chains with Calico; (3) waypoint egress works for an in-cluster "external" service (whether a `ServiceEntry` is even needed for a Service in the cluster); (4) the Calico NetworkPolicy still enforces beside ztunnel; (5) exact versions, resource requests and CVE scan.
- **Memory:** about 0.35 to 0.75 GB for the mesh parts once istiod's request is lowered (estimate, not measured; ARCHITECTURE.md section 8). Needs the bigger cluster (6 GB / 4 CPUs on a 16 GB+ Mac).
- **Fallback:** if RAM is short (an 8 GB Mac), do not run Istio: use option 1 (NGINX egress) plus Calico NetworkPolicy.

### Re-ranked (owner decides; nothing here is accepted)
| Rank | Option | When it is the right choice |
|---|---|---|
| 1 | **5 Istio ambient + Calico** (owner leaning) | the Mac has 16 GB or more, the owner wants the mesh and mTLS story, and accepts the explaining effort and the verify list |
| 2 | **1 NGINX egress + Calico NetworkPolicy** | the fallback; 8 GB Mac; smallest; easiest to explain |
| 3 | 4 C# YARP | the owner wants the most C# to show |
| 4 | 3 Squid | forward-proxy story; mandatory scan |
| 5 | 2 Envoy standalone | a waypoint already gives Envoy inside option 5, so a standalone Envoy adds little |
| 6 | 6 Cilium | rejected |
Ranking for a 16 GB or larger Mac. On an 8 GB Mac the order is 1 first and option 5 is out.

## The C# side (the backend skill the owner shows)
The hint client's resilience policy is in ADR 0006: per-attempt timeout, retry with jitter, circuit breaker, all from `Microsoft.Extensions.Http.Resilience` (version `TBD`, scan pending). Rules for how it meets the gateway:
- The client treats gateway 403, 429, 502, 504 and its own timeout as one thing: "hint unavailable", then the fallback hint. Only 504 and timeouts count toward the circuit breaker; a 403 is a bug and is logged at error level, not retried.
- The client's overall timeout is longer than the gateway's read timeout, so the gateway's 504 (with its log line) is what the client normally sees, and the client timeout is the second line of defence.
- The client sets the response size cap (`MaxResponseContentBufferSize`) and passes `X-Request-Id`.
- The hint path never writes game state: the server reads its own stored state before and after.

## Decision (ACCEPTED by the owner, 2026-11-28)
**Option 1: NGINX as the egress gateway, with Calico NetworkPolicy enforcement** (`minikube start --cni=calico`, a destructive recreate that the owner still runs by hand). **Option 5, Istio ambient, is recorded as a deferred future upgrade: "adopt later; unlikely to fit on 8 GB".** The Mac is an 8 GB MacBook Air M2, so the Istio parts (about 0.35 to 0.75 GB, estimate) are out of the budget (ARCHITECTURE.md section 8a). The mTLS note in ADR 0005 stays a later upgrade. Follow-ups still open: **E1** (hint service as its own pod; recommended yes) and **E3** (gateway audit log by sidecar or stdout). **E5 is settled** (NGINX) and **E6 is moot** until Istio is adopted. A later move to Istio needs a new ADR that supersedes this one.

The text below, up to "Consequences", is the earlier reasoning and is kept for the record.

### Earlier recommendation text
Recommendation: option 1, NGINX as an explicit egress gateway, with the NetworkPolicy enforcement above, because the edge already uses NGINX (one technology to explain), it is the smallest pod, and the C# client carries the circuit breaker. Choose option 3 only if the owner wants the forward-proxy story and accepts the scan work. Option 4 only if the owner wants the most C# to show and accepts another .NET pod. Owner decides the option, the Calico recreate and the extra pods. Nothing here is accepted.

**Update 2026-11-28 (owner leaning, still Proposed):** the owner leans to option 5, Istio ambient with Calico, because ambient uses less RAM than sidecar mode and gives mTLS for free. Parent recommendation, for a 16 GB or larger Mac: option 5 is reasonable only after the five "verify on the Mac" checks pass and the measured total fits; keep option 1 as the documented fallback and as the choice for an 8 GB Mac. The duties table above stays the same whichever option is chosen; with option 5 the L7 duties move to the waypoint and the C# policy.

## Consequences
- **Memory is the main cost.** At least two new pods (gateway, model) plus a log shipper container if the audit log goes to Loki through a sidecar (ADR 0009 pattern; option: the gateway writes only to stdout and the proof is `kubectl logs`, simpler but weaker). Each needs a measured request and limit before it ships; the cluster reached 97% memory on 2026-11-17. See ARCHITECTURE.md section 8.
- **Calico recreate** (destructive; combines with the memory raise) is a precondition for the bypass demo. It adds CNI pods.
- The audit log line and the 403 are Grafana rows joined by `requestId` with the browser, NGINX and API lines.
- Failure modes (gateway down, model down, policy too strict, policy not enforced) are in ARCHITECTURE.md section 9; threats in section 10.
- ADR 0006 and ADR 0011 are linked: the client policy and the new repo's `base/egress` and `base/external` directories.

## Open questions
- E1: the API pod pushes logs to Loki and calls the hint service. Is the hint service its own pod (Q6)? If it is in-process in the API, the API pod itself is restricted to the gateway, DNS and Loki, and the API needs one more allow rule. Recommendation: hint service as its own pod, so only that pod may reach the gateway.
- E2: does the supplied hint server run as an image with its mode switch? (blocked: Week 5 package)
- E3: gateway log shipping: sidecar (stronger evidence) or stdout only (cheaper). Owner decides after the memory measurement.
- E4: the gateway is a single replica; its failure only loses hints (fallback), not play.
- E5: settled 2026-11-28: NGINX egress (the Mac is 8 GB). Istio is deferred.
- E6: moot until Istio is adopted (was: which namespaces to enrol in the mesh).

## Addendum 2026-11-28: E1 and E3 decided by the owner (the Accepted decision above is not rewritten)
- **E1 decided: the hint service is its own pod** (in `<prefix>-backend`). Only that pod gets the egress rule to the gateway Service. The API pod keeps only DNS, the hint service and its own Loki log push. This fixes the rule list in "Enforcement" item 1.
- **E3 decided: the gateway's audit log goes to Loki through an optimised Fluent Bit sidecar**, the same pattern as ADR 0009. Settings (names verified against the pinned Fluent Bit docs on the Mac):
  - tight CPU and memory request and limit (`TBD (blocked: measure with kubectl top on the Mac)`);
  - `Mem_Buf_Limit` on the tail input and a bounded `Retry_Limit`, so a Loki outage cannot grow memory;
  - no Loki-dependent readiness or liveness probe, so Loki trouble cannot make the gateway NotReady;
  - only the `session` label (plus a fixed `source` label with value `egress`); the requestId stays inside the JSON line;
  - NGINX writes the JSON audit line to a file in a shared `emptyDir` with a `sizeLimit` (value `TBD`), and still to stdout.
- **Egress namespace policy follows:** the `<prefix>-egress` egress rule to Loki is now needed (Loki port only), because of the sidecar.
- **Memory:** the sidecar is counted in ARCHITECTURE.md section 8a and 8a.1 (estimate, not measured).
- Fluent Bit version, digest and scan: `pending scan (needs network: Mac or CI)`.
- Q-follow-up: E2 still blocked on the Week 5 package; E4 unchanged.

## Addendum 2026-11-28 (second): Istio ambient as a later experiment (the Accepted decision above is not rewritten)
The owner wants to try Istio ambient AFTER the NGINX egress works, possibly with more VM memory backed by macOS SSD swap. This is an experiment, not a change of decision. The 4.5 GB setup stays the demo baseline. Facts and rules are in ARCHITECTURE.md section 8a ("Istio experiment"). Adoption still needs a new ADR that supersedes this one.

## Addendum 2026-11-28 (third): E2 decided by the owner, with facts from the supplied package (the Accepted decision above is not rewritten)
- **E2 decided (owner, 2026-11-28): the supplied Node hint server becomes the simulated external AI provider** in `<prefix>-external`, behind the egress gateway. **The new C# `hint` service is the authoritative hint adapter** in `<prefix>-backend`: it reads state through `game-api`, validates the advice with the C# rules, owns the fallback, and calls the Node server only through the gateway. This answers "can the supplied hint server run alone as an image": yes (`source/hint-server/Containerfile:3-9`, port 5056, user `node`); the mode is the env var `HINT_MODE` (`success`, `validation`, `timeout`; `server.mjs:18,24`), not a command-line switch.
- **One owned change to a copied file:** the server binds `127.0.0.1` (`server.mjs:115`); our copy binds `0.0.0.0` so the gateway can reach it from another pod. It needs a test that fails before (a request from another pod) and passes after. Everything else in the copy stays as supplied.
- **Interaction to decide (ARCHITECTURE.md Q44):** the supplied server runs its own deadline race (`HINT_DEADLINE_MS`, default 400 ms, `server.mjs:19,69`), validates the model's answer itself and answers with its own fallback (`server.mjs:59-65,73-76`). So in `timeout` mode it replies in about 400 ms with `source: "fallback"` instead of hanging, and in `validation` mode it replies with a fallback instead of an illegal action. Evidence plan items 3 and 4 below therefore need one of: a gateway read timeout below `HINT_DEADLINE_MS` (config only, recommended, but the 504 then comes from the gateway racing a server that would have answered), an owned patch that returns the raw model answer, or a model written in C#. Not decided.
- The C# `hint` computes the permitted directions with the C# rules, so the Node copy of the rules (`treasure-rules.mjs`) only drives the simulated model and is not a second source of truth.
- Scan of the Node image (`docker.io/library/node:22.23.2-alpine`, tag only in the package): pin by digest, `pending scan (needs network: Mac or CI)`. Multi-arch availability of that tag is not stated in the package.
- Repo names (owner, 2026-11-28): the C# services live in `Golden-Fleece-Quest-Services`, the frontend in `Golden-Fleece-Quest-Web`, the desired state in `Golden-Fleece-GitOps`.

## Addendum 2026-11-28 (fourth): Q44 decided by the owner (the Accepted decision above is not rewritten)
- **(a) Gateway read timeout about 300 ms, below the Node server's `HINT_DEADLINE_MS` (400 ms, `server.mjs:19`).** Why: the gateway must time out first, or the Node server's own fallback hides the timeout. Timeout mode then gives a gateway 504, the C# hint adapter falls back (reason `timeout`) and the stored state is unchanged. The 300 ms value is a proposal to confirm by measurement (`TBD (blocked: Mac)`).
- **(b) Owned patch to our copy of `server.mjs`:** in validation mode it returns the impossible direction instead of falling back itself (lines 69 to 76), so the C# validator rejects it and the C# hint falls back (reason `validation`).
- Each has a RED then GREEN test (evidence items 3 and 4 below). This resolves the "Not decided" point in the third addendum.

## Evidence plan (RED then GREEN; keep the failures)
1. **Not allowlisted** call from the hint service path (a test route) returns 403; the log line is visible in Grafana by `requestId`.
2. **Bypass attempt**: a throwaway pod in `<prefix>-backend` calls the model Service directly and is blocked (timeout, not refused); the same call through the gateway works. Needs an enforcing CNI.
3. **Model in timeout mode** (`--hint-mode timeout`): gateway answers 504, the hint service returns the fallback hint with reason `timeout`, and the stored state before and after is identical.
4. Validation mode: the model answers with an illegal action; the C# validator rejects it; fallback with reason `validation`.

## Addendum 2026-11-29 (sixth): bind host superseded by O19 (the Accepted decision above is not rewritten)
The third addendum's "our copy binds `0.0.0.0`" is **SUPERSEDED by owned change O19** (owner decision 2026-11-29, option A): an optional env `LISTEN_HOST`, DEFAULT `127.0.0.1`, set to `0.0.0.0` only in the Mac pod env or Containerfile `ENV`. See ADR 0013 Amendment 2026-11-29.

## Addendum 2026-11-28 (fifth): wording of E2 made exact (the Accepted decision above is not rewritten)
- The third addendum says the C# `hint` service "reads state through `game-api`". The owner decided (services plan Q5, 2026-11-28) the other direction: **`game-api` loads the stored state and sends it to `hint`** in the request body, as the supplied `Routes.Hint` already does (`source/Api/Routes.cs:86-90`). `hint` never calls `session-store` and never calls back to `game-api`. The browser still sends no state. The NetworkPolicy is smaller as a result: only `game-api` talks to both services.
