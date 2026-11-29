# ADR 0014: Dev and test only tooling for `Golden-Fleece-Quest-Services`

- Status: **Accepted** (owner, 2026-11-28; services plan Q3)
- Date: 2026-11-28
- Relates to: ADR 0015 (mutation-testing tool, also dev-only), ADR 0006 (runtime packages), ADR 0013 D1 (migrations), golden-fleece-quest-services.md (planning notes, not in this repo) sections 1.5 and 4

## Context
The backend plan needs three things that are not in the supplied package and are not runtime dependencies:
1. **Author EF Core migrations M2 to M4 correctly.** A migration has three parts (the migration, its designer file, the model snapshot). EF Core refuses to migrate when the snapshot does not match the model, and the supplied snapshot names its entity `Academy.Api.SessionRow` (`source/Api/Migrations/20261010222958_InitialSessions.Designer.cs:22`). The supplied package has a design-time factory (`source/Api/GameDb.cs:37-41`) but no tool reference.
2. **Start each service inside a test** (`WebApplicationFactory`) so integration tests hit real routes, real middleware and a real SQLite file, as the supplied runner does (`source/Tests/Tests.csproj:2-3`).
3. Rule: no new dependency without an ADR, and none that is vulnerable (project rule).

## Options
1. **`dotnet-ef` local tool, `Microsoft.EntityFrameworkCore.Design` (PrivateAssets=all) and `Microsoft.AspNetCore.Mvc.Testing`, all dev or test only (recommended).** Microsoft-maintained, version-matched to EF Core 10.0.12 and the SDK. Nothing ships in an image.
2. **Hand-written migrations, hand-built test hosts.** No new package, but the snapshot is written by hand (a mismatch breaks migration) and every test builds its own host, which is more code to explain.
3. **A third-party test host or in-memory database provider.** More packages, and an in-memory provider hides SQLite behaviour the tests exist to prove. Rejected.

## Trade-offs
Option 1 adds three dev-time dependencies and one tool to pin and scan, but removes the riskiest hand-written code. The tool is not part of `dotnet list package --vulnerable`, so its scan is a separate line in the evidence index.

## Decision
Accepted by the owner on 2026-11-28: option 1.

## Consequences
- Each is pinned to an exact version in `Directory.Packages.props` and `.config/dotnet-tools.json`. Versions: `TBD (blocked: network)`. Scans: `pending scan (needs network: Mac or CI)`.
- `Microsoft.EntityFrameworkCore.Design` is `PrivateAssets=all`, so it never reaches a published image; a CI step asserts the published folder does not contain it.
- Dependabot watches the NuGet packages; the tool version is checked by hand at each release.
- Cost to reverse: low (switch to option 2 by writing the migration classes and the snapshot by hand).
- If the owner rejects option 1, step 5, 9 and 10 of the build order change to hand-written migrations with `Model_matches_snapshot` as the guard, and tests build their hosts by hand.
