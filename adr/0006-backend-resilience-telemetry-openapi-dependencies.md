# ADR 0006: Backend resilience, tracing and OpenAPI: which new dependencies

- Status: Accepted (owner, 2026-11-28: "use packages"; the owner rejected hand-written code for decisions 1 and 3)
- Date: 2026-11-28 (drafted and revised against the real package; accepted the same day)
- Decision 2 (tracing) is the **parent's interpretation of the owner's answer; the owner may change it.**

## Context
The backend is the showcase (owner, 2026-11-28). The owner listed engineering practices to show: resilient outbound calls
(timeout, retry with jitter, circuit breaker), distributed tracing with the W3C `traceparent` header, and an OpenAPI
contract per service. Rule: no new dependency without an ADR, and no vulnerable packages (maintained, exactly pinned,
scanned). The cluster has Loki and Grafana but no trace backend.

**What the package already has** (`week5-package-facts.md`, sections 1 and 6): `Api.csproj` lists exactly two packages,
`Microsoft.EntityFrameworkCore.Sqlite` 10.0.12 and `OpenTelemetry.Extensions.Hosting` 1.19.0 (`source/Api/Api.csproj:10,12`).
OpenTelemetry is used for one span, `game.action`, with source `Academy.Game`, `AlwaysOnSampler` and a **custom JSON exporter to the
collector, not OTLP** (`source/Api/Telemetry.cs:14,25-39,43`). There is **no resilience package**: `HintClient` is a plain
`HttpClient` with a 5 s timeout and no retry or breaker (`source/Api/HintClient.cs:44-48`). No OpenAPI package or file exists.
The package has no vulnerability scan and no lock file, so no version below is proven free of CVEs.

## Decision 1: outbound resilience (ACCEPTED: option 2)
Options considered:
1. Hand-written timeout, retry loop and breaker class (no dependency, about 60 lines, easy to get subtly wrong). **Rejected by the owner.**
2. **`Microsoft.Extensions.Http.Resilience`** (Microsoft-maintained, built on Polly). **Chosen.**
3. Polly directly: more flexible, more concepts, no gain. Skipped.

Trade-off accepted: proven code and fewer lines the owner writes, but a dependency tree (the package plus Polly and other transitive packages) to scan, pin and explain. The owner must still explain the configuration block live.

Where it applies (three outbound calls):
| Call | Caller | Notes |
|---|---|---|
| `game-api` to `hint` | `game-api` | on timeout or open breaker: the 200 fallback hint (criterion 4) |
| `game-api` to `session-store` | `game-api` | on failure: a clear error (`SAVE_FAILED`-style), no write; **retry only where safe** (reads, and writes that carry an `Idempotency-Key`, ADR 0007; a blind retry of a move without a key could double-move) |
| `hint` to the egress gateway | `hint` | the gateway itself does no retry (ADR 0003) |

Rules for the configuration:
- One short, clearly commented configuration block per client (a plain method such as `AddHintClient`, not a clever helper shared by reflection). Every number is a **named constant with a comment saying why**: attempt timeout, total timeout, retry count, retry base delay, jitter on, breaker failure ratio, breaker minimum throughput, breaker sampling duration, break duration. Values: `TBD (pending backend deep dive)`. Constraint already fixed: the C# attempt timeout is **longer** than the egress gateway's ~300 ms read timeout, which is below the Node server's 400 ms deadline (ARCHITECTURE.md Q44), so the gateway 504 is the normal timeout signal and the client timeout is the backstop.
- Keep the package's distinction: a model timeout is a 200 fallback; an unreachable hint server is `503 HINT_UNAVAILABLE` (`source/Api/HintClient.cs:31-35`).
- **One test per behaviour** (RED then GREEN, output kept): timeout gives the fallback; a transient failure is retried and then succeeds; retries stop at the limit; breaker opens after repeated failures; breaker half-opens after the break duration and lets one probe through; breaker closes after a good probe; `session-store` stopped gives a clear error and no write.
- Version: `TBD (blocked: pin the exact .NET 10 compatible version and scan; needs network)`.

## Decision 2: tracing (unchanged, built-in path; parent interpretation, owner may change)
Options:
1. **Use what the package already has.** ASP.NET Core creates a W3C `Activity` per request and reads `traceparent`; the package
   already logs `{RequestId}` and `{TraceId}` on the action line (`source/Api/Program.cs:55-56`) and records `traceId` as a span tag
   (`source/Api/Program.cs:46-54`). `HttpClient` forwards `traceparent` by default. New spans in `session-store` and `hint` use the
   same `OpenTelemetry.Extensions.Hosting` 1.19.0 already referenced. **No new dependency.** Chosen.
