# ADR 0015: Mutation testing with Stryker.NET on the pure-logic projects

- Status: **Accepted** (owner, 2026-11-28)
- Date: 2026-11-28
- Relates to: ADR 0014 (dev-only tooling), ADR 0008 and 0010 (boards), [golden-fleece-quest-services.md](../golden-fleece-quest-services.md) sections 6, 8 and step 20, ARCHITECTURE.md section 17

## Context
The backend is the showcase, and the owner must explain every test live. A passing test suite proves the tests agree with the code, not that they would notice wrong code. **Mutation testing** changes the code on purpose (for example `<` becomes `<=`, or `+ 10` becomes `+ 11`) and re-runs the tests. A change that no test notices is a **survived mutant**, which points at a missing or weak test. It is the strongest honest answer to "do your tests actually test anything". It fits the facilitator standards "RED then GREEN" and "pure rules", and it checks the plan's property test (1,000 seeds).

## Options
1. **Stryker.NET as a pinned dotnet local tool, on the pure-logic projects only (chosen).** Maintained by the Stryker team. It runs on a test project, writes an HTML and JSON report, and can fail the run under a `break` score. A dev and CI tool: never in an image, never a project reference.
2. **No mutation testing, a line-coverage gate instead.** Cheap, but coverage only shows that a line ran, not that a test would fail if the line were wrong. A coverage gate stays optional and would need its own ADR.
3. **Hand-made mutations** (edit, run, revert, by hand). No tool, but slow, error-prone, not repeatable and not in CI.
4. **Stryker on everything, including HTTP routes and EF code.** Mostly noise (framework wiring, generated migrations) and slow on CI minutes. Rejected.

## Trade-offs
Option 1 adds one dev tool to pin and scan, and a run that can take minutes (each mutant re-runs tests). Scoping keeps it small: the pure projects have fast in-memory tests, so a run should be short (`TBD (measure at step 20)`). The score is a signal, not a goal: equivalent mutants (a change that cannot alter behaviour) exist, so 100% is neither expected nor wanted.

## Decision
Option 1.

**Scope (mutated):**
- `src/Rules` (supplied, unchanged: mutated, never edited).
- `src/Boards/*` (grid, validator, shortest route, budget; the pure-logic project since step 6b, owner 2026-11-29) and `src/GameApi/Boards/*` (generator, fallback loader).
- The move-safety logic once it is plain pure code: the `If-Match` parser, the `Idempotency-Key` and request-id pattern checks, the canonical body text and hash, the key-expiry comparison. Where they live is decided in steps 9 and 10; they must be separate pure classes so they can be mutated.
- The `hint` advisor (permitted directions, answer validation, fallback choice).

**Out of scope:** HTTP routes and middleware, EF mappings and `Migrations/**`, `HttpSessionStoreClient`, the resilience pipelines, `Program.cs`, `model/` and `collector/`. Integration and composed tests prove those, not mutation. The exact `mutate` globs live in `stryker-config.json`.

**Threshold (proposal, marked "to tune after the first run"):** `break` = **70** percent. The run fails below it. Reason: a first run on well-tested pure code with property tests should land well above 70, while 70 still fails a suite with real holes and tolerates equivalent mutants. Report colours: `high` 90, `low` 80 (display only). After the first run the owner may change the number; the new value and its reason are written in step 20 of the services plan and in `variable-description.md`.

**Survived mutants:** each is either killed by a new test (the survivor is the RED evidence, the new test is the GREEN) or logged in `evidence/mutation-survivors.md` with a one-line reason (an equivalent mutant, or covered by a composed test). No survivor is hidden by excluding code or by lowering the number without a recorded reason.

**Where it runs:** locally in WSL (`dotnet stryker` from the test project folder), and in CI as its own workflow `mutation.yml` on **pull requests that touch the in-scope paths** (a `paths` filter), because that is when a weak test appears. **Trade-off:** a PR run adds minutes to those PRs. If the first full run takes more than 10 minutes (proposed limit, `TBD (measure)`), it moves to a **nightly schedule plus manual dispatch**, and the PR checks stay on the fast gates; the cost is that a weak test is found a day later. The report is uploaded as an artifact even on failure.

## Consequences
- **Tool and pin:** `.config/dotnet-tools.json` lists `dotnet-stryker` at an exact version. Version: `TBD (blocked: network)`. Support for .NET 10 and the pinned SDK 10.0.115: `TBD (blocked: network)`. Scan: `pending scan (needs network: Mac or CI)`. A local tool is not covered by `dotnet list package --vulnerable`, so its scan is a separate line in the evidence index (as for `dotnet-ef`, ADR 0014). It is never copied into an image; a CI step asserts the published folders do not contain it. Dependabot may not watch the tool manifest, so the version is checked by hand at each release.
- **RED then GREEN (step 20):** the first Stryker report is the RED baseline (`evidence/step-20-red.txt` plus the report); the run that meets the threshold is GREEN (`step-20-green.txt`). If the first run already meets 70, that is said honestly: it is a guard, and the owner may raise the number.
- Stryker mutates a copy, so the code in the repo stays as written for the walkthrough.
- A coverage gate stays optional; adding one needs its own ADR.
- Stretch, not planned: incremental per-PR runs (`--since`; check the flag against the pinned version) if the full run is too slow.
- Cost to reverse: low (delete the tool entry, the config and the workflow; no code depends on it).

## Addendum 2026-11-28
The owner confirmed the Stryker `break` threshold of 70%. It is no longer proposed. The decision above is unchanged.
