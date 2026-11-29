# ADR 0009: Ship NGINX logs to Loki with a Fluent Bit sidecar

- Status: **Accepted** (owner, 2026-11-28): Fluent Bit sidecar in the NGINX pod, shared `emptyDir`, only the `session` label (plus the fixed `source` label), request id stays in the line. Still open: Fluent Bit version and digest (`pending scan (needs network: Mac or CI)`), sidecar memory limit and `emptyDir` size (`TBD (measure on the Mac)`).
- Date: 2026-11-28
- Depends on: ADR 0002 (NGINX at the edge), Accepted 2026-11-28. If NGINX is ever replaced, this ADR has nothing to ship and must be superseded.

## Context
NGINX writes its access and error logs to stdout. Nothing pushes them to Loki (the foundation app pushes its own logs; NGINX has no
Loki output). So the edge 429 and 413 responses (ARCHITECTURE.md 17.4) and the edge side of the requestId (criterion 5) were only visible with
`kubectl logs`. The owner wants those lines in Grafana, joined with the service lines by the same request id, on a 3 GB cluster.
Verified facts: the Grafana dashboard query is `{session="$session"} |= "$request"` (`render.py:168`), so the request id is a text filter
on the log line, not a Loki label; the renderer makes ONE container per component (`render_stack.py:160`) and requires each workflow image to be
`ghcr.io/<source repo>/<component>@sha256:...` (`render_stack.py:114`); every component gets a ConfigMap `<component>-settings` with `LAB_SESSION` and
`LOCAL_LOKI_URL` (`render_stack.py:150-151`); the AppProject whitelist already allows ConfigMap and Deployment (so volumes in the pod need no new kind).

