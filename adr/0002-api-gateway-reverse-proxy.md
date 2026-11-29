# ADR 0002: Reverse proxy as the single entry point

- Status: **Accepted** (owner, 2026-11-28): NGINX. It serves the React build, proxies `/api`, terminates TLS, and handles rate limiting, size limits and `$request_id`.
- Date: 2026-11-28 (accepted 2026-11-28; from now on it is not edited, only superseded)

## Context
The owner uses gateways as forward and reverse proxies at work and wants that pattern visible here. With microservices,
the browser would otherwise need one port-forward and one origin per service (CORS, several local ports). The deploy
profile gives every component its own local port. A reverse proxy gives one origin: `/` for the React build and `/api/...`
for services (prefix proposed, not decided). It can also set `X-Request-Id` (criterion 5), limit request size, rate
limit and terminate TLS (ADR 0005). Services stay ClusterIP. Owner focus: the backend is the showcase, so the proxy
must stay thin and must never hold game rules.

## Options
1. **No gateway.** Frontend talks to the API directly (CORS or one service serving both).
2. **NGINX** in the frontend pod: serves the React build and proxies `/api`. Config in a ConfigMap or baked into the image.
3. **YARP (Microsoft reverse proxy, C#).** One more .NET service; same language as the backend.
4. **Ocelot (.NET gateway).** Also C#; different configuration model; check upstream maintenance first.
5. **Envoy.** Powerful, heavier to read and explain.
6. **Kubernetes Ingress or Gateway API** (minikube ingress-nginx addon). Needs a deploy-repo change: the AppProject
   whitelist (`render_stack.py:17`, `render.py:24`) allows only ConfigMap, Service, Deployment, Pod, ReplicaSet and
   PersistentVolumeClaim. The addon runs in its own namespace and adds pods.

## Trade-offs
- Option 1: fewest pods, no single point of failure; no showcase, more CORS and ports, requestId made in each service.
- NGINX: industry-standard, small and battle-tested. Gives TLS termination, `limit_req` rate limiting, request size
  limits and a built-in `$request_id`. Because it can serve the static build and proxy `/api` in the same pod, it
  replaces the separate frontend pod and a separate gateway pod, which saves memory on the 3 GB cluster (the saving is
  `TBD (blocked: measure on the Mac)`). Cost: it is configuration, not C#, so it adds no backend code to showcase. That is
  acceptable if the backend engineering shows in the services themselves (ARCHITECTURE.md section 17).
- NGINX logs: it writes to stdout. It does not push to Loki without a log shipper (another pod). So the requestId proof
  for criterion 5 uses the services' own Loki push (as the foundation app does), and the NGINX log line is read with
  `kubectl logs`. This corrects the first draft, which showed the gateway pushing to Loki.
- YARP: fits the stack and the beginner-readable C# style, but it is an extra pod beside the frontend pod, and it adds
  NuGet dependencies (needs its own CVE scan: `pending scan (needs network)`).
- Ocelot, Envoy: more to explain live, no advantage here.
- Ingress or Gateway API: needs deploy-repo whitelist and guard changes plus a `setup-mac.sh` re-run; the logic would
  still live somewhere else.

Costs that apply to every proxy option: an extra hop, a single point of failure at one replica, more configuration to
explain in the live walkthrough. The proxy must not become a rules layer: the rules core stays pure behind the API.

## Decision
**Accepted by the owner on 2026-11-28: option 2, NGINX at the edge, no YARP.** The frontend component in
`projects/p5-game.json` becomes the NGINX image that carries the React build and proxies `/api`; no new profile
component is needed, and `frontend.upstreams` already lists `backend` (more upstreams for more services). The egress
question stays separate (ADR 0003): with NGINX at the edge, the hint timeout lives in the hint adapter's resilience
policy (ADR 0006). ADR 0003 (egress) stays a separate, open question.

## Consequences
- Image: an NGINX image with the build copied in. Which base image, its exact version and its scan result: `TBD (blocked: pick version, then scan with Trivy or Grype; pending scan, needs network)`. Prefer a non-root variant.
- The renderer injects `<NAME>_URL` env vars; whether the NGINX config reads them (for example through the official
  image's template substitution) is `TBD (verify at build time)`. The renderer also injects `ASPNETCORE_URLS`, which NGINX ignores.
- NGINX creates or sanitises `X-Request-Id` (replacing any client value) and forwards `traceparent` unchanged; services propagate and log both.
- Rate limit and size limit values: `TBD (pending backend deep dive)`.
- NFR: measure the NGINX pod on the Mac. Failure test: kill the pod and time recovery.
- TLS: see ADR 0005.

## Other decisions that depend on this one (added 2026-11-28)
ADR 0005 (HTTPS, Accepted) and ADR 0009 (NGINX logs to Loki, Proposed) both assume NGINX at the edge. This ADR is now Accepted, so that
dependency is satisfied. Replacing NGINX later would need a new ADR that supersedes this one and reopens ADR 0005 and ADR 0009.

The log limitation in the Trade-offs above (NGINX logs only to stdout) is resolved once ADR 0009 lands.