2. Add OTLP exporters and a trace backend (Tempo or Jaeger): another pod and new packages on a 4.5 GB cluster. Skipped (memory); needs its own ADR if the owner asks.

The owner's "use packages" is read here as applying to decisions 1 and 3. Tracing already uses a package (OpenTelemetry 1.19.0), so nothing changes. The exporter is the supplied custom `CollectorExporter` (JSON POST, not OTLP); see ADR 0013 and ARCHITECTURE.md Q45. NGINX forwards `traceparent` and sets `X-Request-Id` (ADR 0002).

## Decision 3: OpenAPI contract (ACCEPTED: option 2)
Options:
1. Hand-written `openapi.yaml` per service plus a conformance test. **Rejected by the owner.**
2. **`Microsoft.AspNetCore.OpenApi`** (first-party): generates the document from the routes. **Chosen.**

Consequences specific to this choice:
- The supplied routes are minimal APIs that return `Results.Json(...)`, which the generator cannot describe by itself. Every route needs endpoint metadata: `.WithName("...")`, `.Produces<T>(status)` for each success and error status, and `.Accepts<T>(...)` where there is a body. That metadata is part of the work, and it is also documentation the owner can read next to the route.
- The error body `{ code, message, requestId }` is declared once as one named type and reused in every `.Produces<...>(4xx)`.
- **Test:** generate the document in a test and assert it lists **every endpoint in `api-endpoints.md`** (method and path) and every status code listed there for it. A route missing metadata, or a row missing in the doc, fails the test. This replaces the hand-written-file test.
- Each service serves or exports its own document (route and file name `TBD (backend deep dive)`); the file may be exported at build time and checked in for review.
- Version: `TBD (blocked: pin the exact .NET 10 compatible version and scan; needs network)`.

## Consequences
- **Two new direct dependencies** (and their transitive trees, including Polly): `Microsoft.Extensions.Http.Resilience` and `Microsoft.AspNetCore.OpenApi`. The earlier statements "zero new packages" are withdrawn everywhere.
- Each is pinned to an exact version. The vulnerability gate in each app repo runs `dotnet list package --vulnerable --include-transitive` (transitive tree included) and fails on high or critical; Dependabot watches NuGet. Scan result: `pending scan (needs network: Mac or CI)`.
- The supplied contract must not break: all additions are extra headers (`traceparent`, `X-Request-Id`), never renamed fields. The error body stays `{ code, message, requestId }` (`source/Api/Contracts.cs:17-18`).
- Failure tests: see the list in Decision 1. Style: the resilience block and the OpenAPI metadata follow week4-coding-standards.md (named constants, a summary comment per method, no generics written by us).
- If a package version is found vulnerable at pin time, that version is rejected, not accepted for convenience.

## Addendum 2026-11-28: what `game-api` returns when `hint` is down (the Accepted decision above is not rewritten)
The table row "`game-api` to `hint`: on timeout or open breaker: the 200 fallback hint" is made exact (owner, services plan Q4, 2026-11-28; it keeps the package's own distinction, `source/Api/HintClient.cs:31-35`, `source/Api/Routes.cs:92`):
- **The `hint` service answers and the model misbehaves** (timeout, 504, validation failure, or the `hint`-to-gateway breaker open): `hint` returns the 200 fallback hint with its reason, and `game-api` passes it on.
- **The `hint` service itself is unreachable, times out at `game-api`, or the `game-api`-to-`hint` breaker is open:** `game-api` answers **503 `HINT_UNAVAILABLE`** with the request id and `Retry-After`, and the stored state is unchanged. No local fallback is built in `game-api`.
Why: a 200 fallback then always means "the hint service chose it", and a 503 always means "no advice exists", which is easy to tell apart in logs and tests. Cost to reverse: low (one mapping in `HintClient`).

## Amendment note 2026-11-29: package pinned (the Accepted decisions above are not rewritten)
`Microsoft.Extensions.Http.Resilience` is pinned at exactly **10.11.1** (`Golden-Fleece-Quest-Services/Directory.Packages.props:12`, commit 9ae6485) and the NuGet vulnerability scan (`dotnet list package --vulnerable --include-transitive`) was clean on 2026-11-29 (reported by the coder). It is used in step 13 for the `game-api` to `session-store` client (merge a2af5ea). The hint and model clients (step 12) and the `Microsoft.AspNetCore.OpenApi` pin are still to come; the container image scan stays `pending scan (needs network: Mac or CI)`.