## Options
1. **Fluent Bit as a sidecar in the NGINX pod (recommended by the parent).** NGINX writes JSON access and error logs to a file in a shared `emptyDir` (and still to stdout); Fluent Bit tails the file and pushes to Loki with the label `session`. Small (written in C), no cluster RBAC, no hostPath.
2. **Grafana Alloy** (Grafana's supported agent). Maintained and fits Loki, but heavier and more to explain; memory `TBD (measure)`.
3. **Vector.** Capable, but larger and one more tool with its own config language.
4. **Fluent Bit DaemonSet reading node logs.** Needs hostPath plus cluster RBAC; rejected for least privilege (the child AppProject also forbids cluster-scoped kinds, `render.py:191`).
5. **Promtail.** Grafana announced its deprecation in favour of Alloy; verify the current support status when the network is available. Rejected under the no-unmaintained-packages rule unless that check shows it is still supported.
6. **A separate Fluent Bit pod fed by NGINX over syslog** (`access_log syslog:`). Isolates the shipper from the edge pod and needs no renderer change, but it is a second pod with its own memory, a UDP hop that can drop lines, and an image built in the app repo (the renderer needs `ghcr.io/<repo>/<component>`). Skipped for now; named because it avoids the coupling below.

## Trade-offs
- Sidecar: smallest memory and no new kinds; same pod, same lifecycle. Costs: (a) one new renderer feature (below); (b) the pod is Ready only when all its containers are Ready, so a crash-looping shipper would take the edge out of service (coupling; Fluent Bit is stable, and the sidecar gets no readiness gate that depends on Loki, so Loki being down does not matter); (c) the log file in the `emptyDir` is not rotated.
- Option 6 removes the coupling but costs a pod and drops lines under load.
- Alloy and Vector: more capable than a one-file tail needs.

## Decision (accepted 2026-11-28)
Option 1.
- **Shape.** One extra container `log-shipper` in the frontend (NGINX) pod; one shared `emptyDir` mounted at a log directory in both containers (path `TBD`). The `emptyDir` has a `sizeLimit` (value `TBD (measure)`), disk-backed, not `medium: Memory`.
- **NGINX config.** A JSON `log_format` with `escape=json` including `$request_id` (as the key `requestId`, the same key the services log), `$time_iso8601`, `$status`, `$request_method`, `$uri` (not the query string, not the body), `$request_time` and `$upstream_status`. The same line goes to the file and to stdout. Edge 429 and 413 lines carry the id the client received in `X-Request-Id`, so one filter in Grafana finds the NGINX line and the service line. Never log request bodies or client-sent headers.
- **Labels.** Fluent Bit adds one low-cardinality label, `session` (from `LAB_SESSION`), plus a fixed `source` label with value `nginx`. The request id stays inside the JSON line and is found with `|= "<id>"` (as the dashboard already does), because a label with a new value per request would blow up the Loki index. This corrects the earlier idea of "same labels including request id".
- **Config.** Fluent Bit reads a small config from a ConfigMap, using `LOCAL_LOKI_URL` and `LAB_SESSION` from the component's existing settings ConfigMap (`envFrom`).
- **Failure behaviour.** Loki down: Fluent Bit retries within a small, bounded buffer (limit `TBD`), then drops; NGINX is unaffected. Shipper crash: the container restarts; lines written meanwhile stay in the file.
- **Expected behaviour when the shipper fails, and why.** Two cases.
  1. *Shipper slow, Loki down, or shipper restarting quickly:* NGINX keeps serving. NGINX writes to a file in the `emptyDir` and to stdout; it never waits for Fluent Bit, so a dead reader cannot block a writer. Edge lines for that window reach Loki late (the file is kept) or are dropped if the bounded buffer overflows. The sidecar has no readiness probe that depends on Loki.
  2. *Shipper container crash-looping (not running):* Kubernetes marks that container not ready, so the pod is NotReady and the Service stops sending traffic to it (platform rule: a pod is Ready only when all its containers are; to be confirmed by the test on the Mac). With one NGINX replica this is a short outage, not data loss. This is the accepted coupling, not a surprise.
  Mitigation: tight CPU and memory request and limit on the sidecar (so a spike cannot starve NGINX); a bounded buffer and `Retry_Limit` so Loki trouble never grows memory; no Loki-dependent probe; pinned digest and a minimal config (fewer things to crash); fallback is option 6 (syslog pod) if the test shows the coupling hurts.
- **Failure test (RED then GREEN, test installation on the Mac).** (a) Scale Loki to zero and send requests through NGINX: responses stay 200 and `X-Request-Id` is present; restore Loki and check the lines arrive or the loss is logged. (b) Kill the `log-shipper` container: record whether `/` and `/api` still answer and how long the pod is NotReady; expected is case 2 above with recovery in seconds (`TBD (measure)`). Keep the output as failure evidence.
- **Image.** Pinned by digest, exact version `TBD (blocked: network)`; the digest must be checked for arm64 (multi-arch). It is committed in the profile (Git), not supplied through the workflow `images` input, because it is not an app image. Prefer a non-root run and a read-only root filesystem where the image allows.

## Consequences
- **Deploy-repo change (add to the deferred deploy-repo pass, with the `tls_secret_name` and NetworkPolicy work):** an optional `sidecars` list in a profile component. Each entry: name, image by digest, optional env from the component's settings ConfigMap, shared `emptyDir` volume and mount path, resources. The renderer adds the containers and the volume to that component's pod; a ConfigMap for the shipper config is rendered with it. **Tests** (RED then GREEN): a profile with a sidecar renders two containers and one `emptyDir`; a sidecar image not pinned by digest is refused; an unknown key is refused; a profile with no `sidecars` renders exactly as today (golden file unchanged). No new Kubernetes kind, so no whitelist or guard change.
- Memory: the sidecar's request and limit are `TBD (blocked: kubectl top on the Mac)`; the pod total is re-checked against the 3 GB budget before it ships (rule in ARCHITECTURE.md section 8).
- The limitation "edge rejections are not in Grafana" is **resolved by design** (accepted 2026-11-28). It is **proven** only once the sidecar runs on the Mac and an edge 429 or 413 id is found in Grafana. Until then the proof stays `kubectl logs` of the NGINX pod.
- Log volume is tiny on one laptop, so the unrotated file in the `emptyDir` is an accepted shortcut. Limit: if the `sizeLimit` is exceeded Kubernetes evicts the pod. Upgrade: rotate with a small loop or switch to option 6.
- Evidence for criterion 5: the id from a rejected request (429, 413 or `SAVE_FAILED`) appears in the response header, the NGINX line and the service line in Grafana.
- Supply chain: Fluent Bit image digest, version and Trivy or Grype result: `pending scan (needs network: Mac or CI)`. No NuGet or npm package is added.
- Threat note: the NGINX log can contain client addresses and paths; Loki and Grafana are already unauthenticated on localhost (ARCHITECTURE.md section 10), so no personal data may be logged.

## Addendum 2026-11-28: outage mitigation
The decision above is unchanged. This addendum records how the "shipper crash makes the pod NotReady" coupling is kept small, and when to leave it. Owner decision on the plan 2026-11-28; the threshold needs the owner's confirmation.

- **Prevent (it should not crash).** Fluent Bit `Mem_Buf_Limit` on the tail input and a filesystem buffer cap, so a Loki outage cannot grow memory until an out-of-memory kill; right-sized request and limit (measured, `TBD`); a pinned stable version (`pending scan (needs network)`); a bounded `Retry_Limit`; a minimal config. Names and values are verified against the pinned Fluent Bit docs on the Mac.
- **Detect and restart cleanly.** Fluent Bit's built-in HTTP server (its health endpoint) is the sidecar's **liveness** probe, so a hung shipper is restarted instead of left alive. The probe depends only on Fluent Bit itself, never on Loki. NGINX also keeps writing to stdout, so `kubectl logs` works while the shipper is down.
- **Decision rule (measured, not guessed).** On the Mac, kill the `log-shipper` container and time the NotReady window of the pod. If it is longer than **10 seconds** (proposed threshold, owner to confirm), switch to option 6: a separate Fluent Bit Deployment fed by NGINX `access_log syslog:server=...` over UDP. UDP is fire-and-forget, so NGINX never blocks and a shipper crash cannot affect the game. Cost: one more pod, an image built in the app repo (the renderer needs `ghcr.io/<repo>/<component>`), and lines can drop under load. Keep the timing output as failure evidence either way.
- **Option to evaluate on the Mac: Kubernetes native sidecars** (an init container with `restartPolicy: Always`). Whether the minikube Kubernetes version supports it, and how pod readiness behaves when such a container restarts, is **verify** (needs the Mac's `kubectl version`); no claim is made here. If it removes the coupling it may replace the plain sidecar without changing the rest of this ADR. It would be another renderer feature.

## Addendum 2026-11-28 (second): per-pod outage thresholds and read-only log mount (accepted by the owner, 2026-11-28)
This replaces the single 10 s threshold of the first addendum **only if the owner accepts it**. Until then the 10 s rule above stands. The owner asked for something better than 10 s.

**Why one number is wrong.** The cost of a shipper crash depends on which pod it is in:
- **Edge NGINX pod:** every request goes through it, so a NotReady pod means the whole game is offline.
- **Egress gateway pod:** only hints use it, and a hint already degrades to the fallback (ADR 0003, ADR 0006), so play continues.

| Pod | Proposed threshold (NotReady window per shipper crash) | Reason | Action when exceeded |
|---|---|---|---|
| Edge NGINX pod | at most about 5 s | the whole game is offline while it is NotReady | switch this pod to option 6 (separate shipper pod fed by NGINX `access_log syslog:` over UDP) |
| Egress gateway pod | up to about 30 s | hints fall back gracefully; play is unaffected | switch this pod to the separate-pod design |
| Either pod | a SECOND shipper crash within 10 minutes | after a crash Kubernetes restarts the container with a growing back-off (CrashLoopBackOff), so the second outage is longer than the first | switch that pod to the separate-pod design, whatever the first window was |

- The numbers are proposals, not measurements. Measure on the Mac (kill the `log-shipper` container, time NotReady) and keep the output as failure evidence (`TBD (blocked: Mac)`). If the first measured window is already above the threshold, the separate-pod design is chosen without waiting for a second crash.
- The 5 s and 30 s are user-impact guesses, not Kubernetes facts. The restart back-off starts small but grows; the exact schedule is `verify` against the Kubernetes docs for the minikube version (needs network).
- Owner may pick other values, or one value for both pods (the old 10 s). Option to name: native sidecar containers (see the first addendum) may remove the coupling and make the thresholds moot; also verify on the Mac.

**Read-only log mount (owner decision 2026-11-28, applies now, not Proposed).** In both pods the Fluent Bit sidecar mounts the log `emptyDir` with `readOnly: true`; only NGINX writes it. This stops a compromised shipper from altering or deleting log lines (tamper protection, ARCHITECTURE.md section 10). Consequence: Fluent Bit's own position database (which file offset it has read) cannot live on that mount, so give it a small separate `emptyDir` or run without one (lines may repeat after a sidecar restart; accepted, with a stated limit). Verify on the Mac that the pinned Fluent Bit runs with this layout.
