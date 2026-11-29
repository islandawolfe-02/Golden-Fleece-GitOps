# ARCHITECTURE.md

Status: thirteenth pass, 2026-11-28: the owner answered the services plan's questions Q1 to Q13 (the recommendations, and Q2 option A: a local git repo, bundled to the Mac); ADR 0014 is now Accepted, ADR 0015 (mutation testing with Stryker.NET) is Accepted, and the drift flagged in the services plan is fixed (conflict 1, Q47, BFS count, board templates, circuit-open rows, with dated addenda on ADRs 0003, 0006, 0007, 0010). Earlier, twelfth pass, 2026-11-28: the backend deep dive is written in golden-fleece-quest-services.md (planning notes, not in this repo) (repo layout, mapping, internal contracts, migrations M1 to M4, 20 build steps, CI); sections 6, 13, 14 and 17.2 point to it, and ADR 0014 (dev and test tooling) was Proposed then. Earlier: tenth pass, 2026-11-28. Nothing here is built yet. **Tenth pass:** the supplied Week 5 package has been read **Eleventh pass (owner, 2026-11-28):** ADR 0006 ACCEPTED ("use packages": `Microsoft.Extensions.Http.Resilience` and `Microsoft.AspNetCore.OpenApi` are new dependencies; tracing stays built-in, parent interpretation, owner may change) and ADR 0007 ACCEPTED (option 4: session `Version` with `ETag` and `If-Match`, plus an `Idempotency-Key`, both in scope).
(week5-package-facts.md (planning notes, not in this repo), cited as `S/` = `Week 5/Assests/integrated-release/source/`, `IR/` = `.../integrated-release/`); every `TBD (blocked: Week 5 package)` is resolved from it or
re-labelled with its real reason. The 13 conflicts between the package and the owner's plan are answered in section 18 (new). The Week 4 coding standards (week4-coding-standards.md (planning notes, not in this repo))
are folded into sections 16 and 17. **Owner decisions applied this pass:** repo names are Golden-Fleece-Quest-Web (frontend), Golden-Fleece-Quest-Services (the 3 C# services) and Golden-Fleece-GitOps (deploy), so the app layout is separate frontend and backend repos; the supplied Node hint server becomes the simulated external AI provider behind the egress gateway, with the C# `hint` service as the authoritative adapter (**Accepted**, recorded as an addendum to ADR 0003, E2); there is **no** separate baseline-evidence milestone. ADR 0013 (how the supplied source is extended) is Accepted; 0006 and 0007 were revised against the real package and then Accepted (eleventh pass).
Earlier pass, kept for history: ninth pass. This pass records: the Mac is an
**8 GB MacBook Air M2** (owner-stated); **ADR 0003 ACCEPTED** (NGINX egress gateway with Calico NetworkPolicy; Istio ambient deferred: "adopt later; unlikely to fit on 8 GB");
the 8 GB sizing and a memory-saving plan (section 8a). **Batch 2 (owner, 2026-11-28):** ADR 0011 **ACCEPTED** (a new Kustomize-native P5 deploy repo with an
app-of-apps root; repo name now decided: Golden-Fleece-GitOps); the old repo's `p5-deploy-prep` branch is **ABANDONED, not merged**; service split **B** accepted (`game-api`, `session-store`, `hint`);
fresh cluster (minikube about 4.5 GB / 4 CPUs, Calico, Argo CD reinstalled from scratch; P1 is gone from it); Image Updater as an Argo Application; deploy key rotated every 90 days;
repos go private after the demo; log sidecars mount the log `emptyDir` read-only; the facilitator allows microservices and a second deploy repo (owner-reported). Decided since (closed by the parent, 2026-11-29):
the app repo layout (three repos, owner 2026-11-28), the per-pod shipper outage thresholds (ADR 0009 second addendum, accepted by the owner 2026-11-28) and the GitOps details of the Image Updater (GitOps plan and ADR 0017 approved by the owner 2026-11-29). Text marked "history" or "P1-only" describes the
old deploy repo `ARGO-CD-GitOPS-Deployments` and its abandoned P5 branch; it is kept, not deleted, and is **not** part of the P5 design. Owner decisions
recorded: ADR 0001 accepted (option 2: Argo CD Image Updater with promotion controls; no dispatch token in the P5 repo); ADR 0002 accepted (NGINX at the edge); ADR 0004 accepted (frontend libraries); ADR 0005 accepted (HTTPS at NGINX with mkcert, option a); ADR 0008 accepted
(7x7 board, random walls on every New game, `reference` fixed); ADR 0010 accepted (board constants, random treasures, computed move budget);
ADR 0009 accepted 2026-11-28 (Fluent Bit sidecar ships NGINX JSON logs to Loki, label `session` only); hints stay in scope.
Focus: the backend is the showcase (section 17); the frontend must still look polished.
Each stack still gets a deep dive; sections marked `pending deep dive` or `TBD (blocked: ...)` are not decided.
Decisions that are costly to reverse live in [adr/](adr/); `Proposed` ones (the ADR 0011 app-repo-layout sub-decision, the ADR 0009 second addendum and the rest of the 0001 addendum) wait for the owner (section 15). ADR 0006 and 0007 are Accepted (2026-11-28).
Companion docs: api-endpoints.md (planning notes, not in this repo), variable-description.md (planning notes, not in this repo),
checklist.md (planning notes, not in this repo).

## 1. Purpose and scope

**What it does.** A browser treasure-hunt game. The player moves on a grid (the supplied 3x3 `reference` board, or the 7x7
board with random walls, chosen with the start field `boardId`; ADR 0008); the C# rules decide whether each
move is legal; the state is stored in SQLite; an optional hint comes from a simulated model through an adapter.
The whole thing is deployed by GitOps (GitHub Actions to GHCR to Argo CD) onto the owner's minikube on a MacBook Air M2
(arm64).

**Game contract (reference board, from the project rules).**
- Action: a move North, East, South or West. North = y-1, east = x+1.
- State (verified, `S/Rules/Models.cs:21-26`): `position {x,y}`, `movesRemaining`, `score`, `collected` (treasure ids), `status` (`playing`, `won` or `lost`). The session envelope is `{ sessionId, boardId, state, id }`, where `id` equals `sessionId` (`S/Api/Contracts.cs:7-15`). A session id is `Guid.NewGuid().ToString("N")`, 32 hex characters (`S/Api/Routes.cs:33`).
- Action (verified, `S/Rules/Rules.cs:24-26`): `{ "type": "move", "direction": "north" | "east" | "south" | "west" }`. Only one action type exists.
- Completion (verified, `S/Rules/Rules.cs:35-55`): a move costs 1; entering a cell with an uncollected treasure adds its `Value` to the score once; the status is `won` when the player is on the exit AND all treasures are collected, else `lost` when `movesRemaining` reaches 0, else `playing`. The win check comes before the loss check, so a win on the last move counts. East/East/South/South from (0,0) wins with
  score 10 (`P5:89-90`). Rejection reasons, checked in this order (`S/Rules/Rules.cs:23-33`): `GAME_COMPLETE`, `INVALID_ACTION`, `EDGE`, `WALL`. A rejection returns the unchanged state and costs no move (`S/Rules/Rules.cs:58-59`). The API maps `WALL` and `EDGE` to `ILLEGAL_ACTION` (409), `GAME_COMPLETE` to `GAME_COMPLETE` (409) and anything else to `INVALID_REQUEST` (`S/Api/Contracts.cs:53-59`).
- Boards (ADR 0008 and ADR 0010, Accepted 2026-11-28): the enhanced board is **7x7** (the facilitator allows it, owner-reported). The rules
  core is generic over size. Start (0,0) and exit (6,6) are fixed. On every New game or reset a `BoardGenerator` application service
  places **3 treasures** (10 each) and **10 walls** at random cells (nothing overlaps, nothing on the start or exit) with an injected
  seeded random source. A BFS checks that the start reaches every treasure and the exit; it retries up to 100 attempts, then falls back
  to a known-good layout. The **move budget is computed per board**: the shortest route (start, all 3 treasures in the best of 6 orders, exit)
  plus 10 extra moves, so every board is provably winnable. Walls, treasures, budget and seed are stored with the session and never regenerated on load; the
  seed is logged at creation and **not returned by the API**. `reference` stays selectable and fixed (`{"boardId":"reference"}`, from the manual),
  so criterion 1 and the supplied checks still pass. **Do the supplied rules accept a 7x7 board? Yes, the rules library does; the rest of the package does not** (verified): the edge check reads `board.Width` and `board.Height` (`S/Rules/Rules.cs:32`), and walls, treasures, exit and budget all come from the `Board` argument (`S/Rules/Rules.cs:18-19,33,39,51`). But the API owns ONE constant 3x3 board (`ReferenceBoard`, `S/Api/Contracts.cs:21-35`), ignores the session's `boardId` when it calls the rules (`S/Api/Routes.cs:34,70,89`), returns 404 for any other `boardId` (`S/Api/Routes.cs:31`), stores only `BoardId` and `StateJson` (`S/Api/GameDb.cs:9-14`) and the browser CSS is fixed at 3 columns (`S/Api/wwwroot/styles.css:6`). The package has no generator, seed or BFS (`S/Rules/Rules.csproj:2`). The work is listed in section 18, conflict 3.
  Owner-confirmed 2026-11-28: the 7x7 game completes on the exit with all 3 treasures (score 30).

**Baseline (the manual) vs extended (the owner's plan).**

| | Baseline (manual) | Extended (owner plan, takes precedence) |
|---|---|---|
| Frontend | plain `wwwroot` page | TypeScript + React + JavaScript (decided); Motion, canvas-confetti, TanStack Query, Tailwind (accepted, ADR 0004), with Apple-style screen transitions |
| Backend | one ASP.NET Core API | C# (.NET) microservices, split B accepted 2026-11-28: `game-api`, `session-store`, `hint` (section 17.3); the facilitator allows microservices (owner-reported) |
| Entry point | API serves the page | NGINX as the single HTTPS entry point: serves the React build and proxies `/api` (ADR 0002 Accepted; HTTPS ADR 0005 Accepted) |
| Board | one 3x3 board | 7x7 with random, validated, stored walls and treasures and a computed move budget on every New game, plus the fixed 3x3 `reference` (ADR 0008 and 0010, Accepted) |
| Edge safety | none stated | rate limit, size limit and request id at NGINX and again in each service (section 17.4) |
| Hint path | API calls the simulated hint adapter | hint service calls the simulated model only through an enforced egress gateway (ADR 0003, Accepted): allowlist, timeouts, limits, audit log, NetworkPolicy default-deny; timeout, retry and circuit breaker in the C# resilience policy (ADR 0006) |
| Deploy | classroom `release.py` | a new P5 deploy repo (Kustomize-native, app-of-apps; ADR 0011, **Accepted**; the facilitator allows a second deploy repo, owner-reported) + a freshly installed Argo CD on minikube; Argo CD Image Updater promotes released images through a reviewed PR (ADR 0001, Accepted; addendum Proposed) |

**In scope.** The seven acceptance criteria (section 12), the owner's stack, the deploy route, Loki/Grafana tracing.
**Out of scope** (brief): authentication, multiplayer, a new database, a live model or credentials, another
deployment platform. The supplied package supports only the reference treasure-hunt contract.

## 2. C4 diagrams (Mermaid)

### L1 System context

```mermaid
flowchart LR
  owner["Owner (reviews PRs, runs setup once)"]
  player["Player (browser)"]
  game["Treasure-hunt game on minikube"]
  gh["GitHub (Golden-Fleece-Quest-Web, Golden-Fleece-Quest-Services, Golden-Fleece-GitOps per ADR 0011; all private after the demo)"]
  ghcr["GHCR (public images)"]
  argo["Argo CD (in minikube)"]
  player -->|"HTTPS via port-forward (ADR 0005)"| game
  owner -->|"git push, PR review"| gh
  gh -->|"CI pushes images on release (ADR 0001)"| ghcr
  updater["Image Updater (in minikube, argocd namespace)"]
  updater -->|"polls tags (HTTPS)"| ghcr
  updater -->|"SSH deploy key: writes digest to branch image-updates"| gh
  owner -->|"reviews and merges the PR to main"| gh
  argo -->|"pulls main (HTTPS)"| gh
  argo -->|"applies manifests"| game
  game -->|"image pull (HTTPS)"| ghcr
```

### L2 Containers (NGINX accepted, ADR 0002; HTTPS accepted, ADR 0005; NGINX egress gateway accepted, ADR 0003, dashed = enforced by Calico policy)

The service split behind NGINX is **B** (accepted 2026-11-28, section 17.3): `game-api`, `session-store` (the only owner of the SQLite file) and `hint`. Per-pod numbers are `TBD (blocked: Mac)`.
NGINX and the React build are one component, named `harbour` (one image, `ghcr.io/<owner>/golden-fleece-quest-web/harbour`; one pod) in the frontend namespace. Comment used wherever it is defined: "the edge proxy: TLS, static files, /api routing". "Edge" stays the role name in the text below.

```mermaid
flowchart TB
  browser["Browser"]
  subgraph feNs["namespace prefix-frontend"]
    harbour["harbour (edge proxy, NGINX): TLS, serves React build, proxies /api"]
    shipper["Fluent Bit sidecar (ADR 0009)"]
    logfile[("emptyDir: NGINX JSON log file (ADR 0009)")]
    tlsSecret[("Secret: TLS cert, created by hand on the Mac, not in Git")]
  end
  subgraph beNs["namespace prefix-backend"]
    subgraph apiPod["game-api pod"]
      api["game-api: C# routes + pure rules core + hint client + session-store client"]
    end
    subgraph storePod["session-store pod (Recreate, owns the PVC)"]
      store["session-store: small HTTP API + SQLite adapter"]
    end
    db[("SQLite file on PVC at /data")]
    subgraph hintPod["Hint service pod (own pod, ADR 0003 addendum E1)"]
      hint["Hint service"]
    end
  end
  subgraph egNs["namespace prefix-egress (accepted, ADR 0003)"]
    subgraph egPod["Egress gateway pod"]
      egress["NGINX egress gateway: allowlist, timeouts, limits, audit log"]
      egShipper["Fluent Bit sidecar (ADR 0003 addendum E3, ADR 0009 pattern)"]
      egLog[("emptyDir: gateway JSON audit log")]
    end
  end
  subgraph extNs["namespace prefix-external (accepted, ADR 0003)"]
    model["Supplied Node hint server, run as the simulated external model, own pod (HINT_MODE: success, validation, timeout; ADR 0003 addendum E2)"]
  end
  subgraph obsNs["namespace prefix-observability"]
    collector["Supplied Python collector, containerised (action spans to Loki; ADR 0013, Accepted)"]
    loki["Loki"]
    grafana["Grafana"]
  end
  browser -->|"HTTPS / and /api"| harbour
  tlsSecret -.->|"mounted read-only"| harbour
  harbour -->|"HTTP /api, X-Request-Id, traceparent, only this path allowed by NetworkPolicy"| api
  api -->|"HTTP load and save session, resilience policy"| store
  store -->|"file I/O"| db
  api -->|"HTTP hint request, resilience policy"| hint
  hint -.->|"HTTP via gateway Service, X-Request-Id, only path allowed by NetworkPolicy"| egress
  egress -.->|"HTTP to model Service, only path allowed by NetworkPolicy"| model
  egress -->|"writes JSON audit log"| egLog
  egShipper -->|"tails, mount is read-only"| egLog
  egShipper -.->|"HTTP push, label session, requestId in the line; only egress to Loki allowed by NetworkPolicy"| loki
  harbour -->|"writes JSON access and error log"| logfile
  shipper -->|"tails, mount is read-only"| logfile
  shipper -->|"HTTP push, label session, requestId in the line"| loki
  api -->|"HTTP POST /v1/action-spans, JSON, COLLECTOR_URL (S/Api/Telemetry.cs:14,69)"| collector
  collector -->|"HTTP push /loki/api/v1/push, labels job and session, requestId in the line"| loki
  grafana -->|"HTTP query"| loki
```

NGINX writes its JSON log to a shared `emptyDir` file (and to stdout); the Fluent Bit sidecar tails it and pushes to Loki
(ADR 0009, Accepted 2026-11-28). The edge 429 and 413 lines are then in
Grafana next to the service lines, joined by the same request id (proven once it runs on the Mac). ADR 0005 and ADR 0009 both assume NGINX (ADR 0002, Accepted 2026-11-28). (History: the old repo's profile had separate
frontend and backend port-forwards; it is not used for P5.) The new P5 deploy repo (ADR 0011, Accepted; M5e) is built for the single NGINX origin from the start. Both log sidecars mount the log `emptyDir` **read-only** (owner decision 2026-11-28; ADR 0009 second addendum): only NGINX writes the file, so a compromised shipper cannot alter the evidence.
Egress is **enforced**, not conventional (ADR 0003, Accepted 2026-11-28, option 1): the backend namespace has default-deny egress, the hint pod may reach only the gateway and DNS, and only the gateway may reach the model; the API pod's own rules (Loki push, hint call) are follow-up E1 (hint as its own pod: recommended yes). The gateway audit log is shipped by a Fluent Bit sidecar in the gateway pod (E3, decided 2026-11-28). A NetworkPolicy rule allows egress from the `prefix-egress` gateway pod to Loki (port `TBD (blocked: Loki Service port, Mac)`) in addition to the model and DNS; the sidecar shares the gateway pod's network, so this one rule covers it. Enforcement needs Calico (`minikube start --cni=calico`, a destructive recreate, owner's call; section 8a). No service mesh: Istio ambient is deferred (see section 8a).

### L3 Components of the API

Split B (accepted 2026-11-28): these components live across the three services. `game-api` holds routes, the pure rules core, the start-game use case, `BoardGenerator`, the validator, the hint client and telemetry; `session-store` holds the storage adapter (SQLite) behind a small HTTP API; `hint` holds the hint adapter. The exact file and project layout is `TBD (backend deep dive)`. The supplied package's boundaries must stay: browser, routes, rules, storage transaction, hint
handoff, telemetry.

Names in the diagram: those marked `(supplied)` exist in the package (cited below); those marked `(new)` are added by this plan.

```mermaid
flowchart LR
  subgraph gameApi["game-api"]
    routes["Routes.cs: MapRoutes (supplied)"]
    plumbing["Middleware: UseLabHeaders and UseErrorMapping (Shared), UseRequestGate (supplied, own file)"]
    rules["Rules library: Rules.EvaluateMove, Board, GameState (supplied, pure)"]
    gameRulesPort["IGameRules (supplied, Contracts.cs)"]
    storePort["ISessionStore (supplied, Contracts.cs)"]
    storeClient["HttpSessionStoreClient (built, step 4, implements ISessionStore)"]
    hintClient["HintClient (supplied, now calls the hint service)"]
    telemetry["Telemetry, CollectorExporter (supplied)"]
    resilience["Resilience pipelines: timeout, retry, breaker (new, ADR 0006)"]
    openapiDoc["OpenAPI document from route metadata (new, ADR 0006)"]
    startGame["StartGame use case (new)"]
    generator["BoardGenerator (new, ADR 0008)"]
    randomSource["IRandomSource, SeededRandom (new)"]
    validator["Boards library: BoardValidator, BFS, shortest route (new, pure, shared with session-store since step 6b, owner 2026-11-29)"]
    boards["IBoardProvider, ReferenceBoard (supplied constant) and stored boards (new)"]
  end
  subgraph sessionStore["session-store (new service, code moved from Api)"]
    storeRoutes["Store routes (new)"]
    sqliteStore["SqliteStore (supplied, moved)"]
    gameDb["GameDb, SessionRow, Migrations (supplied, moved)"]
    idemStore["IdempotencyKeys table, Version column, cleanup on write (new, ADR 0007)"]
    storeValidator["Create runs BoardValidator from the Boards library, 400 INVALID_REQUEST (step 6b, DONE at bd354e9)"]
  end
  subgraph hintSvc["hint (new C# service)"]
    hintRoutes["Hint routes (new)"]
    hintModelClient["IHintModelClient (new)"]
  end
  routes --> gameRulesPort --> rules
  routes --> storePort
  storePort -.implemented by.-> storeClient
  storeClient -->|"HTTP"| storeRoutes --> sqliteStore --> gameDb
  routes --> hintClient -->|"HTTP"| hintRoutes --> hintModelClient
  routes --> telemetry
  routes --> openapiDoc
  storeClient --> resilience
  hintClient --> resilience
  sqliteStore --> idemStore
  storeRoutes --> storeValidator --> validator
  plumbing --> routes
  routes --> startGame
  startGame --> generator --> randomSource
  generator --> validator --> rules
  startGame --> boards
  startGame --> storePort
```

Citations for the supplied names: `Routes.cs:11-15`, `Plumbing.cs:22-32,36-54,66-80,83-89` (`S/Api/`); `ISessionStore` and `IGameRules`: `S/Api/Contracts.cs:38-69`; `HintClient`: `S/Api/HintClient.cs`; `Telemetry` and `CollectorExporter`: `S/Api/Telemetry.cs:14,23-31`; `SqliteStore`: `S/Api/SqliteStore.cs:14-37`; `GameDb` and `SessionRow`: `S/Api/GameDb.cs:9-32`; `ReferenceBoard`: `S/Api/Contracts.cs:21-35`; `Rules`, `Board`, `GameState`, `Position`, `Treasure`: `S/Rules/Rules.cs`, `S/Rules/Models.cs:6-26`. `IBoardProvider` is the Week 4 name for the board seam (week4-coding-standards.md C8); whether the supplied `IGameRules` already covers it is `TBD (blocked: read S/Api/Contracts.cs:38-69 in full when the code is copied)`.

Request-id, rate-limit and size-limit middleware sit in front of Routes (section 17.4). The board loader reads the JSON
the board constants (`reference` and the 7x7 values) and the one fallback file at startup and hands plain values to the use case. In the package, `Routes` always passes `ReferenceBoard.Value` to the rules (`S/Api/Routes.cs:34,70,89-90`); the change is that it loads the session's stored board instead.
Only `BoardGenerator` and the random source touch randomness; the generator calls the pure validator (BFS) after placing
walls and treasures, then the pure shortest-route calculation to set the move budget. The move path reads the stored board through the storage adapter and never calls the generator.

Dependency rule: arrows point at the rules core. The core has no I/O, clock or randomness and never mutates inputs.
How these boxes map onto the three services is stated above (split B); the exact project layout is Q3, still for the backend deep dive.

## 3. Deployment diagram

Design (ADR 0011 Accepted 2026-11-28; ADR 0001 addendum, parts Proposed) with the accepted egress gateway (ADR 0003, NGINX, Calico policy; no mesh). The cluster is a **fresh** minikube, about 4.5 GB / 4 CPUs with Calico (section 8a); P1 is gone from it. The old deploy repo is history and is not drawn.

```mermaid
flowchart TB
  subgraph github["Runs in GitHub"]
    appRepo["Golden-Fleece-Quest-Web and Golden-Fleece-Quest-Services: CI builds, tests, scans, pushes images; moves tag release only on a published release"]
    deployRepo["Golden-Fleece-GitOps: main (protected) and branch image-updates; CI validates PRs"]
  end
  ghcr["GHCR: one image per component, resolved to a digest"]
  subgraph mac["Runs on the Mac (fresh minikube, 4 CPU / 4608 MB with Calico, owner's recreate)"]
    subgraph argocd["namespace argocd"]
      root["Root Application p5-root, project p5 (applied once by hand)"]
      children["Child Applications, one per namespace or component, sync waves, prune off, selfHeal on"]
      updater["Image Updater controller (1 pod), installed by an Argo Application"]
      deployKey[("Secrets made by hand, not in Git: updater write key, Argo repo read credential once private")]
    end
    subgraph pf["prefix-frontend"]
      feDep["harbour (NGINX + React), Fluent Bit sidecar, emptyDir"]
      tlsSecret[("Secret: TLS, made by hand")]
    end
    subgraph pb["prefix-backend"]
      beDep["game-api, session-store (Recreate) and hint Deployments + Services"]
      pvc[("PVC 1Gi RWO at /data")]
      mig["initContainer migrate"]
      pol["NetworkPolicy: default-deny egress"]
    end
    subgraph pe["prefix-egress"]
      egDep["NGINX egress gateway + Service"]
    end
    subgraph px["prefix-external"]
      modelDep["Simulated model Deployment + Service"]
    end
    subgraph po["prefix-observability"]
      lokiDep["Loki and Grafana Deployments + Services"]
    end
  end
  appRepo -->|"push"| ghcr
  updater -->|"polls tag release"| ghcr
  deployKey -.->|"read by"| updater
  updater -->|"SSH: commit digest to image-updates"| deployRepo
  deployRepo -->|"PR, CI checks, owner review, merge to main"| deployRepo
  root -->|"pulls apps/ on main"| deployRepo
  root --> children
  children -->|"pulls overlays/installation/component"| deployRepo
  children --> feDep
  children --> beDep
  children --> egDep
  children --> modelDep
  children --> lokiDep
  ghcr -->|"image pull by digest"| feDep
  ghcr -->|"image pull by digest"| beDep
  ghcr -->|"image pull by digest"| egDep
  mig --> pvc
  beDep --> pvc
  tlsSecret -.->|"mounted read-only"| feDep
```

Hand-applied once on the Mac (admin steps, not app changes), in this order (ADR 0011 decision record): (1) install Argo CD (pinned version `TBD (blocked: network)`, scan pending); (2) create the namespaces and the Secrets made by hand: the TLS Secret (ADR 0005), the Image Updater deploy key (write access to the P5 deploy repo only; ADR 0001, rotated every 90 days or at once on a leak) and, once the repos are private, a repository Secret so Argo can read; (3) apply the root Application. The `bootstrap/` directory holds the Namespaces, AppProject `p5` (and `p5-platform` if the updater's install needs a CRD) and the root Application. The five
namespaces are created by the bootstrap so the project needs no cluster-scoped rights (ADR 0011). NetworkPolicies live in `base/network-policies/` and are
synced first (wave -1). Enforcement needs a policy-capable CNI (Calico); whether the Mac has one today is `TBD (blocked: Mac check)` and the Calico recreate is destructive and the owner's call (ADR 0005, ADR 0003 Accepted).

Nothing in GitHub contacts the Mac: the controller on the Mac reaches out to GHCR and GitHub (ADR 0001). The new Argo has one deploy repo (the P5 one); there is no second parent and no ownership guard to coexist with.

**History (old deploy repo `ARGO-CD-GitOPS-Deployments`; ADR 0011 accepted, branch `p5-deploy-prep` abandoned 2026-11-28):** the parent `cd-bootstrap`, the child `cd-hash` directory source, `scripts/setup-mac.sh`,
the ownership guard, `render_stack.py`, `deploy-stack.yml` and `projects/p5-game.json` were P1 or an abandoned P5 attempt. They are not reinstalled and not part of the P5 design. Source of the old facts: `prepared-deploy-for-mac/README.md`, `scripts/render_stack.py`, `scripts/render.py`. The earlier fallback (P5 as a Kustomize child of the old parent) is **closed**.

## 4. Sequence diagrams

Real paths are in api-endpoints.md (planning notes, not in this repo) (section S, verified); the `/api` prefix in front of them is the one NGINX forwards unchanged, because the package's paths already start with `/api` (`S/Api/Routes.cs:11-15`). Flows below show the planned design; the baseline (one process) is the same without the `session-store` and `hint` hops. NGINX (ADR 0002, Accepted) is at the edge in every flow, and the service layer of section 17.4 still applies behind it; the If-Match branch only if ADR 0007 is accepted.

### 4.1 A move: accepted and rejected

```mermaid
sequenceDiagram
  participant B as Browser
  participant G as NGINX
  participant A as API
  participant R as Rules core
  participant S as SQLite
  B->>G: POST action (direction)
  G->>G: end TLS, check size and rate, set X-Request-Id from request_id, keep traceparent
  alt body too large (edge)
    G-->>B: 413 + X-Request-Id (never reaches the API)
  else rate limit hit (edge)
    G-->>B: 429 + Retry-After + X-Request-Id (never reaches the API)
  else passed the edge
    G->>A: forward with X-Request-Id, traceparent, optional If-Match, optional Idempotency-Key
    A->>A: request-id middleware, service rate limit, body size limit
    alt service rate limit or body size limit hit
      A-->>B: 429 with Retry-After, or 413, plus requestId (nothing written)
    else within limits
      A->>S: read stored state, Version and board (session-store also checks the key table)
      alt Idempotency-Key seen with the same body (ADR 0007)
        S-->>A: stored status and body
        A-->>B: replay of the first response (no second move)
      else Idempotency-Key seen with a different body
        A-->>B: 422 IDEMPOTENCY_KEY_REUSED + requestId (nothing written)
      else stale If-Match (ADR 0007, optional)
        A-->>B: 412 STALE_VERSION + requestId (nothing written)
      else new key or no key
        A->>R: decide(board, state, action)
      end
      alt legal move
        R-->>A: new state
        A->>S: one transaction: move, Version + 1, store key and response, delete keys older than 24 h
        A-->>B: 200 new state + ETag + requestId
      else WALL, EDGE, INVALID_ACTION, GAME_COMPLETE
        R-->>A: rejection reason
        A-->>B: error status + code + requestId (nothing written)
      end
    end
  end
  B->>A: GET state (independent check)
  A-->>B: stored state (unchanged after a rejection)
```

### 4.2 A hint: success, validation fallback, timeout fallback

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as API
  participant S as SQLite
  participant H as Hint service
  participant M as Simulated model
  B->>A: request hint (session id only)
  A->>S: read own stored state and board (authoritative; the browser sends no state)
  A->>H: state and board, not the browser copy (timeout, retry with jitter, circuit breaker: ADR 0006)
  H->>M: ask (through the egress gateway if ADR 0003 is accepted: flow 4.8)
  alt success
    M-->>H: advice
    H-->>A: advice
    A->>A: check advice is a permitted action
    A-->>B: 200 hint
  else advice fails validation
    A-->>B: 200 fallback hint, reason validation
  else timeout
    H-->>A: model timeout, or the hint-to-gateway breaker is open
    A-->>B: 200 fallback hint, reason timeout or unavailable
  else hint service unreachable, or the game-api breaker to hint is open (Q4, owner 2026-11-28)
    A-->>B: 503 HINT_UNAVAILABLE with requestId, state unchanged
  end
  Note over A,S: game state is never written by a hint
```

Verified: a fallback is a **200** with `source: "fallback"` and an explanation `Fallback (<why>): <dir> is the first permitted direction in N, E, S, W order.` (`S/hint-server/server.mjs:73-76`; `S/Api/Routes.cs:79-96`); a success is a 200 with `source: "model"`. `503 HINT_UNAVAILABLE` is used only when the hint server is unreachable or answers non-2xx or the API client's 5 s timeout fires (`S/Api/HintClient.cs:31-35,48`); this is "different from a model timeout" (`LAB10:29-30`). `hint` is `null` when the state is not `playing` or no direction is permitted (`S/hint-server/server.mjs:33`). On the 7x7 board
(ADR 0008) the hint is more useful because random walls and distance matter; the hint reads the stored walls, not a regenerated board; the adapter's validation step still accepts only an
action the rules would permit from the stored position, and compares stored state before and after (unchanged). Hint
requests pass the same edge and service rate limits as moves (section 17.4).

### 4.3 Restart with the retained database

```mermaid
sequenceDiagram
  participant K as Kubernetes
  participant I as migrate initContainer
  participant A as API
  participant V as PVC /data/game.db
  K->>I: start pod (Recreate: old pod already gone)
  I->>V: run explicit --migrate
  I-->>K: "No pending migrations" (expected on restart)
  K->>A: start API container
  A->>V: open existing database
  A-->>K: readiness probe passes
  Note over A,V: GET with the original session id returns every state field, including the stored walls, treasures and move budget (the seed stays server-side)
```

New game creates a new session row with a new layout (flow 4.7). Deleting storage destroys all sessions and is never a reset.
On restart the board comes from the stored walls, treasures and budget; the generator is not called (acceptance 3).

### 4.4 Release to sync (ADR 0001: Image Updater)

```mermaid
sequenceDiagram
  participant O as Owner
  participant AR as App repo Actions
  participant GH as GHCR
  participant IU as Image Updater (Mac)
  participant DR as Deploy repo
  participant AC as Argo CD on Mac
  participant K as minikube
  O->>AR: merge reviewed PR to main (every build gets tag sha-commit)
  O->>AR: publish a GitHub release (tagged commit on main)
  AR->>AR: build, test the built artifact, vulnerability gate
  AR->>GH: push amd64 + arm64 with tag vX.Y.Z (only after the gates pass), print the digest
  AR->>GH: move tag release to the new digest (ONLY on a published release; ADR 0001 addendum, Proposed)
  IU->>GH: poll tag release, digest strategy (sha-commit and vX.Y.Z are not followed)
  GH-->>IU: new digest for release
  IU->>DR: SSH deploy key: commit digest to branch image-updates
  O->>DR: open PR image-updates to main (or a workflow opens it)
  DR->>DR: CI checks: kustomize build, schema, policy, digest exists for amd64 and arm64 (and equals what release points to now)
  O->>DR: compare digest with the release run, review comment, merge (main is protected)
  AC->>DR: pull main (root app p5-root; no old guard)
  AC->>K: apply, health probes gate readiness
  K->>GH: pull by digest
```

In plain words: a release in the app repo makes a tagged, tested image; a small controller in the cluster notices it and proposes the digest on a
side branch; the owner reviews and merges the pull request; only then does Argo CD change the cluster. Bootstrap (first deploy): install Argo CD, create the namespaces and Secrets, apply the root Application (ADR 0011, Accepted); the first digests are one reviewed PR to the overlay in the new repo. (History: the old route was a manual `deploy-stack.yml` run in the old repo; it is not used.)
The release-tag mechanics above are the ADR 0001 addendum: M1 and M3 are Accepted (2026-11-28); the rest of the addendum stays Proposed until the owner says otherwise.

### 4.5 Known-good rollback

```mermaid
sequenceDiagram
  participant O as Owner
  participant DR as Deploy repo
  participant AC as Argo CD
  participant K as minikube
  participant AR as App repo rollback workflow
  participant REG as GHCR release tag
  participant IU as Image Updater
  alt emergency path
    O->>DR: revert PR on main (or a PR pinning the previous digest)
    DR->>DR: CI checks, review, merge
    Note over DR: then retag release (next step) and close the stale PR, or the updater re-proposes the bad digest
  end
  O->>AR: run rollback with version v1.2.0 (or roll forward: cut v1.3.1)
  AR->>REG: retag release to the v1.2.0 digest
  AR->>AR: run summary records who, when, from digest, to digest
  IU->>REG: poll release, digest changed
  IU->>DR: proposes the known-good digest on image-updates
  O->>DR: PR gate (CI, digest check, compare with run summary), merge
  AC->>DR: pull main
  AC->>K: roll images back (PVC untouched, prune off)
  Note over K: an older image must read the newer schema: migrations are expand then contract
  Note over REG,DR: release tag is the intended release; main and the registry agree again
```
Mechanics, the problem with reverting only `main`, and the audit trail are in the ADR 0001 addendum M3 (Accepted 2026-11-28). The retag is not a Git change: the trail is the rollback run record plus the deploy-repo PR.

### 4.6 requestId tracing

```mermaid
sequenceDiagram
  participant B as Browser
  participant G as NGINX
  participant A as API
  participant L as Loki
  participant GR as Grafana
  B->>G: failing action
  G->>A: X-Request-Id: id (NGINX request_id; a client value is not trusted at the edge)
  A->>A: middleware keeps the incoming id, or makes one if missing
  A-->>B: error + requestId (same id) + X-Request-Id response header
  A->>A: JSON console log line on stdout: "Game action {RequestId} completed {Status} {Outcome} {TraceId}" (S/Api/Program.cs:55-56)
  A->>L: span game.action with tags requestId, status, outcome, traceId, durationMs, posted to the collector, which pushes to Loki (see S/Api/Program.cs:46-54, S/Api/Telemetry.cs:45-62 and collector.py:79-84)
  Note over A: injected SAVE_FAILED fault is the planned failing case (header X-Training-Failure after-write plus env TRAINING_FAILURES=1, S/Api/Plumbing.cs:9-16)
  G->>L: edge log line with the same id, pushed by the Fluent Bit sidecar (ADR 0009)
  GR->>L: query by requestId
  Note over G: until the sidecar runs on the Mac, the proof is kubectl logs of the NGINX pod
  Note over B,GR: id seen in browser = NGINX line = API line = Grafana rows; then GET proves stored state
```

An edge 429 or 413 never reaches the API, so its only Grafana row is the NGINX line; the same filter finds it.

### 4.7 New game on the 7x7 board (ADR 0008 and ADR 0010)

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as API (start-game use case)
  participant G as BoardGenerator
  participant V as Validator (pure BFS and shortest route)
  participant S as SQLite
  participant L as Log (stdout)
  B->>A: start with boardId
  alt boardId is reference
    A->>S: write session with the fixed reference board and budget 6
  else boardId is the 7x7 board
    A->>G: generate(template, seed from the injected seed source)
    loop up to MaximumGenerationAttempts (100)
      G->>G: place 3 treasures and 10 walls on the 47 cells that are not start or exit, no overlap
      G->>V: does the start reach every treasure and the exit?
      V-->>G: yes or no
    end
    alt a layout passed
      G->>V: shortest route over the 6 treasure orders
      V-->>G: route length
      G-->>A: walls, treasures, budget = route length + 10, seed
    else every attempt failed
      G-->>A: known-good fallback board and its budget (warning logged with the seed)
    end
    A->>S: write session with boardId, walls, treasures, budget and seed in one transaction
    A->>L: board created: seed, requestId, sessionId
  else unknown boardId
    A-->>B: client error and requestId, nothing stored
  end
  A-->>B: 200 session with walls, treasures and movesRemaining (no seed)
  B->>A: GET state (independent check: same board)
```

The loop stops at the first passing layout. Moves and hints read the stored board; only this flow calls the generator. The budget is computed once, here, and stored.

### 4.8 Hint call through the egress gateway (ADR 0003, Accepted): allowed, blocked, bypass, timeout

```mermaid
sequenceDiagram
  participant H as Hint service (prefix-backend)
  participant NP as NetworkPolicy (CNI)
  participant E as Egress gateway NGINX (prefix-egress pod)
  participant S as Fluent Bit sidecar (same pod, emptyDir log)
  participant M as Simulated model (prefix-external)
  participant L as Loki and Grafana
  Note over H: hint service is its own pod (E1)
  alt allowed destination, model answers
    H->>E: POST hint, X-Request-Id, connect and read timeouts set
    E->>E: allowlist ok, rate and size ok, no retry
    E->>M: forward with the same X-Request-Id
    M-->>E: advice
    E-->>H: 200 advice
    E->>S: audit line to the emptyDir file: requestId, destination, 200, duration, bytes
    S->>L: push, label session (NetworkPolicy: egress pod to Loki allowed)
  else destination not on the allowlist (demo 1)
    H->>E: request to another path or host
    E-->>H: 403
    E->>S: audit line to the emptyDir file: requestId, destination, 403
    S->>L: push, label session
  else direct bypass attempt (demo 2)
    H->>NP: connect straight to the model Service
    NP--xH: dropped (no reply; needs an enforcing CNI)
  else model in timeout mode (demo 3)
    H->>E: POST hint
    E->>M: forward
    M--xE: no answer before the read timeout
    E-->>H: 504
    E->>S: audit line to the emptyDir file: requestId, 504, duration
    S->>L: push, label session (if Loki is down the sidecar retries a bounded number of times then drops; the 504 is already sent)
    H->>H: circuit breaker counts the failure; fallback hint, reason timeout; stored state unchanged
  else model in validation mode (evidence item 4)
    H->>E: POST hint
    E->>M: forward
    M-->>E: the impossible direction (owned patch to server.mjs, instead of its own fallback)
    E-->>H: 200 advice
    H->>H: C# validator rejects it; fallback hint, reason validation; stored state unchanged
  end
```

Q44 decided (owner, 2026-11-28, ADR 0003 addendum): (a) the gateway read timeout is about 300 ms, below the Node server's `HINT_DEADLINE_MS` of 400 ms (`server.mjs:19`), because the gateway must time out first or the Node server's own fallback hides the timeout; (b) our copy of `server.mjs` returns the impossible direction in validation mode instead of falling back itself (lines 69 to 76). A RED then GREEN test proves each.

The C# client's own timeout is longer than the gateway's read timeout, so the gateway 504 is the normal timeout signal and the client timeout is the backstop (ADR 0006). The hint never writes game state.

## 5. API endpoints

Summary: the supplied package has **7 endpoints on the API host** (`GET /api/boards/{id}`, `POST /api/sessions`, `GET /api/sessions/{id}`, `POST /api/sessions/{id}/actions`, `POST /api/sessions/{id}/hint`, `GET /health`, `GET /healthz`), **2 on the hint server** (`POST /api/hint`, `GET /healthz`) and **3 on the collector** (`POST /v1/action-spans`, `GET /healthz`, `GET /mock/query`), all verified in code; every error body is `{ code, message, requestId }`. The full table, each row
with its source, is in api-endpoints.md (planning notes, not in this repo); the planned P5 additions (boards by `boardId`, the new services, NGINX and egress routes) are in a separate, marked "planned" section there. With NGINX (ADR 0002, Accepted), the browser sees one `https://` origin (ADR 0005): `/` for the React build, `/api` for
services, and the package's paths are used unchanged under that prefix. Extra headers (`ETag`, `If-Match`, `Idempotency-Key`, `traceparent`) are
additive and optional; the new status codes are 412 `STALE_VERSION` and 422 `IDEMPOTENCY_KEY_REUSED` (ADR 0007, Accepted). The OpenAPI document is generated from the routes (ADR 0006), and a test checks it lists every endpoint in api-endpoints.md. The start request carries `boardId` (from the manual; `reference` is the supplied board) and the start response
includes the walls, the treasures and `movesRemaining` of the session's board, and never the seed (ADR 0008, ADR 0010). The
hint operation takes no state from the browser. The edge and service layers add 413 and 429 responses and the
`X-Request-Id` header to every response (table A2 and section 17.4).

## 6. Data model and storage

- Session state fields (verified): the table `Sessions` has three TEXT columns, `SessionId` (key), `BoardId`, `StateJson`; `StateJson` is the whole `GameState` as camelCase JSON (`position`, `movesRemaining`, `score`, `collected`, `status`) (`S/Api/GameDb.cs:9-14,22-32`; `S/Api/Migrations/20261010222958_InitialSessions.cs:13-24`). Walls and treasures are NOT stored, only the board id (`S/Api/GameDb.cs:9-14`), which is why generated boards cannot be restored today. From ADR 0008 and ADR 0010 (Accepted) a session must also keep the generated `walls`, `treasures`, the move budget and the `seed` (stored, never returned). **BUILT in backend step 5 (cb08d5d, migration M2 `AddBoardJsonAndSeed`; ADR 0013): one new nullable TEXT column `BoardJson` (walls, treasures, width, height, start, exit, initial moves) and one nullable INTEGER column `Seed`, added by a second migration (expand step); the supplied `StateJson` is untouched. A row with `BoardJson` null is read as `reference` for its `BoardId`, so an old image still reads a new database (expand-then-contract, ADR 0001 M3). Contract step (making them required) only after no old image can run.** Why a column and not a bigger `StateJson`: the board never changes during a game, so it does not belong in the state that every move rewrites, and the supplied `GameState` type and its fixtures stay unchanged. A restart or reload reads them back; the board is never regenerated on load. New game is a new session with a new layout.
- Boards (ADR 0008; owner decided 2026-11-28, services-plan Q10): the `reference` board and the 7x7 values (size, start, exit) are named constants in code; **one** JSON file, the known-good fallback board with its own treasures, walls and budget, is shipped in the image, read at startup and validated (start and exit inside the grid, no treasure on a wall, exit and treasures reachable by BFS, budget at least the shortest route). An invalid template stops startup. The generated walls, treasures, budget and seed are the per-session board data in SQLite, and the whole board is stored per session (so no template edit can change a live session).
- Board constants (ADR 0010; named, with reasons, in variable-description.md): `BoardSize` 7, start (0,0), exit (6,6), `TreasureCount` 3, treasure value 10, `WallCount` 10, `MaximumGenerationAttempts` 100, `ExtraMovesAllowed` 10. Fallback when every attempt fails: a known-good board (chosen over an error, ADR 0008).
- Store: one SQLite file `/data/game.db` (env `GAME_DB`) on a 1Gi ReadWriteOnce PVC from the default StorageClass.
- Single writer: exactly one service owns the file, and with split B it is `session-store`. `game-api` calls it over HTTP (the `hint` service never calls `session-store`: `game-api` loads the stored state and sends it in the hint request, golden-fleece-quest-services.md (planning notes, not in this repo) section 3.4); no other service mounts the volume. The `session-store` Deployment uses `Recreate` so two pods never share the file. The `migrate` initContainer belongs to `session-store`.
- Migrations: an explicit admin step, run as the `migrate` initContainer (same image, env, volume): `dotnet Api.dll --migrate` with env `STORE=sqlite` and `GAME_DB=/data/game.db` (`S/Api/Program.cs:6,11,27`; `IR/gitops/apps/academy-w5/deployment.yaml:23-31`). Without `STORE=sqlite` it prints `--migrate needs STORE=sqlite and GAME_DB=<absolute path>.` to stderr and exits 2 (`S/Api/Plumbing.cs:120-125`). It never uses `EnsureCreated` (`S/Api/Plumbing.cs:116`). Output (measured): first run `Applied migrations: 20261010222958_InitialSessions` then `Database: <path>`; later runs `No pending migrations. Applied: <names>` (`S/Api/Plumbing.cs:127-133`). With split B the command moves with the code to `session-store`: `dotnet SessionStore.dll --migrate` (decided in the backend deep dive; four migrations M1 to M4, all expand-only, in golden-fleece-quest-services.md (planning notes, not in this repo) section 4). On restart expect `No pending migrations`.
- Concurrency (verified): all `/api/*` requests run one at a time through `SemaphoreSlim(1,1)` (`S/Api/Plumbing.cs:22-32,83-89`), "not a multi-instance database concurrency solution" (`S/Api/Plumbing.cs:18-21`). The store runs `BeginTransactionAsync`, write, `SaveChangesAsync`, optional injected failure, `CommitAsync`; no commit means rollback (`S/Api/SqliteStore.cs:20-36`). There is no row version and no index beyond the key (`S/Api/Migrations/20261010222958_InitialSessions.cs`), so ADR 0007's `version` would be a new column.
- `Version` column per session (ADR 0007, Accepted): `INTEGER NOT NULL DEFAULT 0`, added by an **expand** migration. It rises by one on each accepted move and is returned as an `ETag` header, not a body field. An old image ignores it, so rollback works. Other state fields: unchanged from the supplied package.
- Idempotency table (ADR 0007, Accepted): its own expand migration; one row per `Idempotency-Key` with the session id, a hash of the request body, the response status and body, and the creation time. Retention `IdempotencyKeyRetention` = 24 h (proposed constant); rows older than that are deleted **on write** in the same transaction (no background job). It is written only together with an accepted move, and gets one small row per click, so it stays tiny.
- Retention: the PVC is never pruned (Argo prune off) and survives image rollbacks. **As built (GitOps step 8, GQ8 = B, 2026-11-29): Loki keeps its data on its own 1 Gi PVC `loki-data` (also `Prune=false,Delete=false`, 48 h retention), so evidence survives a Loki restart; it costs disk, not RAM, so the section 8a memory budget is unchanged.** The original wording follows: Loki storage is ephemeral
  (README), so log evidence must be copied out.
- New game vs deleting storage: New game adds a session. Deleting storage loses every session; it is never a reset.

## 7. Configuration

Full list with why: variable-description.md (planning notes, not in this repo). Principle: config comes from env vars, set by a ConfigMap per component in the new deploy repo's `base/` YAML (ADR 0011; no renderer). History: the old renderer injected these keys: `LAB_ENV`, `LAB_SESSION`, `ASPNETCORE_URLS`,
`LOCAL_LOKI_URL`, one `<NAME>_URL` per upstream, and profile `environment` keys such as `GAME_DB`. Application-specific
keys of the new services, the board generation constants (`BoardSize`, `TreasureCount`, `WallCount`, `MaximumGenerationAttempts`, `ExtraMovesAllowed`, seed source; values decided in ADR 0010, code location `TBD`), the log shipper settings (ADR 0009: sidecar image, log directory, `emptyDir` size limit), and the NGINX and TLS settings (listen port, certificate Secret name via the proposed profile key
`tls_secret_name`, rate and size limits at both layers, HSTS max-age), are `TBD (pending deep dive)`; see the NGINX and TLS section of variable-description.md. No secret value is ever
an env var in a ConfigMap (`environment` values are public).

Env vars the supplied package reads (verified; the "why" for each is in variable-description.md, "Backend"): `STORE` (`memory` default, `traced`, `sqlite`; anything else throws, `S/Api/Registrations.cs:24-43`), `GAME_DB` (default `game.db`, container `/data/game.db`, `S/Api/Registrations.cs:35`; `S/Containerfile:9`), `HINT_URL` (default `http://127.0.0.1:5056`, `S/Api/HintClient.cs:44`), `LAB_ENV` (default `local`, `S/Api/Program.cs:29`), `LAB_SESSION` (default `local`, `S/Api/Telemetry.cs:52-62`), `COLLECTOR_URL` (exporter added only if set, `S/Api/Telemetry.cs:23,30-31`), `TRAINING_FAILURES` (`1` enables the injected fault, `S/Api/Registrations.cs:16`), `ASPNETCORE_URLS` (`http://0.0.0.0:8080` in the image, `S/Containerfile:7`); hint server: `HINT_PORT` (5056), `HINT_MODE` (`success` in code, `timeout` in the image), `HINT_DEADLINE_MS` (400) (`S/hint-server/server.mjs:17-19`). The release label is **not** an env var: it is the compiled constant `Release = "known-good"` (`S/Api/Program.cs:9`), returned as `X-Lab-Release`. Design change (Proposed, ADR 0013): read it from an env var `RELEASE_LABEL` set from the image tag, so one image is built once and promoted (12-factor); the supplied `release.py` regex over `Program.cs` (`IR/release.py:95-98`) is not used in our route.

## 8. Non-functional requirements

| Item | Budget or target | Status |
|---|---|---|
| Cluster | fresh minikube, **4 CPUs / 4608 MB** with Calico, Docker Desktop about 5 to 5.5 GB (section 8a). (The old 2 CPU / 3072 MB cluster reached 97% memory on 2026-11-17 with P1 installations; P1 is gone from the new cluster.) | the recreate is decided by the owner (2026-11-28) and owner-run; the 4608 MB figure is an estimate until measured (Q35) |
| Declared resources (history) | the abandoned old profile summed requests 250m CPU / 512Mi and limits 1350m CPU / 1152Mi (frontend, backend, Loki, Grafana; `projects/p5-game.json`) | template values, not used; the new repo sets and justifies its own, measured |
| NGINX replacing the separate frontend pod | one pod instead of two (frontend plus gateway) | saving `TBD (blocked: measure on the Mac with kubectl top)` |
| Fluent Bit sidecar in the NGINX pod (ADR 0009) | minimum memory: own small request and limit inside the pod; no extra pod | `TBD (blocked: measure with kubectl top)`; re-check the cluster total (4.5 GB target, section 8a) before it ships |
| Image Updater controller (ADR 0001) | one extra pod in `argocd`, tight request and limit | `TBD (blocked: measure with kubectl top)`; re-check the cluster total (4.5 GB target, section 8a) before it ships |
| Recreating minikube (owner decision 2026-11-28; owner-run) | `minikube delete` and recreate at 4.5 GB / 4 CPUs with `--cni=calico` (docker driver), with Docker Desktop's memory limit raised first; check the Mac's RAM (`sysctl hw.memsize`) | decided; recoverable because Git holds the desired state: reinstall Argo CD and run the new repo's bootstrap, and every app returns from Git; **only PVC data is lost**, so copy out any evidence first (Loki is ephemeral anyway) |
| Calico, if the owner recreates the cluster (ADR 0005); required for the enforced egress design (ADR 0003, Accepted) | extra CNI pods (0.15 to 0.3 GB estimate) | `TBD (blocked: owner decision, then measure)` |
| Egress gateway and simulated model pods (ADR 0003, Accepted) | two new pods (NGINX gateway, model), plus a Fluent Bit container if the audit log is shipped by sidecar (E3); each with its own request and limit | `TBD (blocked: measure with kubectl top)`; the cluster was at 97% with earlier installations, so the cluster total (4.5 GB target) is re-checked **before** this ships; see the memory-saving plan in section 8a.1 |
| Board generation | at most 100 attempts (`MaximumGenerationAttempts`), each a BFS over 49 cells, then 4 BFS runs (the start and the 3 treasures as sources) and 6 route orders for the budget, per New game | negligible; measured in a test, `TBD` |
| Per extra service (hint, egress, more APIs) | each needs its own request and limit, and its own PVC if it owns data | `TBD (blocked: measure on the Mac with kubectl top)` |
| Supplied package resource settings | none: the package sets no requests, limits, `securityContext` or liveness probe (`IR/gitops/apps/academy-w5/deployment.yaml`, grep: no hits); the readiness probe is `/health:8080` every 5 s (`deployment.yaml:42-44`) | every value in the new repo is ours and measured; `TBD (blocked: Mac)` |
| Supplied collector (ADR 0013 D4, Accepted; Q45) | its own small container (Python standard library only, `IR/collector/collector.py:2-3`; pinned base image, pending scan) | estimate 0.03 to 0.05 GB, `TBD (blocked: Mac)` to measure; also listed in 8a.1 (section 18, conflict 9) |
| Request gate | the package serialises every `/api/*` request through one `SemaphoreSlim(1,1)` (`S/Api/Plumbing.cs:22-32`), so one slow hint (up to its 5 s client timeout, `S/Api/HintClient.cs:48`) blocks moves in that process | shortcut with a limit: fine for one player on one replica; upgrade (a gate per session, or hints outside the gate) before a k6 run with concurrent users; measure first |
| Service count | 3 .NET services (split B, accepted 2026-11-28; section 17.3), because each adds a pod, a limit and a probe; fallback to split A (2) if measurement says B does not fit | measurement decides the fallback (Q37) |
| Load | a k6 test with a stated SLO, for example p95 latency and error rate for a move | numbers `TBD (blocked: measure on the Mac)`; never claimed before measured |
| Startup | startup probe allows 30 x 5 s = 150 s; readiness checks every 5 s | probe values were the old renderer's (history); the new repo sets its own; actual start time `TBD (blocked: Mac)` |
| Durability | state survives pod restart and image rollback (PVC, no prune) | design; proof is criterion 3 on the Mac |
| Observability | every request carries a requestId from browser to Grafana | design; proof is criterion 5 |
| Recovery time | image rollback = one revert PR merged + one Argo sync | `TBD (blocked: Mac, measure)` |
| Promotion latency | release published, then the updater's poll interval, then the owner's PR review and merge, then one Argo sync | poll interval `TBD (verify against the Image Updater docs)`; not a goal to make it fast, review is the point |

### 8a. Rough RAM planning estimate (estimate, not measured; replace with `kubectl top` on the Mac)

| Part | Estimate (GB) |
|---|---|
| Kubernetes system (apiserver, etcd, controller, scheduler, CoreDNS, kube-proxy, storage-provisioner) | 0.6 to 0.9 |
| Argo CD (all components) | 0.5 to 0.8 |
| Calico | 0.15 to 0.3 |
| Istio ambient (ADR 0003 option 5): **deferred**, not in the budget. Was: istiod 0.2 to 0.5, ztunnel 0.05 to 0.1, istio-cni about 0.05, waypoint 0.05 to 0.1 | **deferred** (would add 0.35 to 0.75; "adopt later; unlikely to fit on 8 GB") |
| Image Updater | 0.05 to 0.1 |
| NGINX edge plus Fluent Bit | 0.05 to 0.1 |
| NGINX egress gateway (ADR 0003, accepted) | 0.03 to 0.1 (one small NGINX; estimate) |
| Python collector container (ADR 0013 D4, Q45) | 0.03 to 0.05 (estimate, `TBD (blocked: Mac)`) |
| Egress gateway Fluent Bit sidecar (ADR 0003 addendum, E3; same pattern as ADR 0009: tight limits, `Mem_Buf_Limit`, bounded retry, `session` label only) | 0.03 to 0.06 (estimate) |
| 3 .NET services (split B, accepted 2026-11-28, section 17.3: `game-api`, `session-store`, `hint`) | 0.1 to 0.2 each, so 0.3 to 0.6 (estimate) |
| Resilience and OpenAPI packages, idempotency table (ADR 0006, 0007) | negligible: a few MB of managed code inside the three .NET services and one small SQLite table; inside the per-service ranges above, to be confirmed with `kubectl top` |
| Hint plus simulated model | 0.1 to 0.2 |
| Loki | 0.15 to 0.3 |
| Grafana | 0.1 to 0.2 |
| Old P1 retained install | none: P1 is gone from the fresh cluster (decided 2026-11-28) |
| **Total (without Istio)** | **my row sum is about 2.1 to 3.7 (includes the egress sidecar; the owner's figure below predates it); the owner's figure is about 2.9 to 4.0 (probably includes headroom). Either way it is TIGHT against 4.5 GB: the high end plus about 25% headroom exceeds it** |

**Sizing for the 8 GB MacBook Air M2 (owner-stated 2026-11-28; owner decides).** macOS plus normal apps need roughly 3 to 3.5 GB, so Docker Desktop gets about **5 to 5.5 GB** and minikube **about 4.5 GB (`--memory=4608`) and 4 CPUs**, with `--cni=calico`. Docker Desktop's own VM overhead comes out of its share, so the 4.5 GB is the ceiling for everything above. The Mac's RAM is owner-stated, not read from the machine: confirm with `sysctl hw.memsize` (`TBD (blocked: Mac)`). For a 16 GB or larger Mac the old advice was 6 GB / 4 CPUs; it no longer applies.

**Istio experiment (owner plan 2026-11-28; an experiment, not a decision; ADR 0003 stays as accepted).** After the NGINX egress works, the owner wants to try Istio ambient, possibly with more VM memory and macOS SSD swap. Facts, so nobody is surprised:
- Docker Desktop's VM memory setting is a **hard cap**. Pods are OOM-killed when the cluster reaches it, whatever RAM the host has free.
- **Host swap** only lets macOS give the VM more memory than the Mac physically has. The cost is latency (slow demos, a risk for the live walkthrough) and SSD wear.
- Docker Desktop also has its **own VM swap setting**, separate from macOS swap. Which one helps is not known: `TBD (blocked: Mac)`.
- **Kubernetes does not use swap for pods by default** (the kubelet normally refuses to start with swap on, unless configured; verify for the pinned version, needs network). So the cluster cannot count on swap as extra pod memory; any gain is indirect, through the VM.
- **Rule:** measure and compare. Run the same k6 and demo flow at 4.5 GB without Istio (baseline) and at the larger setting with Istio; record p95 latency, `kubectl top nodes` and any OOMKilled. **Keep the 4.5 GB setup (no Istio) as the demo baseline** until the owner decides from the numbers. Adopting Istio needs a new ADR that supersedes ADR 0003, plus the five verify checks in that ADR. The experiment may be skipped; if it hurts the baseline Git state, revert by Git.

**Demo rule:** close other Mac apps (browsers with many tabs, IDEs, chat, video) during demos and measurement runs, so the 4.5 GB cluster is not starved by macOS swapping. Measure with `kubectl top` and Docker Desktop's stats on the same quiet Mac.

### 8a.1 Memory-saving plan (each item: reason, then the measurement on the Mac)

| # | Action | Reason | Measure on the Mac |
|---|---|---|---|
| 1 | **Done by the fresh cluster (2026-11-28):** the old P1 installs, including `cd-e2e-20261117-182740` (the install that put the old cluster at 97%), do not exist on the recreated cluster | they ran pods that P5 does not need | `kubectl top pods -A` shows only P5 and platform pods |
| 2 | Trim Argo CD to what is used: dex (SSO), notifications and applicationset controllers only if unused (on the fresh cluster nothing from the old parent remains, so choose the trimmed install at reinstall time; app-of-apps needs no ApplicationSet). Do it in the Argo CD install manifest or Helm values, by Git, not by hand | Argo CD is the second biggest consumer (0.5 to 0.8 GB, estimate) and unused controllers are pure cost | `kubectl top pods -n argocd` before and after; `kubectl get applicationset -A` shows whether any exist |
| 3 | Run Loki single-binary (filesystem storage, one replica) with small requests and limits, short retention | the Loki default footprint is meant for bigger clusters; this is a one-laptop demo | `kubectl top pod` for Loki during a k6 run; the limit is raised only if it is OOMKilled |
| 4 | .NET container tuning on every .NET pod: Workstation GC (`DOTNET_gcServer=0`), a heap cap (`DOTNET_GCHeapHardLimit`, a hex byte count, or `DOTNET_GCHeapHardLimitPercent`), and the existing `DOTNET_PROCESSOR_COUNT=1`. The container memory limit must sit above the heap cap, because the runtime also needs native memory. Practice 19 in section 17.1 | Server GC and the default heap size are tuned for big hosts and reserve more memory per pod; three pods multiply it | `kubectl top pod` for each .NET pod, idle and during a k6 run; check no OOMKilled; record GC count and heap with the `dotnet-counters` tool only if a scan-clean pinned version is chosen (otherwise use `kubectl top` only) |
| 5 | Keep the service count at the chosen split. Split B (3 .NET pods) is **accepted (2026-11-28)**. If measurement shows B does not fit in 4.5 GB, **split A (2 pods) is the fallback** | each .NET pod costs 0.1 to 0.2 GB plus its limit and probe; fewer pods is the cheapest saving | total `kubectl top nodes` with B running; decision rule: if working-set sum plus about 25% headroom is over the cluster size, fall back to A |
| 6 | Give every pod an explicit small request and limit, and no pod without one (the existing rule below) | an unbounded pod can take the memory that another pod needs | `kubectl describe node` allocated resources vs `kubectl top nodes` |
| 7 | Egress gateway Fluent Bit sidecar, tuned like ADR 0009: small request and limit, `Mem_Buf_Limit`, bounded `Retry_Limit`, no Loki-dependent probe, `session` label only, `emptyDir` with a `sizeLimit` | an unbounded shipper could be OOM-killed with the gateway in one pod when Loki is slow | `kubectl top pod` for the sidecar with Loki scaled to zero for a minute; no OOMKilled; gateway still answers 200 and 504 |

Order of use: do 1 and 2 first (no code change), then 3 and 4 while the services are built, then 5 only if the numbers say so. None of the savings is proven until measured; every number above is an estimate.

Recreate sequence (**DESTRUCTIVE, owner-run only; no agent runs it; the owner decided it on 2026-11-28**). Target: the Mac minikube cluster. Blast radius: every installation and all PVC data. Not reversible for PVC data. Rollback: rebuild from Git. Copy out any evidence first.
1. Set Docker Desktop's memory limit to about 5 to 5.5 GB.
2. `minikube delete`
3. `minikube start --driver=docker --memory=4608 --cpus=4 --cni=calico`
4. Install Argo CD from scratch (pinned version, scan pending; trimmed, plan item 2).
5. The new repo's bootstrap (ADR 0011): create the namespaces and the Secrets by hand (TLS, Image Updater deploy key), then apply the root Application. The old `setup-mac.sh` path is obsolete.
Git restores the apps; PVC data is lost.

Rule: no new pod is added without a measured request and limit and a re-check of the cluster total (4.5 GB target on the 8 GB Mac). Each extra pod is
cost; that is the main argument against many microservices and an egress gateway. NGINX in the frontend pod is the cheapest edge.

## 9. Failure modes

| Dependency | Effect | Detection | User sees | Recovery | Test that proves it |
|---|---|---|---|---|---|
| Hint server or model slow or down | no advice | hint timeout, log line | game still works, hint-unavailable message | fix or restart hint; fallback automatic | `--hint-mode timeout` rehearsal |
| Hint advice invalid | advice rejected | validation log | fallback hint | none needed | `--hint-mode validation` |
| Hint service unreachable (package behaviour, verified) | connection refused, non-2xx or the 5 s client timeout gives `503 HINT_UNAVAILABLE`, not a fallback (`S/Api/HintClient.cs:31-35,48`) | `Hint server unavailable for {RequestId}: {Reason}` log line | hint-unavailable message; moves still work | restart the hint pod | stop the hint process, request a hint: 503, then GET shows unchanged state. Under ADR 0003 addendum E2 the C# `hint` service may turn this into a fallback; that is a design choice recorded there |
| Collector down (package behaviour, verified) | action spans are not shipped; the API keeps serving (`S/Api/Telemetry.cs:72-75`) | exporter returns Failure; collector `/healthz` fails | nothing | restart the collector pod | stop the collector, play a move, game answers 200; restart and play again |
| Loki down | logs lost for that period | Grafana empty, Loki probe fails | nothing (game unaffected) | restart Loki; as built its data is on a 1 Gi PVC (GQ8 = B), so logs from before the restart survive (48 h retention) | stop Loki, play a move, game still answers |
| SQLite or PVC unavailable or full | actions fail, no writes | probe, `SAVE_FAILED`-type error | error with requestId, state unchanged | fix volume; never delete the PVC | injected `SAVE_FAILED` fault, then GET |
| GHCR unreachable | new pods cannot pull; the updater cannot poll, so nothing new is proposed | `ImagePullBackOff`, updater log, the CI digest check | old version keeps running | retry when GHCR is back | block GHCR for the updater on a test installation |
| GHCR package turned private (after the demo) without an imagePullSecret | new pods cannot pull; running pods keep running until they are rescheduled | `ImagePullBackOff` with an authorisation error | old version until a restart, then nothing | create the pull Secret by hand in each P5 namespace (read-only package token), reference it in the Deployment by PR; or make the package public again. Package visibility is separate from repo visibility (verify) | after the switch, delete one pod on the Mac and watch it pull |
| Deploy repo turned private and Argo has no read credential | Argo cannot fetch; no new sync; the running app is unaffected | Application status `ComparisonError` or a repository-connection error | nothing | create the repository Secret in `argocd` by hand (read-only key or token), never in Git | switch visibility before the demo, force a refresh and see Synced |
| Image Updater cannot read private packages or write the deploy repo after the switch | no new promotions | updater log shows an auth error | nothing | add registry credentials to the updater by hand; check its write key still works | publish a test release after the switch and watch the round-trip |
| Argo CD down or out of sync | no new deploys; running app unaffected | Application health | nothing | restart Argo; self-heal restores drift | change drift by hand on a test installation, watch heal (owner decision) |
| Image Updater down or crash-looping (ADR 0001) | no new promotions; the running app and Argo are unaffected | pod not Ready, no new commits on `image-updates` after a release | nothing | restart the pod; Argo CD and the Application keep self-healing from `main` | scale the controller to zero, publish a test release, see no commit, then scale up and see it arrive (RED then GREEN) |
| Deploy key missing, revoked, expired by rotation or wrong repo (ADR 0001; rotated every 90 days, ADR 0011) | the updater cannot push to `image-updates`; nothing is promoted | updater log shows a Git auth error | nothing | re-create the key and Secret on the Mac; if it leaked, rotate at once and check the branches for foreign commits | remove the Secret on a test installation and record the error; practise one rotation before the demo |
| Deploy key tries to write to `main` (leak or misconfiguration) | refused by branch protection | GitHub rejects the push | nothing | none needed | with the key, push to `main`: expect refusal; keep the output as failure evidence |
| Wrong or foreign image proposed on the branch | would be deployed if merged unreviewed | the PR digest differs from the digest the release run printed | nothing, the PR is not merged | close the PR; investigate the retag | review step: compare digests; CI check that the digest exists for both platforms (`TBD`) |
| Updater cannot write back to the overlay (settings or write-back target wrong; with the old-repo route also: not Kustomize or Helm) | no write-back at all | updater log, no `image-updates` commit | nothing | fix the settings (verify items in ADR 0001); in the new repo (ADR 0011, Accepted) the source is Kustomize-native, so the old `resources.json` risk does not exist | bootstrap on the Mac and watch one release round-trip before relying on it |
| NGINX down | the whole app is unreachable (single point of failure, 1 replica) | probe | browser error | restart; Argo self-heal | kill the NGINX pod, time recovery on the Mac |
| TLS Secret missing or certificate expired | NGINX pod not Ready, or browser warns | pod stuck `ContainerCreating`, browser certificate error | no page or a warning | re-create the Secret on the Mac (not in Git) | delete the Secret on a test installation, record the result |
| NetworkPolicy not enforced by the CNI (minikube's default CNI may not enforce it) | policy exists but blocks nothing | a test pod outside the allowed set can still reach the API | nothing visible | owner's call, never assumed: (1) accept "not enforced" as a documented limitation, or (2) recreate the cluster with a policy-capable CNI such as `minikube start --cni=calico`, which is DESTRUCTIVE (all installations and PVC data are lost unless copied out) and needs the owner's approval (ADR 0005) | curl the API from a throwaway pod; expect refusal; `TBD (blocked: Mac)` |
| NetworkPolicy too strict | NGINX or Loki traffic blocked | 502 at NGINX, Grafana empty | error page | fix the policy by PR | request through NGINX after sync |
| Rate-limit abuse (burst of requests) | NGINX answers 429, then the service limiter does; legitimate play slows | 429 count in the NGINX log and the service log | 429 with `Retry-After`; the UI shows a wait message | none needed; tune limits by PR | k6 or a loop of requests: 429 seen, stored state unchanged (section 17.4) |
| Oversized payload | NGINX answers 413; the service answers 413 if reached | NGINX log, service log | 413, state unchanged | none needed | send a body over the limit at the edge and directly at the service |
| Missing or forged `X-Request-Id` | edge replaces it; service makes one if missing | log shows the id used | error body carries the id | none needed | send a request with a fake id: response and log show the edge id; call the service with none: it makes one |
| Invalid board template or fallback file (ADR 0008) | service refuses to start | startup probe fails, log names the rule | no new deployment goes Ready; old pod keeps serving | fix the board file by PR | board validation tests with one failing fixture per rule |
| Board generation cannot find a reachable layout (ADR 0008, 0010) | after `MaximumGenerationAttempts` (100) the known-good fallback board is used with its own stored budget | warning log with the seed | a playable board (the fallback), no error | none needed; tune `WallCount` by PR | a random source that always seals the exit: fallback used, warning logged, session stored |
| Computed budget too small for the board (a bug in the route calculation or in a fallback or template file) | a board that cannot be won in budget | the validator rule "budget at least the shortest route" fails; startup fails for a bad fallback, a generated board is rejected before it is stored | no new deployment goes Ready (bad fallback), or a retry (bad generated board); never an unwinnable game | fix the calculation or file by PR | the property test (every board winnable: best route replayed through the rules core inside the budget), plus one failing fixture with a budget one move too small |
| Seed, walls, treasures or budget missing from a stored session | the board cannot be restored | log, GET shows the gap | error with requestId | fix by migration; never regenerate silently | restart test: GET walls, treasures and movesRemaining equal before and after |
| Seed leaks through the API or a log gap | layout of one session is guessable, or a bug cannot be reproduced | response check; creation log line missing | nothing | fix by PR | test: no start or get response contains the seed; the creation log line carries seed, requestId and sessionId |
| Log shipper (Fluent Bit sidecar, ADR 0009) slow, restarting, or Loki down | edge lines arrive late or are dropped past the bounded buffer; NGINX keeps serving because it only writes to the `emptyDir` file | Fluent Bit retry and drop log, gap in Loki | none: the app works | none needed; tight sidecar limits, bounded buffer | scale Loki to zero, send requests, responses stay 200 with `X-Request-Id`; restore Loki and check the lines |
| Log shipper container crash-loops (ADR 0009) | the pod is NotReady (all containers must be Ready), so the Service drops NGINX: accepted coupling, short outage with one replica | pod not Ready, restart count | the app is unreachable until the container restarts (expected seconds, `TBD (measure)`) | restart; Argo self-heal; prevention and detection are in the ADR 0009 addendum (buffer caps, liveness on Fluent Bit's health endpoint, `kubectl logs` still works); decision rule **proposed (ADR 0009 second addendum, owner choosing)**: edge pod over about 5 s per crash, or any second crash within 10 minutes (CrashLoopBackOff lengthens the outage), switch to the syslog option (ADR 0009 option 6); the old single 10 s rule stands until the owner accepts this; native sidecars are a "verify" option | kill the `log-shipper` container on a test installation, time the NotReady window, confirm NGINX comes back; keep the output as failure evidence |
| NGINX log file fills its `emptyDir` | Kubernetes evicts the pod once `sizeLimit` is exceeded | pod evicted event | brief outage then restart | rotate or raise the limit by PR | write logs past the limit on a test installation (`TBD`) |
| Unknown `boardId` on start | start refused, nothing stored | log, response | client error with requestId | none needed | start with a fake id; GET shows no new session |
| `session-store` down or slow (split B) | `game-api` cannot load or save; moves and New game fail, the page may still load | `game-api` resilience policy opens, store pod not Ready | 503 `STORE_UNAVAILABLE` with requestId, stored state unchanged; no write happened (step 4a, BUILT 2026-11-29, commit cc0d37e, merge b192a73, for connection refused and the 2 s timeout; step 11 adds retry and breaker on top) | restart the pod; Argo self-heal; PVC untouched | scale `session-store` to zero on a test installation: a move returns 503 `STORE_UNAVAILABLE`, GET after restore shows the same state |
| Hint circuit open (ADR 0006): the breaker in `game-api` to `hint` | hints skipped until the break period ends | breaker state in log | 503 `HINT_UNAVAILABLE` with requestId (Q4, owner 2026-11-28); the breaker in `hint` to the gateway gives a 200 fallback hint, reason `unavailable`, instead | automatic close after the break | stop the hint pod, repeat hints, then restart it |
| Stale or repeated move (ADR 0007) | request refused with 412, nothing written | log line, response | the UI refetches state | none needed | double-submit test, GET unchanged |
| Vulnerable dependency found | CI gate fails | `dotnet list package --vulnerable`, `npm audit`, Trivy or Grype | no release | update the package; the pinned version changes by PR | CI run with a known-bad version fails |
| Circuit breaker open on `session-store` (ADR 0006) | moves and reads fail fast instead of piling up; no write | breaker state in the log; `session-store` not Ready | a clear error with requestId; the UI keeps the last state | automatic half-open probe after the break duration; restart the pod | stop `session-store`: moves fail clearly, GET after restart is unchanged; breaker closes after a good probe |
| Duplicate or stale move (ADR 0007) | same key and body replays the first response; same key with another body gives 422 `IDEMPOTENCY_KEY_REUSED`; a stale `If-Match` gives 412 `STALE_VERSION`; none writes | log line with the code and requestId | a replay looks like the first answer; the UI refetches on 412 | none needed | double-click with one key gives one move; reused key with another body gives 422; expiry after 24 h; GET unchanged after each rejection |
| Idempotency table not cleaned (ADR 0007) | slow growth on the 1Gi volume | row count in a test | none | cleanup on write removes rows older than the retention | expiry test: an old row is gone after the next write |
| Egress gateway down (ADR 0003, Accepted) | hints fail; play continues | hint timeout, circuit opens, gateway pod not Ready | fallback hint, reason timeout | restart; Argo self-heal; single replica | scale the gateway to zero on a test installation: hint request gets the fallback, a move still works, stored state unchanged |
| Simulated model down or in timeout mode | gateway answers 502 or 504 | audit line with the status, hint log | fallback hint | restart the model | `--hint-mode timeout`: 504 at the gateway, fallback at the hint service, GET unchanged (demo 3) |
| Destination not on the allowlist | gateway answers 403, nothing leaves | audit line with 403, Grafana row by `requestId` | fallback hint (a 403 is a bug, logged at error level) | fix the code or the allowlist by PR | call a non-allowlisted path: 403 and the Grafana row (demo 1) |
| Direct bypass of the gateway | policy drops the packets | connection timeout in the caller; no gateway line | nothing (the call fails) | none needed; this is the control working | throwaway pod in the backend namespace calls the model Service: blocked, then the same call via the gateway works (demo 2). Needs an enforcing CNI; without it the result is "not enforced" |
| Egress NetworkPolicy too strict (for example the API pod cannot push logs to Loki, E1) | logs or hints silently blocked | Grafana empty for the API, 502 or timeouts | missing log rows, or fallback hints | fix the allow rule by PR | after sync: play a move and a hint, check API lines in Grafana and the hint audit line |
| Gateway audit log not shipped (sidecar down or Loki down) | audit lines missing in Grafana; the gateway still serves | gap in Loki; `kubectl logs` of the gateway still has them | nothing | restart; same buffer caps as ADR 0009 | stop Loki, send a hint, check `kubectl logs`; restore and check the gap |
| Egress sidecar slow or Loki down (ADR 0003 addendum E3) | audit lines arrive late or are dropped past `Mem_Buf_Limit` and `Retry_Limit`; the gateway only writes to the `emptyDir` file, so it still answers 200 and 504 | Fluent Bit retry and drop log; gap in Loki; `kubectl top` shows the sidecar near its limit | nothing: hints work | none needed; tight limits, bounded buffer; restore Loki | scale Loki to zero, send hints (success and timeout modes), confirm 200 and 504 still come back and no OOMKilled; restore Loki, check the gap; time how long the sidecar takes to catch up |
| Egress sidecar crash-loops (E3) | the gateway pod is NotReady (all containers must be Ready), so its Service has no endpoints and hints fail | pod not Ready, restart count | fallback hint (circuit opens); play continues | restart; Argo self-heal; **proposed:** up to about 30 s per crash is tolerated (hints fall back); any second crash within 10 minutes moves the gateway shipper to a separate pod (ADR 0009 second addendum; the old single 10 s rule stands until accepted) | kill the sidecar container on a test installation, send a hint (fallback), time the NotReady window and the recovery; keep the output as failure evidence |
| Image Updater digest strategy: `release` tag moved by mistake or by someone with GHCR write (ADR 0001 addendum M1, Accepted) | the updater proposes an unreviewed digest | the PR digest differs from the one the release run printed; the optional CI check that the PR digest equals what `release` points to now flags a stale PR | nothing, the PR is not merged | close the PR; retag `release` to the known-good digest | publish a test release, retag, see the stale PR fail the check and be closed |
| Bad release, only `main` reverted (ADR 0001 addendum M3, Accepted) | the `release` tag still points at the bad digest, so the updater re-proposes it on `image-updates`: noisy, and a careless merge redeploys the bad build | a new PR or update with the bad digest; PR digest differs from `main`'s intended digest | nothing unless merged | run the `rollback` workflow (retag `release` to the known-good digest), close the stale PR; or roll forward with a patch release | revert `main` only, keep the re-proposal as RED; retag, see v1.2 proposed (GREEN) |
| Rollback workflow given a wrong or missing version (ADR 0001 M3) | retag would point `release` at the wrong image | workflow refuses unless the version is an existing `vX.Y.Z` tag with both platforms; run summary shows from and to digests | nothing, the PR is not merged | rerun with the right version | run with a fake version: refused, `release` unchanged |
| Rolled-back image cannot read the newer schema (ADR 0001 M3, acceptance 6) | the old version fails on the kept database | startup or readiness probe fails; log names the schema error | the old pod is not Ready; the previous pod keeps serving during the rollout | roll forward with a fix; migrations stay expand then contract | roll back one version with the newer schema in place, then GET the stored game |
| **Deferred (Istio not adopted):** Istio ambient on a Mac with too little RAM (ADR 0003 option 5) | istiod or ztunnel evicted or pending; meshed pods lose mTLS or do not start | `kubectl top`, Pending or OOMKilled events, 97%-style memory | hints fail (fallback hint); play may be affected if the mesh blocks traffic | do not run Istio on an 8 GB Mac; use NGINX egress and Calico policy | measure `kubectl top` after install; stop istiod on a test installation and record what meshed traffic does |
| **Deferred (Istio not adopted):** mesh policy too strict or waypoint down (ADR 0003 option 5) | the hint path is blocked or times out | audit gap, 403 or 503 at the waypoint | fallback hint with reason timeout | fix the AuthorizationPolicy by PR; restart the waypoint | scale the waypoint to zero: hint falls back, a move still works, stored state unchanged |
| Root app or a child Application names another project or namespace (ADR 0011, Accepted) | the P5 repo tries to deploy outside the P5 namespaces | CI policy check fails the PR; Argo refuses a destination outside the project | nothing | fix the YAML | one failing fixture per rule in the policy check (RED then GREEN) |
| Frontend down (NGINX and the build are one pod, so same as NGINX down) | page does not load | probe | blank page | restart | covered by the NGINX row |

## 10. Threat check (STRIDE-lite)

| Area | Risk | Mitigation | Residual risk |
|---|---|---|---|
| Public repos now, private after the demo (owner decision 2026-11-28) | while public: secrets or private records committed; once private: Argo and the cluster lose anonymous read | no secrets in Git; synthetic IDs only; review before push. After the switch: a read-only repository Secret for Argo and, only if the GHCR packages turn private, a read-only `imagePullSecret` per namespace and updater registry credentials, all made by hand, scoped to read | a mistaken commit is public history even after the repo goes private (forks, caches); the extra credentials are more hand-made Secrets to guard and rotate |
| Image Updater deploy key (ADR 0001; replaces `CD_DISPATCH_TOKEN` for P5, which no longer exists in the P5 design) | a leaked SSH key lets an attacker push to the deploy repo | write access to the deploy repo only; kept as a Secret made by hand on the Mac, never in Git; `main` is protected (PR, CI checks, review), so the key cannot change what Argo deploys; Argo tracks `main` only; rotated every 90 days or at once on a leak (ADR 0011) | the key can still push to unprotected branches (Argo ignores them) and could write a misleading `image-updates` branch; the owner's review of the PR digest is the control; verify by a refused push to `main` |
| Promotion control (ADR 0001) | an unreleased or foreign image gets deployed | only `vX.Y.Z` tags allowed (allow-tags regex), tagged only after tests and the vulnerability gate on a published release; digest pinned in Git; PR gate with the owner's review; the app repo holds no deploy credential | GHCR tags are mutable, so a retag is possible for someone with GHCR write access to the P5 package; the digest comparison in review catches it; an owner who merges without comparing defeats it |
| Self-hosted runner (rejected) | PRs on a public repo run code on the Mac | pull-based route (ADR 0001) | none from this path |
| Loki and Grafana | no authentication; Grafana allows anonymous Viewer (`GF_AUTH_ANONYMOUS_ENABLED`) | reached only by port-forward on localhost, ClusterIP | anyone on the Mac can read logs; logs must never carry personal data |
| Cross-namespace and in-cluster traffic | any pod can call any Service; traffic inside the cluster is plain HTTP (ADR 0005) | TLS ends at NGINX; a NetworkPolicy (ADR 0005) limits who reaches the API; in the new P5 repo (ADR 0011) it is plain YAML whitelisted in AppProject `p5` (the old-repo whitelist, guard and renderer change is P1-only and not needed); default-deny egress for the backend namespace (ADR 0003) | enforcement depends on the CNI: minikube's default may not enforce it, and enforcing it likely means recreating the cluster with Calico, which is destructive and the owner's call (ADR 0005); until verified the policy is declared, not proven; anyone who can run a pod can sniff plain HTTP; mTLS is a later upgrade |
| Log shipper and edge logs (ADR 0009) | NGINX log lines carry client addresses and paths into unauthenticated Loki; a third-party image enters the pod | log `$uri` only (no query string, no bodies, no client headers); no personal data; sidecar image pinned by digest and scanned; no RBAC or hostPath | the sidecar shares the NGINX pod's network; anyone on the Mac can read the logs; scan `pending scan (needs network)` |
| Egress sidecar: log injection through outbound URLs (ADR 0003 addendum E3) | the hint pod sends a path or header with newlines or fake JSON, which lands in the audit log and in Loki as a forged line | the gateway allowlist rejects any path but the one hint route (403); the log format is JSON with escaped values (`escape=json`), logs `$uri` only (no query, no headers beyond the request id); the request id is validated or replaced before logging; Loki label is `session` only, so an attacker cannot create labels | a forged line inside an allowed field is possible only from a compromised hint pod; logs are not an audit-grade record |
| Egress sidecar: tampering with the `emptyDir` log (E3) | someone with exec access to the gateway or sidecar edits or deletes the file before it is shipped | sidecar mounts the log volume read-only; gateway image has no shell or extra tools if practical (`TBD (verify)`); no RBAC or hostPath; `sizeLimit` so a flood cannot fill the node; the same lines are on gateway stdout (`kubectl logs`) | anyone with `kubectl exec` on the Mac can alter the file; the log is evidence for the demo, not tamper-proof |
| NGINX edge (ADR 0002) | one entry point gets all traffic; header spoofing of `X-Request-Id` | size limits, `limit_req` rate limit, replace the inbound id with `$request_id`, input validation again in the services | single point of failure; config errors affect everything |
| Rate-limit abuse | request floods exhaust the small pod, or one client starves play; a spoofed `X-Forwarded-For` dodges per-client limits | two layers: `limit_req` at NGINX (429) and the framework limiter in each service (429, per route); the framework limiter counts per policy, not per client (`GameRateLimits.cs`), so the per-client limit is the edge `limit_req` | one laptop user; the service limit is shared by everyone, so one noisy client can use up a policy; limits are not proven until the k6 run (`TBD`); a flood still costs the NGINX pod CPU |
| Oversized payloads | a huge body eats memory or hides junk | `client_max_body_size` (413) and Kestrel `MaxRequestBodySize` or `[RequestSizeLimit]` (413); a move body is tiny | limits are guessed until measured; slow-body attacks need timeouts too (`TBD (pending deep dive)`) |
| Request-id log injection | a client sends a long or control-character `X-Request-Id` that pollutes logs | the edge replaces it; the service accepts only a short, safe-character id and otherwise creates its own | none known beyond the validation rule itself |
| TLS key material (ADR 0005) | a private key committed to Git or baked into an image | key only in a Secret created by hand on the Mac; no Secret manifest in Git; image scan; the mkcert root CA key never leaves the Mac | the key lives on the Mac; the certificate needs manual renewal; HSTS on localhost affects other local ports (use a short max-age); upgrade path Sealed Secrets or External Secrets |
| Idempotency key and ETag (ADR 0007) | an attacker guesses or replays a key to read another response or block a move; a key with odd characters pollutes logs | a key is bound to its session id and body hash, so a guess with another body gives 422 and reveals nothing; a replay returns only what the same caller already received; length cap and safe characters; 24 h retention | **low**: there is no authentication in this product (out of scope), so anyone who can reach the API can already move; replay adds no new power |
| Vulnerable packages | a known CVE ships in an image or build (now including `Microsoft.Extensions.Http.Resilience`, `Microsoft.AspNetCore.OpenApi` and their transitive trees, Polly among them; ADR 0006) | exact pins, `dotnet list package --vulnerable --include-transitive`, `npm audit --omit=dev`, Trivy or Grype, CI gate on high or critical, Dependabot | scans find only known CVEs; every scan so far is `pending scan (needs network)` |
| Egress gateway (ADR 0003, Accepted: NGINX plus Calico policy) | SSRF or data leak from the hint path; a compromised or buggy hint pod calls anything; the gateway itself is bypassed; gateway config drifts open | allowlist of one destination (403 and a log line for the rest); NetworkPolicy default-deny egress on the backend namespace so only the gateway Service is reachable; only the gateway may reach the model; outbound rate and size limits; audit log with `requestId` in Loki; rules are Git-reviewed YAML | needs an enforcing CNI, else the policy is declared, not proven; plain HTTP inside the cluster (no mesh, so no mTLS: Istio ambient is deferred as unlikely to fit on 8 GB; a later ADR); a Calico policy outage or misconfiguration fails open or closed depending on the default, so the default-deny rule is tested after every Calico change; the model is simulated, so real exfiltration risk is low; an allowlist by path is coarse (the gateway is not a CONNECT proxy, so it cannot filter arbitrary HTTPS hosts); the gateway image and its config need a scan (`pending scan (needs network)`) |
| P5 deploy repo and project boundary (ADR 0011, Accepted) | a PR adds an Application in another project, a cluster-scoped kind or a Secret (the old-guard clash is moot: the old guard is not on the fresh cluster) | AppProject `p5` limited to five namespaces and namespaced kinds; CI policy check (project, destinations, no any Kubernetes Secret object (a manifest whose kind is Secret), digest on every image); `main` protected; namespaces created by the hand-applied bootstrap | the bootstrap is a hand step; `p5-platform` (if the updater needs a CRD) is a second project with wider kinds, limited to one pinned upstream source |
| Elevation of privilege: a game app reaching Argo CD itself (owner decision option A, 2026-11-29; built in GitOps step 5b, merge 57685ed) | a game app (an Application in project `p5`) deploys into the `argocd` namespace or changes Argo CD's own config (its Applications, ConfigMaps or RBAC), which would give a bad PR control of the whole cluster's GitOps | enforced by Argo CD's AppProject destinations: project `p5` may target only the five `gf-*` namespaces and does not whitelist the `Application` kind; only project `p5-platform` may target `argocd`, and the root app `p5-root` lives there. Repeated in CI by the policy rules `app-destination` (argocd only for project `p5-platform`) and `project-argocd-destination` (any other project that lists `argocd` or `*` fails), plus `scripts/check-bootstrap.sh`. Verified by fixtures on the work laptop (WSL, 2026-11-29: `bad-app-destination--root-in-p5`, `bad-project-argocd-destination`) | the rule is only as strong as the hand-applied `bootstrap/projects.yaml` (a hand step) and branch protection on `main`; `p5-platform` is a wider project and its cluster and namespaced whitelists are `TBD (verify on the Mac, V8)` until the Image Updater manifest is pinned; Argo CD enforcement itself is not proven until the Mac run (V3) |
| Supply chain | tampered action or image | app images by digest (the renderer regex enforces it for the bootstrap; the updater pins digests afterwards, verify); Actions pinned to SHAs (`pin_actions.py`; the pin test fails on purpose until done); the Image Updater manifest pinned to an exact version and vendored in the deploy repo | Loki and Grafana images are pinned by tag (`loki:3.7.8`, `grafana:13.2.3`), not by digest; the updater's own version, digest and scan are `pending scan (needs network)`; the updater is a new component with write access to a repo (limited by branch protection); npm and NuGet dependencies unpinned until the stacks are chosen |
| Containers | root processes | verified: the supplied images already run non-root (API `USER $APP_UID`, `S/Containerfile:15`; hint `USER node`, `S/hint-server/Containerfile:8`); the supplied Kubernetes files set no `securityContext`, `readOnlyRootFilesystem`, requests or limits (`IR/gitops/apps/academy-w5/deployment.yaml`). The new deploy repo adds `runAsNonRoot`, `fsGroup` for the PVC, dropped capabilities and limits | the numeric `$APP_UID` is defined by the base image (read it from the pinned image, `TBD (blocked: network)`); the Containerfile's `USER root` step only runs `mkdir` and `chown` (`S/Containerfile:11-14`) |
| Base images (verified) | tag-only, no digest: `mcr.microsoft.com/dotnet/aspnet:10.0.2`, `docker.io/library/node:22.23.2-alpine` (`S/Containerfile:4`; `S/hint-server/Containerfile:3`); no vulnerability scan in the package | our CI pins both by digest and scans them (Trivy or Grype); both `pending scan (needs network: Mac or CI)`; multi-arch support of the two tags is not stated in the package (section 18, conflict 10) |

## 11. GitOps design

Follows OpenGitOps. Two parts: the new P5 repo (ADR 0011, Accepted 2026-11-28), then the old prepared deploy repo, which is **history** (P1-only; its P5 branch `p5-deploy-prep` is abandoned and not merged).

### 11a. P5 deploy repo (ADR 0011, Accepted; ADR 0001 addendum, M1 and M3 Accepted)

**Deep dive written 2026-11-29: golden-fleece-gitops.md (planning notes, not in this repo)** (a plan, awaiting the owner's approval). It holds the repo layout, the three AppProjects and the sync waves, the Image Updater settings and rollback, the NetworkPolicy flow matrix (including the `session-store` ingress rule: only `game-api`), the secrets, the per-pod memory table (tight at the pessimistic end), the Fluent Bit and Grafana setup, the Mac runbook, the mapping to criteria 3, 5 and 6, CI and scans, and 21 build steps (0 to 20). New decision record: [ADR 0017](adr/0017-tooling-and-third-party-images-for-the-deploy-repo.md) (Proposed). The table below stays the principle summary; the plan wins on detail.

| Principle | How the new repo meets it | Gap or note |
|---|---|---|
| Declarative, versioned, immutable | plain Kustomize YAML (`base/` per component, `overlays/<installation>/`); every image is `@sha256`; Actions pinned by SHA | tool versions and scans `pending scan (needs network)` |
| Pulled and reconciled | root Application `p5-root` (project `p5-platform`, as built in step 5b; the plan first said `p5`) reads `apps/`; children per namespace or component; automated, `selfHeal: true`, `prune: false` | one-time hand-applied bootstrap, in order: install Argo CD (pinned, scan pending), create the namespaces and the Secrets (TLS, deploy key), apply the root Application |
| Git is the source of truth | PR into protected `main`; Image Updater writes the digest to branch `image-updates`; rollback = move the `release` tag back to the known-good digest (or a new patch release) so the updater proposes it, or a revert PR on `main` as the emergency path | retagging a registry tag is not a Git change; safe only because nothing deploys before a reviewed merge |
| Separate repos | app source in the P5 repo, desired state in the new deploy repo; CI builds and tests; CI never touches the cluster; no deploy credential in the app repo | the updater's deploy key writes to the deploy repo only, to a branch |
| Promotion is deliberate | tag `release` moves only on a published release; digest strategy; PR gate with CI (build, schema, policy, digest for amd64 and arm64) and the owner's review; no auto-merge | verify the digest strategy in the pinned docs (needs network) |
| Ordering and health | sync waves: policies -1, observability 0, external 1, egress 2, backend 3, frontend 4; probes on every Deployment; migrate is an initContainer | verify that the pinned Argo CD waits on child Application health |
| Prune deliberate | `prune: false`; the PVC is never pruned | removed config leaves orphans; clean up by hand with approval |
| No secrets in Git | CI fails on any Kubernetes Secret object (a manifest whose kind is Secret); the TLS Secret, the Image Updater deploy key (rotated every 90 days, or at once on a leak) and, once the repos are private, Argo's repository read Secret and any `imagePullSecret` are made by hand | more hand-made Secrets after the switch; upgrade path Sealed Secrets or External Secrets |
| Isolation | AppProject `p5`: five namespaces plus `argocd` for children, one source repo, namespaced kinds only, no cluster-scoped kinds; CI policy check replaces the old ownership guard; NetworkPolicy default-deny and allow rules in Git | Image Updater is installed as an Argo Application; it needs a second small project `p5-platform` if its install carries a CRD or cluster-scoped kinds (verify against the pinned manifest, needs network; ADR 0011) |
| Private repos after the demo | Argo's read credential is a repository Secret in `argocd`, made by hand and read-only; the cluster needs an `imagePullSecret` per P5 namespace only if the GHCR packages turn private (package visibility is set apart from repo visibility; verify) | switch and rehearse a full sync **before** the live demo; the credentials are extra hand-made Secrets (section 10) |

**Branch hygiene (owner rule, 2026-11-28; all 3 repos, including the future `Golden-Fleece-GitOps`).** No commits straight to `main`. One branch per step, feature or bug fix, named `<type>/<step-NN>-<short-kebab-summary>` (or `fix/<short-summary>`), merged with `git merge --no-ff` so the graph shows each change; merged branches are kept. The bundle uses `--all`, and the Mac pushes with `git push origin --all`. Backend applies it from step 4 and frontend from step 1; earlier history stays on `main`, never rewritten. Why: each change is a reviewable unit, matching the GitOps rule that every change is a reviewed commit or PR. Limit: a local `--no-ff` merge is not a PR review; on GitHub the owner may open PRs from the pushed branches.

Facts to hold on to: the Image Updater install method is decided (owner, 2026-11-28): an Argo Application under the root app (ADR 0011 decision record). What is still to verify: whether `p5-platform` is needed, the pinned version and its scan, and the sync order (a CRD must exist before resources that use it).

### 11b. Old prepared deploy repo (HISTORY: P1-only; the P5 branch is abandoned)

**Owner decision 2026-11-28 (ADR 0011 accepted):** the branch `p5-deploy-prep` (and `p5-deploy-prep.bundle`) is **ABANDONED, not merged**. Everything below that the branch added for P5 is obsolete: the P5 stack path, `deploy-stack.yml`, `render_stack.py`, `projects/p5-game.json`, the guard and RBAC changes and the old `setup-mac.sh`. The old `cd-bootstrap` parent and guard are not reinstalled on the fresh cluster. The section is kept only as history and for the P1 facts. This is what existed in the prepared deploy repo (`prepared-deploy-for-mac`, never run on the Mac):

| Principle | How it is met | Gap or note |
|---|---|---|
| Declarative, versioned | renderer writes `resources.json`, `record.json`, `commands.txt` and `bootstrap/cd-*.json` into Git | never hand-edit these |
| Immutable | images by `@sha256` digest, checked on both platforms before commit | Loki and Grafana by tag; Actions SHA pins pending (Mac, network) |
| Pulled and reconciled | parent `cd-bootstrap` and child Applications, `automated` with `selfHeal: true` | needs `setup-mac.sh` once |
| Git is the source of truth | a change, a promotion or a rollback is a commit, reviewed in a PR into protected `main` (ADR 0001) | rollback is a revert PR or a PR pinning the previous digest; never a live edit |
| Separate repos | app source in the P5 repo, desired state in the deploy repo; CI never touches the cluster; the app repo holds no deploy credential | the updater's deploy key writes to the deploy repo only, to a branch; the P1 receiver keeps `contents: write` on the deploy repo for P1 |
| Promotion is deliberate (ADR 0001) | release-only `vX.Y.Z` tags, allow-tags regex, digest pinned, branch write-back, PR gate | Image Updater is a new controller; verify items (Kustomize or Helm source, annotation or custom-resource config) are listed in the ADR |
| Ordering and health | sync waves: Namespace -2, AppProject -1, Application 0; startup, readiness and liveness probes on each component | waves inside the child (for example migrate before app) are done by the initContainer, not waves |
| Prune deliberate | `prune: false`, so the PVC is never removed | removed config leaves orphans; clean up by hand with the owner's approval |
| No secrets in Git | none: the TLS Secret and the Image Updater deploy key are made by hand on the Mac (P1 still has its own `CD_DISPATCH_TOKEN`) | key scope and rotation in section 10 and ADR 0001 |
| Isolation | three namespaces per installation, an AppProject per installation, ownership guard, reserved names and ports | one `LAB_SESSION` identity per installation |

**Image Updater (ADR 0001, Accepted); the rest of 11b is history (P1-only).** The paragraph below describes the old-repo route, which is not built; the new route is 11a. After a one-time bootstrap render with the initial digests, the controller keeps the image digests current in Git. Consequences for the deploy repo (deferred pass): the P5 stack child Application becomes a Kustomize source (a `kustomization.yaml` that lists `resources.json` plus an `images:` section, or the updater's write-back file), because the updater handles only Kustomize or Helm sources (verify; the current source is `directory: include resources.json`, `render.py:198`); the P1 foundation path stays a directory source and its records stay byte-identical; updater settings (annotations or an `ImageUpdater` custom resource: verify against the pinned docs); the controller is installed once by `setup-mac.sh` from a pinned, vendored manifest (recommended) or by an Argo Application (needs wider parent AppProject permissions). Tests: a P5 profile renders the `kustomization.yaml`; a P1 profile renders unchanged.

(Old repo, history: obsolete for P5.) Adding a service means adding a component to `projects/p5-game.json` (role `frontend` or `backend`; one image per
component named `ghcr.io/<repo>/<component>`; one local port each) and re-running `setup-mac.sh`. No renderer code change
is needed. Kinds outside the AppProject whitelist (ConfigMap, Service, Deployment, Pod, ReplicaSet, PersistentVolumeClaim; verified in
`render.py:24` and `render_stack.py:17`) are rejected, so an Ingress, Gateway API object, `Secret` or any
cert-manager CRD would require a deploy-repo change and a `setup-mac.sh` re-run. ADR 0005 (Accepted, option a) decides two
things: `networking.k8s.io/NetworkPolicy` becomes a managed kind (whitelist, guard RESOURCES and RBAC, renderer; re-run
`setup-mac.sh`); the TLS Secret is created by hand and not Argo-managed, so `Secret` is NOT whitelisted and the guard keeps
no Secret access. The renderer only needs the optional profile key `tls_secret_name`, which mounts the named Secret
into the NGINX component; the pod waits in `ContainerCreating` until the Secret exists. ADR 0009 (Accepted) adds a second optional profile key, `sidecars`: extra containers in one component's pod
(name, image pinned by digest in the profile, shared `emptyDir`, resources), rendered with a ConfigMap and no new Kubernetes
kind, so no whitelist or guard change; it needs renderer tests. Both keys go in the deferred deploy-repo pass. This Secret is the one deliberate
non-GitOps step (upgrade path: Sealed Secrets or External Secrets). The child AppProject has an empty `clusterResourceWhitelist`
(`render.py:191`), so cluster-scoped kinds (ClusterIssuer) cannot be created through it. Hand-made cluster steps
(Secret, `setup-mac.sh`) are recorded as admin steps, not app changes.

## 12. Traceability map

| # | Criterion | Component and flow | Evidence (planned) |
|---|---|---|---|
| 1 | Win with score 10, UI = GET | frontend, API, rules; flow 4.1 | browser test plays East/East/South/South; GET compare |
| 2 | Malformed, wall, completed rejected; own test | API validation, rules; flow 4.1 | exact status, code, requestId; GET unchanged; agent-assisted test (facilitator-approved, owner-reported 2026-11-29; `tests/GameApi.Tests/WallMoveRejectionTests.cs`), RED then GREEN |
| 3 | Restart with retained DB | PVC, migrate initContainer; flow 4.3 | same session id after restart; `No pending migrations` |
| 4 | Hint success, validation, timeout | `hint` service (and the egress gateway, accepted); flow 4.2 | three modes; state unchanged; three human judgements recorded separately |
| 5 | requestId through log and Grafana | NGINX (accepted), service telemetry, Loki, Grafana; flow 4.6 | `SAVE_FAILED` id from response to Grafana row, plus stored-state check |
| 6 | Review, pipeline, Service, restore | app repo CI (tests, vulnerability gate, release tag), Image Updater, deploy repo PR gate, Argo; flows 4.4 and 4.5 | the review is the PR gate: the app PR review, then the `image-updates` to `main` PR with CI checks and the owner's comment showing the digest; commit, digest, config revision, action through the Service, rollback (revert PR) keeps the DB |
| 7 | Evidence index | all | `evidence-index.md` with commands, exits, labelled limits |
| 1 to 5 (supplied checks) | the supplied HTTP runner (27 checks measured offline, exit 0) and browser checker (`IR/browser/rehearse.mjs`, not yet run) as extra evidence | supplied `Tests` project; React app keeping the supplied ids (section 18, conflict 11) | the runner output kept next to our own tests; the Playwright run on the React UI once it exists |

Rows added by the owner's plan (they strengthen the criteria above):

| Item | Strengthens | Component and flow | Evidence (planned) |
|---|---|---|---|
| Hints on the 7x7 board | 4 | hint adapter reading the stored board; flow 4.2 | three modes on the 7x7 board and on `reference`; stored state before and after identical |
| 7x7 board with random walls and treasures and a computed budget (ADR 0008 and 0010, Accepted) | 1, 2, 3 | BoardGenerator, validator, storage; flows 4.1, 4.3, 4.7 | E/E/S/S on `reference` scores 10; a wall and a completed-game action rejected on both boards; walls, treasures and budget identical before and after restart; seeded generation reproducible; N-seed property test (counts, no overlap, reachable, `budget >= shortest route`, every board won inside the budget by replaying the best route); RED then GREEN fixture per validator rule; fallback test; seed in the creation log and absent from responses |
| NGINX logs in Grafana (ADR 0009, Accepted) | 5 | Fluent Bit sidecar, Loki, Grafana; flow 4.6 | a 429 or 413 id found in the response, the NGINX line and Grafana by one filter |
| Edge and service rate limits | 2, 5 | NGINX, rate-limit middleware; flow 4.1 | a 429 at each layer with `Retry-After`; GET shows state unchanged; the 429 line found in the log and Grafana |
| Edge and service size limits | 2 | NGINX, Kestrel limit; flow 4.1 | a 413 at each layer; GET unchanged |
| Request id at both layers | 5 | NGINX, request-id middleware; flow 4.6 | one id in the response header, the error body, the NGINX log, the service log line and Grafana |
| HTTPS and NetworkPolicy (ADR 0005) | 6 | NGINX, TLS Secret, NetworkPolicy | browser lock icon; curl with the mkcert CA; throwaway-pod test for the NetworkPolicy |
| Enforced egress gateway (ADR 0003, Accepted) | 4, 5 | egress gateway, model pod, NetworkPolicies, C# resilience policy; flows 4.2 and 4.8 | demo 1: non-allowlisted call returns 403, Grafana row by `requestId`; demo 2: bypass blocked by NetworkPolicy; demo 3: model in timeout mode gives gateway 504, fallback hint, stored state before and after identical; each RED then GREEN, failures kept |
| P5 deploy repo, app-of-apps, PR gate (ADR 0011 Accepted; ADR 0001 addendum M1 and M3 Accepted) | 6 | new deploy repo, root app, Image Updater, CI; flows 4.4 and 4.5 | one release round-trip with the digest check for amd64 and arm64; rollback by retagging `release`; CI policy check with failing fixtures; refused push to `main` with the deploy key; a rehearsed switch to private repos (Argo still Synced); one practised deploy-key rotation |
| Microservice split B (accepted 2026-11-28) | 2, 3, 4, 5 | `game-api`, `session-store`, `hint`; flows 4.1 to 4.3; section 17.3 | rejections leave state unchanged through the store; restart returns the same session; `game-api` sends the stored state to `hint` (the browser sends none); requestId is one id across three services in Grafana; `session-store` down gives a clear error and no write |

Facilitator forward standards: traceability (this table), kept failure evidence, RED then GREEN,
faults (`SAVE_FAILED`, hint modes), testing the released artifact (test the built image, not the source), documenting the
why (variable-description.md (planning notes, not in this repo)), pure rules (section 2 L3), hygiene, an honest assistance record,
a clean final sync and live-walkthrough readiness (section 16). Detail lives in `acceptance-status.md`.

Owner-plan items (extend the criteria, never replace them): HTTPS (ADR 0005) is exercised by every browser flow; the
backend practices in section 17 each name the criterion they strengthen (mostly 2, 4 and 5); the "no vulnerable
packages" rule has its own evidence row in the evidence index (each scan as a command, exit and output).

## 13. Delivery plan

Detail and ticking stay in `checklist.md`; this is the order only.

| # | Milestone | Owner | Depends on | Moves criteria |
|---|---|---|---|---|
| M1 | **Dropped for P5 (2026-11-28):** the old deploy repo bundle is abandoned, not merged. Any P1 hygiene in the old repo is a separate P1 matter | none | none | none for P5 |
| M2 | **Decided 2026-11-28:** fresh cluster. The owner recreates minikube at about 4.5 GB / 4 CPUs with `--cni=calico` (destructive, owner-run; copy out evidence first; check `sysctl hw.memsize`) | owner (Mac) | none | 6 |
| M3 | **Obsolete for P5:** `setup-mac.sh` and `cd-bootstrap` of the old repo are not reinstalled. For P5 see M5e | none | none | none for P5 |
| M4 | **Package read and placeholders filled: done 2026-11-28** (week5-package-facts.md (planning notes, not in this repo); this pass) | planning | package | all |
| M4a | **Starting point and owned changes (no separate baseline milestone, owner decision 2026-11-28; the step-by-step version is build steps 0, 2, 3, 17 and 18 of golden-fleece-quest-services.md (planning notes, not in this repo) section 5, owned changes O1 to O18 in its section 2.2):** copy the supplied `source/` into `Golden-Fleece-Quest-Services` as the starting point (supplied code is copied, never edited in place; owned changes are small, listed commits). Every owned change has a test that **fails before and passes after** (facilitator standard 3), with the output kept: the hint server bind address (`S/hint-server/server.mjs:115`, ADR 0003 addendum E2); the release label from an env var (`S/Api/Program.cs:9`, ADR 0013); the new multi-stage multi-arch Containerfile. Still worth running early, as ordinary work and not as a milestone: `dotnet build`, the supplied HTTP runner (measured by the package reader: 27 checks, exit 0, offline) and `dotnet test` on `Rules.Tests` (not yet run by anyone; `run.py test` does not execute it, `IR/run.py:51,84-96`) | backend agent, owner | M4 | 1, 2, 3, 7 |
| M5 | The remaining Proposed ADRs decided (deep dive; split B, NGINX 0002, HTTPS 0005, ADR 0006, ADR 0007 and ADR 0011 are already decided; the app repo layout and the ADR 0009 thresholds are open) | owner with architect | M4 | all |
| M5e | **New P5 deploy repo (ADR 0011, Accepted; replaces M5b):** create the repo `Golden-Fleece-GitOps`; `base/` per component, overlays, `apps/`, AppProject `p5`, `bootstrap/`; NetworkPolicies; Fluent Bit sidecar YAML; CI (`kustomize build`, schema check, digest and platform check, policy check with failing fixtures, no Secret, pinned Actions); protect `main`; verify the Image Updater items (ADR 0001); install the updater as an Argo Application (add `p5-platform` only if its manifest needs a CRD or cluster-scoped kinds); on the fresh cluster: install Argo CD (pinned, scan pending), create the namespaces and the TLS and deploy-key Secrets, apply the root Application | owner with the audit agent (repo), owner (Mac) | M2, M4, M5 | 5, 6 |
| M5f | **Egress gateway (ADR 0003, Accepted):** gateway config and tests, model pod, backend-namespace default-deny and allow rules, C# hint client policy (ADR 0006), the three demos with RED then GREEN, measured request and limit for each new pod, cluster-total re-check (8a), memory-saving plan items 1 to 4 | owner with backend agent; owner (Mac) for enforcement | M5e or the old-repo route, M6, Q21, Q7 | 4, 5 |
| M5b | **ABANDONED (owner, 2026-11-28; superseded by M5e; history only).** Deploy-repo change (deferred pass): P5 stack path as a Kustomize source and Image Updater install and settings, after the "verify" checks in ADR 0001 (needs network); optional `tls_secret_name` key mounting the Secret; optional `sidecars` key with tests (ADR 0009); NetworkPolicy kind in whitelist, guard and renderer; re-run `setup-mac.sh`; Mac check whether the CNI enforces policy (the owner decides between "documented limitation" and a destructive Calico recreate); create the TLS Secret and the Image Updater deploy-key Secret after the first sync; protect `main` in the deploy repo | audit-prepare-deploy-repo, then owner (Mac) | M5 | 5, 6 |
| M5e-plan | **GitOps deep dive written 2026-11-29 (golden-fleece-gitops.md (planning notes, not in this repo); awaiting the owner's approval):** 21 build steps (0 to 20), one branch each, RED first, the Mac runbook in its section 8 and the Mac checks V1 to V10; coding starts only after approval. Build order inside it: guards and policy checks first, then policies, then components, then Image Updater, app-of-apps, CI | planning, then the build steps for this repo | M2, M4 | 3, 5, 6 |
| M5g | **App repos and CI (ADR 0011 sub-decision, settled by the owner's repo names 2026-11-28):** `Golden-Fleece-Quest-Web` (React build plus NGINX image) and `Golden-Fleece-Quest-Services` (three C# services, one image each); per-service build, tests, vulnerability gate, Dependabot | owner with backend and frontend agents | M4, owner's layout choice | 6 |
| M5d | P5 app repo publish workflow: `sha-<commit>` tag on every build; `vX.Y.Z` and (addendum M1, accepted) the moving tag `release` only on a published release after tests and the vulnerability gate; a manual `rollback` workflow with a `version` input using `docker buildx imagetools create` (M3, accepted); both platforms; prints the digest; no dispatch step (ADR 0001) | owner with backend and frontend agents | M4 | 6 |
| M5c | Board choices are decided (ADR 0010). Write board templates, fallback board and validator tests first (RED), then `BoardGenerator`, BFS, shortest route and the property test with the winnability replay (GREEN) (ADR 0008, 0010) | owner with backend agent | M4 | 1, 2, 3, 4 |
| M6 | Backend, in the 21 build steps (0 to 20, the last is mutation testing, ADR 0015) of golden-fleece-quest-services.md (planning notes, not in this repo) section 5 (changed from the earlier order, which did boards first: the split now comes first, steps 3 and 4, so the migrations move once and the supplied runner proves the split before any new feature). Order: import, restructure, release label; `session-store` and the client; M2 stored board; pure board code and generator (M5c); start-game and routes; M3 version; M4 idempotency; the `hint` service and its resilience; store resilience; limits; OpenAPI; telemetry; model and collector patches; containers; CI | backend agent | M4a, M5 | 1 to 5 |
| M7 | Frontend, in the 20 build steps (0 to 19) of golden-fleece-quest-web.md (planning notes, not in this repo) section 6 (plan awaiting the owner's review; ADR 0016 tooling **Accepted**): React app, accepted libraries (ADR 0004), phase transitions, reduced motion, the `harbour` edge-proxy image (NGINX), CI. **Keep the supplied element ids and `data-*` attributes** (section 18, conflict 11); the supplied checker (`IR/browser/rehearse.mjs`, unchanged, Playwright 1.61.0) passing is build step 6 and is re-run after every UI step. The checker asserts visible text in four places (plan 2.2). Needs backend step 4 for the first composed run | frontend agent (design from frontend-design-direction.md (planning notes, not in this repo)) | M5, backend step 4 | 1, 2, 3, 4, 5 |
| M7s | **Stretch, not in scope until the owner picks it up (frontend plan Q15 option C):** a backend move history: migration M5 (a moves table, expand-only) plus `GET /api/sessions/{id}/log` returning the moves with request ids; the UI would then read the ship's log from the server. Today the ship's log is browser `localStorage` (Q15 = B) | backend agent, if the owner asks | M6 | none (nice to have for 2 and 5) |
| M8 | First stack deploy on the Mac: first digests by one reviewed PR to the overlay (new repo; the old route was one manual `deploy-stack.yml` run), then one full release round-trip through Image Updater and the PR gate, then a rollback by retag | owner (Mac) | M2, M5e, M5d, M5f, M6, M7 | 6 |
| M8b | **Private-repo rehearsal (owner decision 2026-11-28, before the live demo):** switch the repos private on the Mac install; create Argo's repository read Secret and, only if the GHCR packages turn private, the `imagePullSecret` per namespace and the updater's registry credentials; force a refresh and a pod restart; practise one deploy-key rotation | owner (Mac) | M8 | 6 |
| M9 | Evidence, handover, individual demo prep, k6 run and scan results | owner | M8, M8b | 7 |

## 14. Open questions and assumptions

| # | Item | State |
|---|---|---|
| Q1 | Reverse proxy: NGINX, no YARP (ADR 0002) | decided: accepted 2026-11-28 (base image version and scan pending, network) |
| Q2 | Egress gateway for the hint path (ADR 0003): **NGINX egress with Calico policy, accepted 2026-11-28**. **E1 decided 2026-11-28: the hint service is its own pod. E3 decided 2026-11-28: gateway audit log via an optimised Fluent Bit sidecar (ADR 0009 pattern)**; both recorded as a dated addendum on ADR 0003. E6 is moot. Sidecar numbers: blocked, Mac | decided; numbers blocked: Mac, network |
| Q3 | Microservice boundaries and how they map to rules, storage, hint, telemetry | boundaries **decided: split B** (2026-11-28). Layout and the contracts between the three services are **designed** in golden-fleece-quest-services.md (planning notes, not in this repo) sections 1 and 3 (awaiting the owner's answers Q1 to Q13 there) |
| Q4 | Frontend libraries (ADR 0004) | decided: accepted 2026-11-28 (CVE scans pending, needs network) |
| Q5 | Frontend build and serving | decided: NGINX serves the build and proxies `/api` (ADR 0002, accepted 2026-11-28) |
| Q6 | Is the hint server its own process? | decided for the hint service: its own pod (ADR 0003 addendum E1). **E2 resolved:** yes, the supplied hint server runs alone as an image (`S/hint-server/Containerfile:3-9`, `node:22.23.2-alpine`, user `node`, port 5056); the mode is the env var `HINT_MODE`, not a command-line switch (`S/hint-server/server.mjs:18,24`; `run.py rehearse --hint-mode` only sets that env var). Two things to change: it binds `127.0.0.1` (`server.mjs:115`) and it does its own 400 ms race and fallback (`server.mjs:69,73-76`). Decided 2026-11-28: ADR 0003 addendum E2 |
| Q7 | Capacity: pause `cd-e2e-20261117-182740`, or raise minikube memory | **decided 2026-11-28: fresh cluster** (recreate, P1 gone); owner-run, owner checks Mac RAM first |
| Q8 | Endpoint paths, state fields, health path, ports, migrate args, `fs_group` | **resolved from the package (2026-11-28):** paths in api-endpoints.md section S; state fields section 1; health `/health` and `/healthz` on 8080; hint 5056; migrate args `--migrate` with `STORE=sqlite` and `GAME_DB`; `fs_group`: the numeric `$APP_UID` is defined by the base image, not the package, so the value is `TBD (blocked: read it from the pinned image, needs network)` |
| Q9 | Real memory and CPU per service, startup time, rollback time | blocked: Mac |
| Q10 | Does the Mac CNI enforce NetworkPolicy? (needed now: ADR 0005 uses it) | blocked: Mac |
| Q11 | Whether the facilitator accepts a services split instead of the supplied single API | **owner-reported 2026-11-28: the facilitator allows microservices**; no file evidence, so keep the facilitator's written answer if one exists |
| Q12 | HTTPS: option (a) mkcert Secret chosen (ADR 0005) | decided: accepted 2026-11-28. Still open: HSTS max-age (owner), Secret name and mount path, mkcert version scan (pending, network) |
| Q13 | Which service split (candidates in 17.3) | **decided 2026-11-28: split B**; fallback to A only if measurement says B does not fit (Q37) |
| Q14 | Do the supplied checker tests tolerate Problem Details bodies, an `ETag` header and `traceparent`? | The package's own error body is already one shape, `{ code, message, requestId }` (`S/Api/Contracts.cs:17-18`), and the browser reads exactly those names (`S/Api/wwwroot/client.js:22`). **Proposed: keep it and do not adopt Problem Details** (section 18, conflict 14); `ETag`, `If-Match` and `traceparent` are extra headers. **Answered (backend deep dive):** `S/Tests/Program.cs` checks only status codes, `code`, a non-empty `requestId` and whole-envelope equality between a response and a later GET (`:23,31,38,44,58`; `S/Tests/FixtureSupport.cs:46-50`), so extra headers are ignored and an extra `board` field is tolerated because both sides come from the same builder |
| Q15 | Resilience library and OpenAPI approach (ADR 0006), move safety (ADR 0007) | **decided 2026-11-28 (owner).** ADR 0006 Accepted, "use packages": `Microsoft.Extensions.Http.Resilience` (timeout, retry with jitter, breaker on the three outbound calls) and `Microsoft.AspNetCore.OpenApi` (generated, with `.Produces<T>()` and `.WithName` metadata and a test against api-endpoints.md); tracing stays built-in (**parent interpretation, owner may change**). ADR 0007 Accepted, option 4: `Version` with `ETag` and `If-Match` (412 `STALE_VERSION`) and `Idempotency-Key` (422 `IDEMPOTENCY_KEY_REUSED`, 24 h retention). Still open: exact pinned versions and scans (Q16, `pending scan (needs network: Mac or CI)`), the resilience constants and exact header formats (backend deep dive) |
| Q16 | Exact pinned versions and scan results for every package and image | blocked: network (Mac or CI) |
| Q17 | Board choices left open by ADR 0008: treasures, wall count, move budget, attempts, seed | decided: ADR 0010, accepted 2026-11-28. (f) `SolvabilitySeedCount` = 1000 seeds in the property test: owner-confirmed 2026-11-28 |
| Q23 | On the 7x7 board, does the game complete only on the exit with all 3 treasures (score 30)? | decided: owner-confirmed 2026-11-28; still depends on Q18 (the supplied rules) |
| Q24 | Image Updater install method | **decided 2026-11-28: (ii) an Argo Application** managed by the new repo. Still to verify (needs network): does its install carry a CRD or cluster-scoped kinds (then a small `p5-platform` AppProject), the pinned version, the sync order (ADR 0001, ADR 0011) |
| Q25 | Image Updater: does the pinned release write a digest for a semver tag? Annotations or `ImageUpdater` custom resource? Does Kustomize load `resources.json`? Who opens the PR? Poll interval, controller memory | blocked: network, then the Mac (ADR 0001 verify list) |
| Q26 | Auto-merge after CI instead of the owner's review comment | option recorded, not chosen (ADR 0001); owner may decide later |
| Q27 | Shipper outage threshold. The single 10 s is **proposed to be replaced** by per-pod thresholds: edge NGINX pod about 5 s per sidecar crash (the whole game is offline); egress gateway pod up to about 30 s (hints degrade to the fallback); a second crash within 10 minutes (CrashLoopBackOff lengthens the outage) triggers the separate-pod design | **accepted by the owner 2026-11-28** (ADR 0009 second addendum); the numbers are user-impact guesses, measurement blocked: Mac |
| Q28 | Deploy-key rotation period | **decided 2026-11-28: 90 days, or immediately on a leak** (ADR 0011 decision record). Reminder mechanism (calendar entry or issue): owner's choice |
| Q29 | New P5 deploy repo (ADR 0011) | **accepted 2026-11-28**; the facilitator allows a second deploy repo (owner-reported, keep the evidence). Repo name: **Golden-Fleece-GitOps** (owner, 2026-11-28) |
| Q30 | What to do with the already-sent branch `p5-deploy-prep` | **decided 2026-11-28: abandoned, not merged** (history only) |
| Q31 | ADR 0001 addendum: digest strategy on a moving `release` tag (M1), retag as rollback (M3), PR digest check for amd64 and arm64 (and equal to `release`) | M1 and M3 **accepted 2026-11-28** (M1 "as the basis of the accepted rollback"); M2 stays with ADR 0011. Still blocked: verify the digest strategy in the pinned Image Updater docs (network) |
| Q32 | Namespaces `prefix-egress` and `prefix-external`: names, and whether Argo or the bootstrap creates namespaces (recommended: bootstrap, so the project has no cluster-scoped rights) | **decided by the owner 2026-11-29** (GitOps plan GQ1, the recommendation: the bootstrap creates the namespaces) |
| Q34 | Egress and mTLS: **decided 2026-11-28, NGINX egress plus Calico policy (ADR 0003 option 1)**. Istio ambient (option 5) is a deferred future upgrade: "adopt later; unlikely to fit on 8 GB". Revisit only if measurement shows spare memory; it needs a new superseding ADR and the five verify checks | decided; Istio deferred |
| Q35 | Sizing in section 8a for the 8 GB Mac (owner-stated): Docker Desktop about 5 to 5.5 GB, minikube 4608 MB / 4 CPUs, `--cni=calico` | **recreate decided 2026-11-28 (owner-run)**; confirm RAM with `sysctl hw.memsize` and measure real use: blocked: Mac |
| Q37 | Memory-saving plan (section 8a.1): which Argo CD parts to leave out at the fresh install (dex, notifications, applicationset)? Is the .NET heap cap set by bytes or percent? Keep split B or fall back to A after measurement? (the P1 pause question is moot) | **decided in part by the owner 2026-11-29:** GQ2 = A (a pinned, trimmed Argo CD reinstall) and GQ15 (the cut order) = the recommendation; the heap cap and the split stay as built until the Mac measurement says otherwise (blocked: Mac) |
| Q36 | Rollback mechanics (ADR 0001 M3): `rollback` workflow with a version input, retag by **`docker buildx imagetools create`** (not crane); run summary as the audit record; expand-then-contract migration rule for the backend | **decided: accepted 2026-11-28**. Buildx version and scan: pending (network) |
| Q38 | Istio ambient experiment after the NGINX egress works (section 8a): larger VM memory plus macOS swap, compared with the 4.5 GB baseline by latency and OOM count. Does Docker Desktop's own VM swap help? | owner plan, an experiment not a decision; blocked: Mac measurement. Adoption needs a new ADR superseding ADR 0003 |
| Q18 | Does the supplied rules code and checker accept a 7x7 board? Exact `boardId` field handling. The facilitator reportedly allows 7x7 (owner-reported, no file evidence) | **resolved from the package:** the rules library accepts any size (`S/Rules/Rules.cs:32`); the API, the DB row, the browser and the HTTP runner assume `reference` (`S/Api/Routes.cs:31,34`; `S/Api/GameDb.cs:9-14`; `S/Api/wwwroot/styles.css:6`; `S/Tests/Program.cs:12-16`). `boardId` is a string field in the request, the envelope and the `BoardId` column; only `reference` is accepted. Keep the facilitator's written answer as evidence |
| Q20 | ADR 0009 numbers: sidecar memory request and limit, `emptyDir` size limit, exact Fluent Bit version, digest and scan | tool decided (ADR 0009 accepted 2026-11-28); numbers blocked: Mac, network |
| Q21 | NetworkPolicy enforcement | **decided 2026-11-28: the fresh cluster uses Calico.** Still to prove on the Mac: a throwaway pod is refused (ADR 0003 demo 2, ADR 0005) |
| Q22 | Decide ADR 0002 before ADR 0009 is accepted | decided: both accepted 2026-11-28 |
| Q39 | Name of the new P5 deploy repo | **decided 2026-11-28: `Golden-Fleece-GitOps`** (frontend `Golden-Fleece-Quest-Web`, backend `Golden-Fleece-Quest-Services`) |
| Q40 | App repo layout (ADR 0011 sub-decision) | **settled by the owner's repo names, 2026-11-28:** two app repos (`Golden-Fleece-Quest-Web`, `Golden-Fleece-Quest-Services`) plus `Golden-Fleece-GitOps`, three in total. Consequence: two CI pipelines, and the frontend and backend share no code; the contract between them is api-endpoints.md (planning notes, not in this repo). The ADR 0011 sub-decision is closed in the ADR file by a dated note (parent, 2026-11-29) |
| Q41 | Going private: when to switch (rehearse before the demo, M8b), whether the GHCR packages also turn private (separate setting, verify), the read credential type for Argo (read-only key or token) | awaiting owner decision; verify in the GitHub docs (blocked: network) |
| Q42 | The log sidecars' read-only mount: does the pinned Fluent Bit run with its position database on a separate writable `emptyDir`, and what happens to repeated lines after a restart? | blocked: Mac |
| Q43 | E2 hint split: the supplied Node hint server is the simulated external provider, the C# `hint` service the authoritative adapter | **decided 2026-11-28 (owner), ADR 0003 addendum E2** |
| Q44 | The supplied Node server races a 400 ms deadline itself and answers with its own fallback (`S/hint-server/server.mjs:69,73-76`), so in `timeout` mode it never hangs and the egress gateway would not see a 504 (ADR 0003 demo 3), and in `validation` mode it already replies with a fallback, so the C# validator would not see an illegal action (ADR 0003 evidence item 4). Options: (a) config only: set the gateway read timeout below `HINT_DEADLINE_MS` (recommended, no code change); (b) an owned patch that returns the raw model answer; (c) write the model in C#. Which? | **decided 2026-11-28 (owner), ADR 0003 addendum:** (a) gateway read timeout about 300 ms, below `HINT_DEADLINE_MS`; (b) owned patch so validation mode returns the impossible direction. Each has a RED then GREEN test (flow 4.8) |
| Q45 | Telemetry: containerise the supplied Python collector (owned bind-address change, `IR/collector/collector.py:94`) so the supplied spans reach Loki | **decided 2026-11-28 (owner), ADR 0013 D4:** own small container, pinned base image (`pending scan (needs network: Mac or CI)`), memory `TBD (blocked: Mac)`; counted in 8a and 8a.1 |
| Q46 | The React UI honours `?boardId=reference`, so the supplied browser checker still runs with only its base URL changed | **decided 2026-11-28 (owner)** |
| Q47 | Release label read from env var `RELEASE_LABEL`, defaulting to `unknown` (ADR 0013 D2; settled with services-plan Q11, owner 2026-11-28; an unlabelled build must not claim `known-good`), so each image reports its real release in `X-Lab-Release` | **decided 2026-11-28 (owner), ADR 0013 D2** |
| FQ11 | Frontend plan Q11: name of the edge-proxy image component | **decided 2026-11-28 (owner): `harbour`** (`ghcr.io/<owner>/golden-fleece-quest-web/harbour`); comment "the edge proxy: TLS, static files, /api routing". Not the same as Q11 above (the frontend plan has its own numbering) |
| GQ1 to GQ15 | GitOps plan questions (golden-fleece-gitops.md (planning notes, not in this repo) section 14): namespace names and who creates them (extends Q32), Argo CD install and trim (Q37), who opens the `image-updates` PR, Pod Security level, how `HINT_MODE` is switched, `TRAINING_FAILURES`, where `RELEASE_LABEL` comes from (the deploy pins only digests), Loki persistence, Grafana access, third-party image bumps, key-rotation reminder (Q28 residual), going private (extends Q41), the criterion-3 delete-storage demo, the independent reviewer, and the cut order if memory does not fit (Q37). Q41 above stays open | **decided by the owner 2026-11-29:** GQ1 and GQ3 to GQ15 = the recommendations, GQ2 = A, GQ8 = B (a 1 Gi PVC for Loki) |
| FQ15 | Frontend plan Q15: where the ship's log lives | **decided 2026-11-28 (owner): B**, `localStorage` per session id, display history only. Option C (backend move history, M5 plus `GET /api/sessions/{id}/log`) is a backend stretch goal, row M7s in section 13 |
| Q19 | Rate-limit and size-limit numbers at both layers (17.4) | blocked: Mac (k6 measurement); owner approves the final numbers |

**Cross-check findings (second pass, 2026-11-28; against checklist.md, deploy-repo-audit.md, deploy_repo.md, acceptance-status.md):**
- Drift fixed in this draft: the first L2 diagram showed the gateway pushing logs to Loki; NGINX cannot without a shipper pod.
- Deploy-repo facts used: the AppProject whitelist is exactly ConfigMap, Service, Deployment, Pod, ReplicaSet, PVC (`render_stack.py:17`); the renderer injects `ASPNETCORE_URLS` into every component, including NGINX; there is no Secret support and no NetworkPolicy (`deploy_repo.md` lines 286, 357-361).
- Acceptance-status standard 6 (document the why) also applies to every new NGINX, TLS, resilience and rate-limit number; each gets a why in variable-description.md.
- Checklist: the "next planning pass" item is done; the ADR-0002 owner-decision line reads "owner leaning NGINX (not final)" (fixed 2026-11-28); fifth pass: it should now read "ADR 0002 accepted 2026-11-28" (passed to the checklist).
- Memory: profile limits sum to 1152Mi (frontend 256 + backend 384 + Loki 256 + Grafana 256, `p5-game.json`); each extra .NET service and its PVC adds to that on a cluster that reached 97% (`deploy_repo.md` lines 400-402).

Assumption A1: the owner's microservices plan is allowed because the owner's plan takes precedence over the manual
baseline (the project rules). Risk: acceptance criteria are still judged on the reference contract.

## 15. ADR index

| # | Title | Status | Date |
|---|---|---|---|
| [0001](adr/0001-deploy-route-pull-based-gitops.md) | Deploy route for P5: Argo CD Image Updater with promotion controls (release tags, digest pin, branch write-back, PR gate, deploy key); addendum 2026-11-28 (M1 digest strategy on `release`, M3 `rollback` workflow with `docker buildx imagetools create`, release tag = intended release, audit, expand-then-contract data rule: both accepted; M2 is now settled by ADR 0011, Accepted) | **Accepted** (owner; install method, version and scan pending); addendum M1 and M3 **Accepted** 2026-11-28 | 2026-11-28 |
| [0002](adr/0002-api-gateway-reverse-proxy.md) | Reverse proxy as the single entry point: NGINX (ADR 0005 and 0009 depend on it) | **Accepted** (owner) | 2026-11-28 |
| [0003](adr/0003-egress-gateway-for-hint-path.md) | Enforced egress gateway for the hint path: option 1, NGINX egress with Calico NetworkPolicy; option 5 Istio ambient deferred ("adopt later; unlikely to fit on 8 GB"; later experiment, section 8a); addendum 2026-11-28: E1 hint service own pod, E3 Fluent Bit sidecar for the audit log; second addendum 2026-11-28: E2 the supplied Node hint server is the simulated external AI provider, the C# `hint` service is the authoritative adapter | **Accepted** (owner) | 2026-11-28 |
| [0004](adr/0004-frontend-liveliness-libraries.md) | Frontend liveliness libraries and screen transitions | **Accepted** (owner) | 2026-11-28 |
| [0005](adr/0005-https-for-the-apis.md) | HTTPS for the APIs (option a: mkcert at NGINX); addendum 2026-11-28: mTLS upgrade via Istio ambient (note only) | **Accepted** (owner) | 2026-11-28 |
| [0006](adr/0006-backend-resilience-telemetry-openapi-dependencies.md) | Backend resilience, tracing and OpenAPI: new dependencies (Accepted by the owner 2026-11-28: packages for resilience and OpenAPI; tracing built-in) | Accepted | 2026-11-28 |
| [0007](adr/0007-move-safety-version-and-idempotency.md) | Move safety: session version (ETag) and idempotency key (Accepted by the owner 2026-11-28: option 4, both) | Accepted | 2026-11-28 |
| [0008](adr/0008-enhanced-treasure-hunt-boards.md) | Enhanced treasure-hunt boards (7x7, random walls per New game, `reference` fixed) | **Accepted** (owner) | 2026-11-28 |
| [0009](adr/0009-ship-nginx-logs-to-loki.md) | Ship NGINX logs to Loki with a Fluent Bit sidecar (version, digest and memory limit still pending; addendum 2026-11-28: outage mitigation; second addendum 2026-11-28: per-pod outage thresholds, **Proposed**, and the read-only log mount, owner decision) | **Accepted** (owner); second addendum thresholds **Proposed** | 2026-11-28 |
| [0010](adr/0010-board-constants-and-computed-move-budget.md) | Board constants, random treasures and a computed move budget (settles the open choices of ADR 0008) | **Accepted** (owner) | 2026-11-28 |
| [0011](adr/0011-new-deploy-repo-for-p5-kustomize-app-of-apps.md) | A new deploy repo for P5: Kustomize-native, app-of-apps, own AppProject; decision record 2026-11-28 (old branch abandoned, fresh cluster, Image Updater as an Argo Application, 90-day key rotation, private repos, read-only log mounts); sub-decision "app repo layout" | **Accepted** (owner, 2026-11-28); sub-decision "app repo layout" **Accepted** (3 repos, owner 2026-11-28) | 2026-11-28 |
| [0013](adr/0013-extend-the-supplied-source.md) | Extend the supplied source: board-per-session migration (expand then contract), release label from an env var, multi-stage multi-arch Containerfile, containerised collector | **Accepted** (owner, 2026-11-28) | 2026-11-28 |
| [0014](adr/0014-dev-and-test-only-tooling-for-the-services-repo.md) | Dev and test only tooling for `Golden-Fleece-Quest-Services`: `dotnet-ef`, `Microsoft.EntityFrameworkCore.Design`, `Microsoft.AspNetCore.Mvc.Testing` | **Accepted** (owner) | 2026-11-28 |
| [0015](adr/0015-mutation-testing-with-stryker-net.md) | Mutation testing with Stryker.NET (pinned dotnet tool, dev and CI only) on the pure-logic projects; `break` score 70 proposed, to tune after the first run | **Accepted** (owner; the threshold value is a proposal) | 2026-11-28 |
| [0017](adr/0017-tooling-and-third-party-images-for-the-deploy-repo.md) | Tooling and third-party images for `Golden-Fleece-GitOps`: own bash and Python (PyYAML) checks plus pinned `kustomize` and `kubeconform`, Trivy on every pinned image digest, third-party images bumped by reviewed PR | **Proposed** (awaiting owner decision) | 2026-11-29 |
| [0016](adr/0016-frontend-build-and-test-tooling.md) | Frontend build, test and lint tooling for `Golden-Fleece-Quest-Web`: Vite, Vitest with jsdom, React Testing Library, ESLint gate, `@playwright/test` and the supplied checker at 1.61.0, `@axe-core/playwright`, a non-root NGINX base; no MSW. Amendment 1 Accepted (owner, 2026-11-28): ESLint 10, no `eslint-plugin-jsx-a11y` | **Accepted** (owner, 2026-11-28; no MSW) | 2026-11-28 |

## 16. Code style for coding agents (beginner-readable, Week 4 compliant)

**Authority: week4-coding-standards.md (planning notes, not in this repo)** (concepts C1 to C14, etiquette E1 to E16, reconciliations R1 to R14 and the 20-item reviewer checklist). This section is only the short form. If they disagree, that file wins on which concepts must appear and the project rules win on formatting. Supplied package code is copied unchanged (R5); the rules below apply to code we write.

The owner must explain every line live. In short:
- Plain descriptive names; PascalCase for types, methods, properties; camelCase for parameters, locals and private fields; interfaces start with `I`. No abbreviations (`x`, `y`, `dx`, `dy` are the contract words and stay).
- One job per method, short files, one main type per file named after it, file-scoped `namespace`, braces on every `if`, a top-of-file comment where the job is not obvious, a `///` summary on every public type and method, inline comments say why.
- Named constants for every number and reason code, with a why-comment (tests keep literals on purpose).
- Models are `record`s, state has private setters, rules are pure and return a new state; an expected player error is a result (`INVALID_REQUEST`, `ILLEGAL_ACTION`, `GAME_COMPLETE`), a broken assumption is an exception. Catch only specific exception types; the one `catch (Exception)` is the outer HTTP boundary that logs the requestId and returns 500.
- Nullable reference types on, **warnings as errors**, never `!`. Guard every nullable (`is not null`, `HasValue`, `TryGetValue`).
- Interfaces and constructor injection **only at real seams** (board provider, random source, session store, hint model, clock if needed), kept in a `private readonly` field. No factories, mediators, generic repositories, inheritance trees or custom generics.
- LINQ only in the simple form: at most 3 steps (`Where`, `OrderBy`, `Select`, `ToArray`), one per line, each with a loop twin or a test as oracle; everything else is `foreach`. At least one such query exists (the allowed-moves list).
- `async`/`await` and `CancellationToken` only where the work is real I/O (HTTP, SQLite, file); never on pure rules.
- Tests: real xUnit via `dotnet test`, `// Arrange`, `// Act`, `// Assert`, `[Theory]` rows, names like `Behaviour_in_situation`, independent literal expectations, every rejection asserts acceptance, reason and every field, a named regression test per defect with RED then GREEN kept.
- A new dependency needs an ADR and a scan (section 17.1, "no vulnerable packages").

**C# (good and bad)**
```csharp
namespace TreasureHunt.Rules;

/// <summary>Says whether a move is inside the board. Inputs are never changed.</summary>
public static class PositionRules
{
    // Rejection reason, held as a named constant so no string is repeated (E3).
    public const string Edge = "EDGE";

    public static bool IsInsideBoard(Board board, Position candidate)
    {
        if (candidate.X < 0 || candidate.X >= board.Width)
        {
            return false;   // decisive: outside the board
        }
        if (candidate.Y < 0 || candidate.Y >= board.Height)
        {
            return false;
        }
        return true;        // only after both checks
    }
}
// Bad: public static bool In(Board b, Position p) => p.X >= 0 && p.X < b.Width && p.Y >= 0 && p.Y < b.Height;
// Bad: one-line "if (x) return false;", a public setter on state, "result!.State", catch (Exception) in a rule.
```

**TypeScript / React**
```tsx
// Good: descriptive names, early return, no clever chaining. Keeps the supplied element ids (section 18, conflict 11).
const MAXIMUM_SCORE_ON_REFERENCE_BOARD = 10; // the reference treasure is worth 10

// Shows the final score when the game is complete.
function CompletedMessage({ isComplete, score }: { isComplete: boolean; score: number }) {
  if (!isComplete) {
    return null;
  }
  return <p id="completed-message">Game complete. Score: {score}</p>;
}
// Bad: const C = ({c, s}: any) => c && <p>{s}</p>;
```
Frontend rules that the build enforces (detail: golden-fleece-quest-web.md (planning notes, not in this repo) 1.3; each is proved by a probe file that must fail lint or typecheck): `strict` and `noUncheckedIndexedAccess` on; no `any`; no `!`; no magic numbers (named constants with a why-comment); braces on every `if`; no nested ternary; functions at most 40 lines and files at most 150; no `dangerouslySetInnerHTML`, `eval` or `new Function`; server state only through TanStack Query; every supplied element id kept; `data-field` elements hold only the machine value (the supplied checker reads their text exactly); tests state the behaviour in the name, use literal expected values, fake timers and a hand-written fake `fetch`; no attribution text in any commit or file.

**Python**
```python
# Good
MAXIMUM_PORT = 65535  # TCP ports stop here

def is_valid_port(port_number):
    """Say whether the number can be a TCP port."""
    if port_number < 1:
        return False
    if port_number > MAXIMUM_PORT:
        return False
    return True
# Bad: ok = lambda p: 0 < p < 65536
```

**bash**
```bash
# Good: stop on errors, explain why, quote variables.
set -euo pipefail   # a half-finished deploy step is worse than a stopped one
echo "Checking port ${PORT_NUMBER}"
# Bad: cd $DIR; rm -rf *
```

**YAML (workflows and manifests)**
```yaml
# Good: pinned by full SHA, least privilege, a comment saying why.
permissions:
  contents: read   # this job only reads the code
steps:
  - uses: actions/checkout@<40-hex commit SHA> # v7  (never a moving tag)
# Bad: permissions: write-all, and uses: actions/checkout@main
```

## 17. Backend engineering showcase

Audience: the owner's manager, the facilitators and stakeholders. Principle: show strength in behaviour and design, not
clever code. Every item must still read like a careful beginner wrote it (section 16), fit 3 GB, and keep the supplied
package's contract (verified, api-endpoints.md (planning notes, not in this repo) section S). **Core** = planned. **Stretch** = only if time and memory allow.
The new packages are in ADR 0006 (`Microsoft.Extensions.Http.Resilience` and `Microsoft.AspNetCore.OpenApi`, with their transitive trees); ADR 0007 needs none; the rest use the .NET framework itself.

### 17.1 Practices

| # | Practice | Tier | Dependency | Criterion it strengthens | How it shows |
|---|---|---|---|---|---|
| 1 | Hexagonal boundaries per service; the rules core is pure (no I/O, clock, randomness, no input mutation) | core | none | 1, 2 | rules unit tests need no database or HTTP |
| 2 | OpenAPI document per service, generated from the routes (ADR 0006), plus a version in the path or header | core | `Microsoft.AspNetCore.OpenApi`, version `TBD (blocked: pin and scan, needs network)`, scan `pending scan (needs network: Mac or CI)` | 1 to 4 | a test checks the generated document lists every endpoint in api-endpoints.md |
| 3 | One error shape everywhere: the supplied `{ code, message, requestId }` body (`S/Api/Contracts.cs:17-18`), kept as is. RFC 9457 Problem Details is **dropped to stretch** (Q14, section 18 conflict 14): the supplied browser reads `code`, `message` and `requestId` by name | core (already in the package) | none | 2, 5 | one error shape; `INTERNAL_ERROR` for the outer boundary |
| 4 | Optimistic concurrency: session version as ETag, `If-Match` optional (ADR 0007, Accepted) | core | none | 2 | double-submit test, GET unchanged |
| 5 | Idempotency key for moves (ADR 0007, Accepted, now core): `session-store` stores key, session id, body hash and response; replay or 422; 24 h retention, cleanup on write | core | none (one extra table) | 2 | double-click gives one move; replay identical; reused key with another body gives 422 |
| 6 | Resilient outbound calls: timeout, retry with jitter, circuit breaker (ADR 0006, Accepted) on `game-api` to `hint`, `game-api` to `session-store` and `hint` to the gateway; settings as named constants with reasons. Today `HintClient` uses a plain `HttpClient` with a 5 s timeout (`S/Api/HintClient.cs:48`) | core | `Microsoft.Extensions.Http.Resilience`, version `TBD (blocked: pin and scan, needs network)`, scan `pending scan (needs network: Mac or CI)`; Polly comes with it | 4 | one test per behaviour: timeout gives the fallback; retry; breaker open, half-open, closed |
| 7 | Health, readiness and liveness endpoints; graceful shutdown | core | none (framework) | 3, 6 | probes in the profile; a move in flight finishes on SIGTERM |
| 8 | Structured logs with requestId and W3C trace id; `traceparent` through NGINX to the services (ADR 0006). The package already logs JSON on stdout with `{RequestId}` and `{TraceId}` (`S/Api/Program.cs:14-20,55-56`) | core (already in the package) | none | 5 | one id from browser to Grafana |
| 9 | OpenTelemetry: **already present** (`OpenTelemetry.Extensions.Hosting` 1.19.0, source `Academy.Game`, `AlwaysOnSampler`, span `game.action`, `S/Api/Telemetry.cs:25-39`), so it is not a new dependency for `game-api`. It uses a custom JSON exporter to the collector, **not OTLP** (`S/Api/Telemetry.cs:14,43`). A trace backend stays out of scope | core for the existing spans; new spans in `session-store` and `hint` reuse the same package (scan still pending) | none new (ADR 0006, revised) | 5 | action span for a request id found in Grafana |
| 10 | Database per service, still SQLite, one PVC each, explicit migrate step | core for the one service that owns data; more only if the split needs it | none | 3 | `No pending migrations` on restart |
| 11 | Defence in depth at the edge and the service: rate limits, request-size limits and the request id, plus input validation (details in 17.4) | core | none (NGINX directives; `Microsoft.AspNetCore.RateLimiting` and Kestrel limits are in the framework) | 2, 5 | 429, 413 and id tests at both layers |
| 14 | Boards as data with a generic rules core and board validation (ADR 0008, Accepted) | core | none (JSON in the framework) | 1, 2, 3, 4 | validation tests, one failing fixture per rule (RED then GREEN); E/E/S/S on `reference` |
| 16 | Random 7x7 walls and treasures kept out of the pure core: `BoardGenerator` with an injected seeded random source, BFS reachability check, up to 100 attempts, known-good fallback, walls, treasures, budget and seed stored with the session (seed logged, not returned) (ADR 0010) | core | none (`System.Random`, BFS in plain C#) | 1, 2, 3 | seeded run is reproducible; property test over N seeds all reachable; a failing random source proves the fallback; restart returns the same board |
| 17 | Computed move budget: shortest route over the 6 treasure orders (BFS distances) plus 10 extra moves (ADR 0010) | core (promoted from stretch: random treasures need it to stay fair) | none | 2 | every generated board provably winnable: the best route is replayed through the rules core inside the budget |
| 18 | Edge logs in Grafana through a Fluent Bit sidecar, JSON logs with the request id (ADR 0009) | core (ADR 0009 and ADR 0002 accepted) | Fluent Bit image, pinned by digest, scan pending | 5 | an edge 429 or 413 found in Grafana by its id |
| 15 | Hints server-authoritative and side-effect free, on the stored 7x7 board | core | none beyond ADR 0006 | 4 | three hint modes; stored state identical before and after |
| 12 | Test pyramid: many rules unit tests, fewer HTTP integration tests, a few consumer contract tests (check each consumer call against the OpenAPI file), one k6 load test with an SLO | core (unit, integration), stretch (contract, k6) | k6 is a CI tool, not a NuGet package; its version and scan: pending | 1 to 6 | RED then GREEN files kept |
| 19 | .NET container tuning for a small cluster: Workstation GC (`DOTNET_gcServer=0`), a heap cap (`DOTNET_GCHeapHardLimit` or `DOTNET_GCHeapHardLimitPercent`), `DOTNET_PROCESSOR_COUNT=1`, and a container memory limit above the heap cap. Each value is an env var with a comment saying why (section 8a.1 item 4; variable-description.md) | core | none (runtime settings) | 3, 6 | `kubectl top` per pod idle and under k6 before and after; no OOMKilled; the numbers kept as evidence |
| 20 | Mutation testing with Stryker.NET (ADR 0015, Accepted) on `Rules`, the board code, the move-safety logic and the hint advisor; a `break` score (70 proposed, to tune after the first run); survivors are killed by a test or logged with a reason; CI on pull requests that touch those paths, or nightly if too slow | core | `dotnet-stryker` as a pinned local tool, never in an image; version `TBD (blocked: network)`, scan `pending scan (needs network: Mac or CI)` | 2, 7 | the baseline report is the RED, the threshold met is the GREEN |
| 13 | CI vulnerability gate (covers the two new NuGet packages and Polly, ADR 0006): `dotnet list package --vulnerable --include-transitive`, `npm audit --omit=dev`, Trivy or Grype on images; fail on high or critical; Dependabot | core | none (tools in CI) | 6 | one evidence row per scan |

Skipped, one line each: a service mesh, a message broker, a C# API gateway (NGINX covers the edge), a second database
engine, authentication, a trace backend, CQRS and event sourcing, generic repositories and mediator layers (too heavy or
too hard to explain line by line).

### 17.2 What this means for each service
Layout, shared project, namespaces and the mapping of every supplied file are decided in golden-fleece-quest-services.md (planning notes, not in this repo) sections 1 and 2 (`src/Rules` unchanged, one small `src/Shared`, `src/GameApi`, `src/SessionStore`, `src/Hint`, plus `model/` and `collector/` images). Each service has: `Domain` (pure rules), `Application` (use cases that call ports), `Adapters` (HTTP routes, SQLite,
hint client, telemetry). In `game-api` the supplied `Rules` project **is** the `Domain` (a library with no ASP.NET reference, `S/Rules/Rules.csproj:2-8`), the supplied `Api` project holds the adapters and the new use cases go in an `Application` folder. Dependencies point inward. One short file per job. Names like `MovesRemaining`, and a constant
for every limit with a comment saying why. The Week 4 rules apply on top (section 16): a seam is an interface with one or a very few operations, received by constructor and kept in a `private readonly` field (`IBoardProvider`, `IRandomSource`, `ISessionStore`, `IHintModelClient`); LINQ is at most three simple steps with a loop twin; nullable warnings are errors; reasons are one shared `ErrorCodes` static class (E3). Each interface has a test double with an observation counter (`FixedBoardProvider`, `FixedRandom`, `InMemorySessionStore`, `FixedHintModel`; C11), so a test proves the double was used.

### 17.3 Service split: B accepted (owner, 2026-11-28); A and C kept as the options considered

| Split | Services | Pros | Cons | Memory |
|---|---|---|---|---|
| A. Baseline-plus | `game-api` (rules, routes, storage, telemetry) and `hint` | fewest pods; matches the supplied package; the hint timeout is a real network failure | the "microservices" story is thin | 2 .NET pods plus NGINX, Loki, Grafana |
| B. Rules apart from storage | `game-api` (routes, rules, hint client), `session-store` (owns SQLite, small HTTP API), `hint` | shows database per service, single writer and a contract between services | each move makes an extra call; more failure cases | 3 .NET pods plus the above |
| C. Read and write | `game-commands` (moves, owns SQLite), `game-queries` (read-only GETs), `hint` | shows a CQRS-lite split | a second reader of the SQLite file breaks single-writer unless it calls the command service; most to explain | 3 .NET pods plus the above |

**Decision (owner, 2026-11-28): split B** (`game-api`, `session-store`, `hint`). `game-api` holds the routes, the pure rules core, the start-game use case, `BoardGenerator` and the clients for the other two; `session-store` is the only owner of the SQLite file and the PVC (single writer, `Recreate`, `migrate` initContainer); `hint` is its own pod and reaches the model only through the egress gateway (ADR 0003). The rules core is a pure library inside `game-api`, never called over HTTP.
Consequences: every move makes an extra HTTP call to `session-store`, so its timeout, retry and failure case are in ADR 0006 and section 9; the request id and `traceparent` pass through all three services; each service needs its own request, limit and probes. A separate ADR was not written (the choice is reversible by a Git change, though costly in code); the owner may ask for one.

Memory note (8 GB Mac, section 8a): B is 3 .NET pods; **if measurement shows B does not fit in the 4.5 GB cluster, A (2 pods) is the fallback** (decision rule in section 8a.1 item 5). Per-pod numbers: `TBD (blocked: measure on the Mac)`.

### 17.4 Rate limiting, size limits and the request id: two layers

Why two layers: the edge protects the small pods before a request costs anything; the service protects itself when the edge is
bypassed (port-forward straight to a Service, another pod in the cluster, a config mistake at NGINX). Values are named
constants or config keys with a stated reason; none is invented here. Every number is `TBD (blocked: measure with k6 on the
Mac; owner approves)`. All of it uses the framework or NGINX built-ins, so no new package (ADR not needed). Skipped: a
distributed rate limiter (one pod per service, so in-memory is enough; upgrade when replicas exceed 1), a WAF, and an API-gateway product.

| Practice | Edge: NGINX | Service: ASP.NET Core | Reason for the shape | Test that proves it |
|---|---|---|---|---|
| Rate limit | `limit_req_zone` and `limit_req` per client address; refusal is 429 (`limit_req_status 429`) with a `Retry-After` header | built-in `Microsoft.AspNetCore.RateLimiting` middleware, one named policy per route group (moves, hints, reads, starts), limited per policy and not per client (all traffic arrives from the edge address; as built in `src/GameApi/GameRateLimits.cs`); 429 with `Retry-After` | edge drops floods cheaply; service limits each route by its own cost (a hint is dearer than a read) | loop of requests above the limit: first 429 seen, `Retry-After` present, GET shows stored state unchanged |
| Size limit | `client_max_body_size` gives 413 | Kestrel `MaxRequestBodySize` (global) and `[RequestSizeLimit]` on routes; 413 | a move or start body is a few bytes, so a small limit rejects junk early; the service limit may be a little larger than the edge's so the edge answers first | send an oversized body at the edge and directly at the service port-forward; 413 each time; GET unchanged |
| Request id | `$request_id` set as `X-Request-Id` on the upstream request and added to the response; a client value is replaced | middleware accepts an incoming `X-Request-Id` that passes a length and character check, otherwise creates one; puts it in the logging scope, passes it on to downstream calls (hint client) and returns it in the response header and error body | one id from browser to Grafana; replacing at the edge stops spoofing; accepting it at the service keeps the id when the edge is present and works without it | response header equals error body `requestId` equals the log line; a request with no id gets one; a request with an unsafe id gets a fresh one |
| Rejection leaves state unchanged | n/a (never reaches the API) | limiter and size check run before the rules and storage code | acceptance 2: no write for any rejection | stored state read by an independent GET before and after each 429 and 413 |

Where each shows in Loki and Grafana (criterion 5):
- Service 429 and 413: the service logs a structured line (level warning, event name, status, route, `requestId`, `LAB_SESSION`)
  that Grafana finds with the dashboard filter on the id (`/d/cd-requests`, from the deploy README).
- Edge 429 and 413: NGINX writes JSON lines with `$request_id` and the Fluent Bit sidecar pushes them to Loki (ADR 0009), so the same id filter
  finds the edge line and any service line. The earlier limitation "edge rejections are not in Grafana" is **resolved by design** (ADR 0009 accepted 2026-11-28);
  it is proven once the sidecar runs on the Mac. Until then the proof is `kubectl logs` of the NGINX pod plus the response header.
- Each limit hit is a countable log event, so a Grafana query by event name shows rate-limit pressure.

Configuration keys and reasons: variable-description.md (planning notes, not in this repo), "Edge and service limits". Response shapes:
api-endpoints.md (planning notes, not in this repo), table A3. Failure modes and threats: sections 9 and 10.

## 18. Conflicts between the supplied package and the owner's plan (tenth pass, 2026-11-28)

Source: week5-package-facts.md (planning notes, not in this repo) "Conflicts with the owner's plan" (13 rows, same numbers). Each row is a design for the owner; the real choices are marked **Proposed** and have an ADR or a question. Nothing here edits supplied code in place: our copy in `Golden-Fleece-Quest-Services` is changed in small, listed, owned commits, each with a test that fails before and passes after (M4a).

| # | Conflict (severity) | Resolution | Status | How it is proved |
|---|---|---|---|---|
| 1 | Three C# services versus one process (CHANGE, large) | Split B stays (accepted). `game-api` = the supplied `Api` and `Rules` projects. `session-store` = a new project that takes `GameDb`, `SessionRow`, `SqliteStore`, `Migrations` and the `--migrate` command; `game-api` reaches it through a new `HttpSessionStoreClient` that implements the supplied `ISessionStore` (`S/Api/Contracts.cs:38-69`), so the interface and its callers are what change: `ISessionStore` gains methods and `Session` gains the board (owned change O7), so the routes change too, although the seven supplied paths, statuses and bodies do not (golden-fleece-quest-services.md 2.1, drift fixed 2026-11-28). The hint seam is the supplied `HintClient`. `RequestGate` (`S/Api/Plumbing.cs:22-32`) stays in `game-api` (one process, one replica); `session-store` keeps a single writer through `Recreate`. `X-Request-Id` is forwarded on the new hop as `HintClient` already does (`S/Api/HintClient.cs:22`). Order: boards per session first, in one process; the split second | split accepted; steps **Accepted** (ADR 0013, 2026-11-28) | the supplied HTTP runner passes against the split system; a move with `session-store` stopped returns a clear error and GET after restart is unchanged |
| 2 | Hint as its own pod; the hint server is Node and binds 127.0.0.1 (CHANGE) | **Accepted 2026-11-28 (ADR 0003 addendum E2):** the supplied Node hint server becomes the simulated external AI provider in `<prefix>-external`, behind the egress gateway; the new C# `hint` service is the authoritative adapter (validation, server-side state, fallback) and calls it through the gateway. Our copy of `server.mjs` reads an optional `LISTEN_HOST` (default `127.0.0.1`, set to `0.0.0.0` only in the Mac pod env; `S/hint-server/server.mjs:115`), owned change O19 (owner decision 2026-11-29, option A; backend step 11b), with a test that the default stays `127.0.0.1` and an invalid value is refused. SUPERSEDED by O19: the earlier plan that the copy binds `0.0.0.0` itself (and the proposed `HINT_HOST` / `COLLECTOR_HOST` names). `game-api` sets `HINT_URL` to the `hint` Service; `hint` gets a new `MODEL_URL` pointing at the gateway (name proposed). Probes: `/healthz` on the Node model (`server.mjs:91`), `/health` on the C# services. The C# `hint` computes the permitted directions with the C# rules, so the Node copy of the rules (`treasure-rules.mjs`) only drives the simulated model | **Accepted** | pod-to-pod request test; probes Ready in `kubectl get pods` |
| 3 | 7x7 board with random walls (CHANGE, large) | The rules are already data-driven. Work: (a) `BoardGenerator`, `BoardValidator` (BFS, shortest route) and `IRandomSource` in `game-api`, outside `Rules` (`S/Rules/Rules.csproj:2` forbids randomness there); (b) migration 2 adds nullable `BoardJson` and `Seed` columns (expand step, section 6), and a null `BoardJson` means the fixed `reference`; (c) routes load the session's stored board instead of `ReferenceBoard.Value` (`S/Api/Routes.cs:34,70,89-90`); (d) `POST /api/sessions` accepts the 7x7 `boardId` (value `TBD (owner)`) as well as `reference`; `GET /api/boards/{id}` for the new id: `TBD (backend deep dive)`; (e) the browser grid takes its CSS column count from `board.width` (`S/Api/wwwroot/styles.css:6` is fixed at 3); (f) keep `reference` working, because the supplied HTTP runner and F01 check assume it (`S/Tests/Program.cs:12-16`); (g) the hint server already receives the board in each request (`S/hint-server/server.mjs:108`) | decided (ADR 0008, 0010); migration steps **Accepted** (ADR 0013, 2026-11-28) | E/E/S/S on `reference` scores 10; property test over `SolvabilitySeedCount` seeds; restart returns the same walls; an old image reads the new database |
| 4 | NGINX edge (GAP) | NGINX serves the React build and proxies `/api`; the package's paths already start with `/api`, so no path rewrite. Only one thing serves the page: in the P5 image the API's `wwwroot` is empty (the supplied `UseDefaultFiles` and `UseStaticFiles`, `S/Api/Program.cs:62-63`, can stay). NGINX sets `X-Request-Id` from `$request_id` (32 hex characters, which passes the API check `^[A-Za-z0-9._-]{1,64}$`, `S/Api/Plumbing.cs:36,46-47`). Behind NGINX the API sees the NGINX pod address, not the player, and the package has no `X-Forwarded-*` handling, so the service rate limit is keyed per route, not per client (upgrade: `ForwardedHeaders` with a known proxy) | decided (ADR 0002); keying Proposed | one request through NGINX shows one id in the API log line |
| 5 | HTTPS (GAP, no code conflict) | TLS ends at NGINX (ADR 0005). The API stays plain HTTP in the cluster (`ASPNETCORE_URLS=http://0.0.0.0:8080`, `S/Containerfile:7`) | decided (ADR 0005) | browser lock icon; throwaway-pod NetworkPolicy test |
| 6 | Image Updater and GHCR versus `release.py` (CHANGE) | **`release.py` is the classroom baseline evidence route only.** Our route is GHCR, a digest, Image Updater, a reviewed PR and Argo (ADR 0001). In our repos we do **not** use `release.py sync`, its `git push --force` (`IR/release.py:341`), its `kubectl patch application` (`IR/release.py:343`), its `select` regex edit of the marker lines (`IR/release.py:229-232`), the marker comments in `deployment.yaml`, or `peer-change.py`. `release.py pipeline` (test, publish, build with an OCI revision label, `IR/release.py:131-212`) is a recipe model for our CI only. The supplied Containerfile has no build stage (it expects a host-side `dotnet publish`, `S/Containerfile:1-3`), so our CI uses a new multi-stage Containerfile. `X-Lab-Release` comes from an env var (Q47) | route decided; details **Accepted** (ADR 0013, 2026-11-28) | one release round trip (ADR 0001); the released image, not the source, runs the tests |
| 7 | hostPath versus PVC (CHANGE, small) | Replace `hostPath /var/lib/academy-w5/data` (`IR/gitops/apps/academy-w5/deployment.yaml:52-56`) with a 1Gi ReadWriteOnce PVC at `/data`; set `runAsNonRoot` and `fsGroup` so the non-root user can write the mount (the image `chown` of `/data`, `S/Containerfile:11-14`, is hidden by a mounted volume); keep one replica and `Recreate` (`deployment.yaml:12-14`); the `migrate` initContainer moves to `session-store`. `fsGroup` value: `TBD (blocked: read $APP_UID from the pinned aspnet image, needs network)` | decided in shape; value blocked | restart test: same session after a pod restart; storage never pruned |
| 8 | Egress gateway and external model (GAP) | Same decision as conflict 2: the Node server is the simulated external provider, the C# `hint` calls it through the NGINX egress gateway (ADR 0003). One open point, Q44: the Node server races its own 400 ms deadline and answers with its own fallback (`S/hint-server/server.mjs:69,73-76`), so in `timeout` mode it never hangs and the gateway would not see a 504 | **Accepted** (ADR 0003 addendum E2); Q44 decided 2026-11-28 (gateway timeout about 300 ms plus an owned validation-mode patch) | ADR 0003 demos 1 to 3 |
| 9 | Telemetry and log shipping (CHANGE) | Package logging is JSON on stdout (`S/Api/Program.cs:14-20`), fine for `kubectl logs`. The supplied span path is API, JSON POST, Python collector, Loki (`S/Api/Telemetry.cs:14,69`; `IR/collector/collector.py:79-84`); it is not OTLP, the collector has no container recipe and binds `127.0.0.1` (`collector.py:94`). Proposed: a small Containerfile for the collector (owned bind-address change, base image pinned by digest, standard library only), a Deployment in `prefix-observability`, `COLLECTOR_URL` on `game-api`, `--loki` set to the Loki Service. Grafana's datasource URL `http://localhost:3100` (`IR/grafana/provisioning/datasources/loki.yaml:8`) becomes the Loki Service DNS name; the dashboard (uid `academy-w5-hints`, titled "Hint" but querying action spans, `hint-request-evidence.json:3,45`) is copied with that one change. Labels: the collector uses `job` and `session` (`collector.py:74`); ADR 0009's NGINX lines use `session` only; both are low-cardinality and the dashboard filters on the request id in the line. Limit: only `game-api` actions produce spans; `session-store` and `hint` lines stay in `kubectl logs` (Q45) | **Accepted** (ADR 0013, Q45, 2026-11-28) | the `SAVE_FAILED` id found in Grafana (criterion 5) |
| 10 | No arm64 (GAP) | Our CI runs `docker buildx build --platform linux/amd64,linux/arm64` for every image, and the deploy-repo CI checks the digest has both platforms (ADR 0001 addendum). Base images are pinned by digest (the manifest-list digest). Whether `aspnet:10.0.2` and `node:22.23.2-alpine` publish arm64 is not stated in the package: `TBD (blocked: network, check the manifests)`; scans `pending scan (needs network)`. Skipped: an arm-only build (two pipelines to explain) | decided (ADR 0001 addendum); verification blocked | `docker buildx imagetools inspect` shows both platforms; the Mac pulls and runs it |
| 11 | React frontend versus the Playwright checker tied to element ids (CHANGE) | **Keep the supplied ids and attributes on the matching React elements**, so the supplied checker passes: `#new-game`, `#session-id`, `#load-session`, `#board` (with `role="grid"`), `.cell`, four buttons with `data-direction` north, west, east, south, `#hint`, `#hint-result`, `#fail-next`, `[data-field]` for `position`, `movesRemaining`, `score`, `collected`, `status`, `#busy`, `#error` (`S/Api/wwwroot/index.html:6,15-18,21-40`; `IR/browser/rehearse.mjs:20-23,31-56`). The checker plays `reference`; the React UI honours `?boardId=reference` (Q46). The checker lives with the frontend (`Golden-Fleece-Quest-Web`). It needs `npm ci` and a Chromium download (network); Playwright is pinned at 1.61.0 (`IR/browser/package.json:8`), scan pending | **Accepted** (Q46, 2026-11-28) | `node rehearse.mjs <url> success` prints `PASS browser checks` (not yet run by anyone) |
| 12 | No vulnerable packages, proven by a scan (GAP) | Pins exist but no scan and no lock file. Add `packages.lock.json` per project (Week 4 E14), Dependabot, and a CI gate: `dotnet list package --vulnerable --include-transitive`, `npm audit --omit=dev`, Trivy or Grype on each image, failing on high or critical. Every result stays `pending scan (needs network: Mac or CI)` until run | decided (project rule) | scan output in the evidence index |
| 13 | Rate and size limits (GAP) | Two layers (section 17.4): NGINX and the ASP.NET Core rate limiter (framework, no package). In `game-api` the limiter runs right after `UseLabHeaders`, so a 429 carries `X-Request-Id`, and before `UseRequestGate`, so a flood cannot queue behind the one-at-a-time gate (`S/Api/Program.cs:30,33,60-66`; `S/Api/Plumbing.cs:83-89`). Numbers `TBD (blocked: k6 on the Mac)` | shape decided; numbers blocked | 429 and 413 at each layer, GET unchanged |

**Also noted in the package (for the owner, not conflicts):** `run.py` says the .NET "course pin 10.0.401" but `global.json` is `10.0.100` with `latestFeature` (`IR/run.py:345`; `S/global.json:1`): our CI follows `global.json`. The hint server keeps its own JavaScript copy of the rules (`S/hint-server/treasure-rules.mjs:1-62`). `run.py test` builds `Rules.Tests` but does not run it (`IR/run.py:51,84-96`).
