# ADR 0013: Extend the supplied source (board per session, release label, multi-arch build, collector)

- Status: **Accepted** (owner, 2026-11-28): extend the supplied source as proposed (D1 to D4)
- Date: 2026-11-28
- Relates to: ADR 0001 (route), ADR 0003 addendum E2 (hint split, Accepted), ADR 0008 and 0010 (boards), ADR 0011 (repos)

## Context
The supplied package (`week5-package-facts.md`) is a working single-process game with one hard-coded 3x3 board, a compiled release label, a Containerfile that expects a host-side
`dotnet publish`, tag-only base images with no arm64 statement, and a Python collector with no container recipe. The owner's plan needs a stored 7x7 board, one image built once and promoted, arm64 images for the Mac, and
Grafana evidence for a request id. The owner decided (2026-11-28) that there is **no separate baseline-evidence milestone**: the supplied source is the starting point, and each owned change needs a test that fails before and passes after.
Supplied code is copied into `Golden-Fleece-Quest-Services`, never edited in place (project rule); each owned change is a small, listed commit.

## Decisions proposed (four, independent; the owner may take each separately)

### D1. Store the board with the session: expand then contract
Options: (a) put walls and treasures inside `StateJson`; (b) **two new nullable columns on `Sessions`, `BoardJson` (TEXT) and `Seed` (INTEGER), by a second EF Core migration**; (c) a new `Boards` table; (d) regenerate the board from the seed on load.
(a) rewrites the unchanging board on every move and changes the supplied `GameState` and its fixtures. (c) adds a join and a second table for 1:1 data. (d) breaks "never regenerated on load" (acceptance 3) and ties the board to one generator version. **Recommendation: (b).** Facts: the table has `SessionId`, `BoardId`, `StateJson` only (`source/Api/Migrations/20261010222958_InitialSessions.cs:13-24`).
A null `BoardJson` means "the fixed board for `BoardId`" (`reference`), so rows written by an older image still load (expand step). The contract step (NOT NULL) happens only after no old image can run (ADR 0001 M3: an older image must read the newer schema).
The `--migrate` command and its output lines stay as supplied. The `GameDb` header comment ("do not change them in the sessions", `source/Api/GameDb.cs:17-18`) is respected because this is a new migration, not an edit of `InitialSessions`.
Limit: JSON in a column is not queryable; fine because only whole sessions are loaded. The new migration moves with `GameDb` into `session-store`.

### D2. Release label from an env var
Options: (a) keep `const string Release = "known-good";` and change the source per release (the package's way; `release.py` rewrites it with a regex, `IR/release.py:95-98`); (b) **read `RELEASE_LABEL` from the environment, default `unknown`, set from the image tag in the deploy repo's overlay**. (a) means a source commit per release and a different image per label, which breaks "build once, promote". (b) is 12-factor and one line. Facts: the label feeds `X-Lab-Release` on every response (`source/Api/Plumbing.cs:51`) and the startup log line (`source/Api/Program.cs:68`). Limit: nothing in our route reads the old regex line, so `release.py` is not used (ARCHITECTURE.md section 18, conflict 6).

### D3. A new multi-stage, multi-arch Containerfile
Options: (a) keep the supplied runtime-only Containerfile and publish on the CI host; (b) **a new multi-stage Containerfile (SDK stage builds, runtime stage runs) built with `docker buildx build --platform linux/amd64,linux/arm64`**, bases pinned by digest. (a) cannot produce an arm64 image on an amd64 runner without cross-publishing tricks and keeps a hidden host dependency (`source/Containerfile:1-3`). Keep from the supplied file: port 8080, `STORE=sqlite`, `GAME_DB=/data/game.db`, the non-root user, `/data` ownership (`source/Containerfile:7-15`), plus `--label org.opencontainers.image.revision` (`IR/release.py:185`). Bases: `mcr.microsoft.com/dotnet/aspnet:10.0.2` (supplied), the matching SDK image tag `TBD (blocked: network)`, `node:22.23.2-alpine` for the model; digests, arm64 availability and scans `pending scan (needs network: Mac or CI)`. Skipped: an arm-only build (two pipelines).

### D4. Containerise the supplied collector (links to ARCHITECTURE.md Q45)
Options: (a) **a small Containerfile for `IR/collector/collector.py` (standard library only) with an owned bind-address change (`collector.py:94`, `127.0.0.1` to `0.0.0.0`), one Deployment in `<prefix>-observability`, `--loki` pointing at the Loki Service; the Grafana datasource URL becomes the Loki Service name**; (b) drop the collector and ship only stdout JSON logs (a Fluent Bit or Promtail pattern for services, more config to explain, and the supplied `game.action` span exporter would have no receiver); (c) replace the exporter with OTLP and add a collector (new packages and a backend, rejected by ADR 0006). (a) keeps the supplied, tested path to criterion 5 (`IR/run.py:281-312` proves it with a failed request id) for one small pod (estimate 0.03 to 0.05 GB, not measured). Limits: only `game-api` actions produce spans (`source/Api/Telemetry.cs:36-39`); the collector's Loki timestamp is push time, not span time (`collector.py:77`); the collector holds no queue, so a down Loki loses lines (the exporter has a 3 s timeout and the API keeps serving, `source/Api/Telemetry.cs:72-75`).

## Consequences
- New tests (RED then GREEN, kept): migration 2 applies on a database created by `InitialSessions` with an existing row, and that row still loads as `reference`; an old image reads the new database; the image reports both platforms; `X-Lab-Release` equals the env var; a request from another pod reaches the collector.
- No new NuGet or npm package. Python base image for the collector: pinned by digest, `pending scan (needs network: Mac or CI)`.
- Style: new code follows week4-coding-standards.md (nullable warnings as errors, constants with why-comments, `ErrorCodes`).
- Cost to reverse: D1 moderate (an expand step is cheap to keep, a contract step is not); D2, D3, D4 low.

## Amendment 2026-11-29 (owner decision, option A; the Accepted text above is not rewritten)
D4's owned bind-address change (`collector.py:94`, `127.0.0.1` to `0.0.0.0`) is **SUPERSEDED by owned change O19**: an optional env `LISTEN_HOST` in BOTH `collector/collector.py` and `model/server.mjs`, DEFAULT `127.0.0.1` (the owner's rule: everything on the laptop binds loopback). Only the pod env (Kubernetes manifests in `Golden-Fleece-GitOps`, or the Containerfile `ENV`) sets `LISTEN_HOST=0.0.0.0`, because a pod bound to loopback cannot be reached by its Service. Tests: the default stays `127.0.0.1` and an invalid value is refused (backend step 11b, `feat/step-11b-listen-host-setting`). The earlier proposed names `HINT_HOST` and `COLLECTOR_HOST` are not used.
