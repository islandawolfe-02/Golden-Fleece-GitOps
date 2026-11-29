# ADR 0008: Enhanced treasure-hunt boards (7x7, random walls on every New game, `reference` stays fixed)

- Status: **Accepted** (owner, 2026-11-28), with the amendments in "Decision". Rewritten from the Proposed draft on the day it was accepted; from now on it is not edited, only superseded.
- Date: 2026-11-28 (proposed and accepted the same day)

## Context
The owner chose the treasure hunt and wants a larger grid so it reads as an engineered enhancement. The supplied package has
one 3x3 `reference` board (start (0,0), exit reached by East/East/South/South, treasure worth 10, 6 moves) and its checker
tests assume it. Acceptance 1 still needs E/E/S/S to win with score 10 on `reference`. Whether the supplied rules code accepts
other sizes is `TBD (blocked: Week 5 package)`. The facilitator allows 7x7 (owner-reported on 2026-11-28; not file evidence, so the
facilitator's answer should be kept as evidence). The owner's README says changing fixtures alone does not make another game work,
so the rules may need a matching change; board-specific facts: verify against the Week 5 package.

## Options
1. **Keep only the 3x3 board.** Smallest, no risk to the checker. No enhancement story.
2. **Fixed larger board as data.** One hand-written 7x7 JSON. Easy to test; every New game is the same board, so hints and replay value are weak.
3. **7x7 with random walls on every New game or reset, `reference` fixed (chosen).** Needs randomness, which the pure core forbids, so the randomness is moved out into an adapter-side service (see Decision). Needs a solvability check, because random walls can seal the exit.
4. **Fully random maze (start, exit and treasures random too).** Largest test surface and hardest to explain live. Skipped for now (open choice 1).

Size options considered earlier (5x5, 8x8) are dropped: 7x7 is chosen by the owner.

## Trade-offs
- Option 3 adds a generator, a BFS check and property tests, but each is plain code, and the pure core stays small and deterministic.
- Random walls make hints genuinely useful (the player cannot memorise the board) and show backend engineering: purity boundary, a validator, a bounded retry loop, persistence of a generated value.
- Cost: a board is no longer fixed data, so reproducing a bug needs the stored seed and walls. That is why both are stored.
- Server stays authoritative: the board lives on the server and the browser only draws what it receives.

## Decision
**Accepted by the owner on 2026-11-28: option 3.**
- The board is **7x7**. Walls are placed randomly on **every New game or reset**. The `reference` 3x3 board stays selectable (`{"boardId":"reference"}`) and fixed, byte for byte as supplied.
- **Where randomness lives.** In a `BoardGenerator` application service (not in the rules core). It receives a random source through its constructor: a seeded `System.Random`, wrapped in a tiny interface (one method, for example "next whole number below a limit") so a test can pass a fixed or a failing source. The seed itself comes from an injected seed source at New game; tests pass a fixed seed. The rules core (`decide(board, state, action)`) and the board validator stay pure and deterministic: no clock, no I/O, no randomness, no input mutation.
- **Solvability guarantee.** After placing walls, a breadth-first search (BFS) over open cells starts at the start cell and must reach every treasure and the exit. If it fails, the generator discards the walls and tries again, up to `MaximumWallPlacementAttempts` (a named constant with a comment; proposed value 50, owner confirms; each attempt is a 49-cell BFS, so the cost is negligible).
- **When all attempts fail: fall back to a known-good layout** (chosen over returning an error). Reason: failure is practically impossible at a sensible wall density, so the fallback is a rare safety net and New game never fails for the player; the fallback board is a fixed 7x7 file that passes the same validator at startup (an invalid one stops startup, fail fast), and the event is logged as a warning with the seed so it is visible, not hidden. Returned-error alternative: honest, but a visible failure on a rare event and a new error code to test and explain. If the owner prefers the error, the only change is one branch in the generator and one error code (status and code `TBD`).
- **Persistence (acceptance 3).** The session row stores `boardId`, the generated **walls** and the **seed**. Reload and restart read the stored walls; the board is **never regenerated on load**. New game means a new session with a new layout. For `reference` the fixed walls are also stored, so the load path is the same for every board.
- **Hints** read the stored board and state from the server (server-authoritative; the browser sends no board). A hint never writes state.
- Board validation (the BFS check is one rule among these) runs at startup on the fallback and `reference` files, and on every generated board before it is stored.

## Open choices (listed, not decided; owner picks)
1. **Treasures, start and exit: fixed or also random?** Recommendation: fixed for now (the template file gives size, start, exit, treasures; only the walls are random). Fixed keeps the budget, the scoring and the tests simple. Skipped: random treasures.
2. **Wall density** as a named constant `WallDensity` with a reason (too few walls: trivial path; too many: many retries and the fallback). Proposed starting point: about one in five of the cells that are not start, exit or a treasure. `TBD (owner decision)`; to be justified by the property test (how many attempts are typically needed).
3. **Move budget.** Core: a fixed budget per template, chosen generous by the owner, and the startup validator checks it against the template. **Shortcut with a limit:** with a fixed budget, the BFS proves reachability only, not that the board is winnable inside the budget. **Stretch:** compute the shortest route to all treasures and the exit (BFS distances plus a permutation check over the treasures, cheap while there are few) and set budget = shortest route plus slack, so every generated board is provably winnable in budget. Upgrade when the budget is tightened.
4. Whether the seed is returned in the API response (useful for debugging, harmless) or kept server-side only. `TBD (owner decision)`.

## Consequences
- **Board validation rules (backend showcase, each with a RED then GREEN fixture):** size positive; start and exit inside the grid; start not a wall; every treasure inside the grid and not on a wall; exit not a wall; exit and every treasure reachable from the start (BFS); wall count does not exceed the allowed maximum (`TBD`); unique `boardId`. With the stretch: the budget is at least the shortest route.
- **Tests:** (1) seeded generation is reproducible (same seed, same walls; pin the .NET version, because `System.Random` with a seed is documented as stable only within one implementation); (2) a property-style test generates walls for N seeds (N a named constant, for example a few hundred, `TBD`) and asserts every board is solvable; (3) a failing and a passing fixture for each validator rule; (4) a random source that always produces sealed boards proves the fallback and its warning log; (5) persistence: start, reopen the database (or restart the host), GET returns the same walls, and the generator is never called on load; (6) two New games with different seeds give two sessions with different walls and ids.
- A `reference` start returns `reference` exactly; acceptance 1 and the supplied checks run on it. Acceptance 2 (wall, completed, malformed) is also tested on a generated board using a fixed seed.
- Unknown `boardId` at start: client error, nothing stored (status and code `TBD (blocked: Week 5 package)`).
- Session state gains `boardId`, `walls` and `seed` (stored as columns or a JSON text column, `TBD (backend deep dive)`); adding them is an explicit migration. Rows written before the migration are `reference` sessions.
- Limit: only the walls are stored; start, exit and treasures come from the template file named by `boardId`. A new image with an edited template file would change the board of a live session. Upgrade: store the whole resolved board in the row.
- Rules core stays pure; the board template is an input value; the loader and the generator are not in the core.
- API: start takes `boardId`; the response includes the walls (api-endpoints.md). Frontend: grid size and walls come from the response, never constants; render cost on 7x7 is a frontend deep-dive item.
- No new dependency (`System.Random`, JSON and BFS are all in the .NET framework). Scan: nothing new beyond the existing gate.
- Risk: if the supplied rules or checker are hard-wired to 3x3, 7x7 needs a facilitator-approved change; ask the facilitator for the written answer (Q11, Q18).

## Addendum 2026-11-28: the Week 5 package facts (the Accepted decision above is not rewritten)
The two `TBD (blocked: Week 5 package)` notes in this ADR are resolved from the package (`week5-package-facts.md`):
- **Do the supplied rules accept other board sizes? Yes.** The rules library reads `Width`, `Height`, walls, treasures, exit and `InitialMoves` from the `Board` it is given (`source/Rules/Rules.cs:18-19,32-33,39,51`). The API, the stored row and the browser do not: one constant 3x3 `ReferenceBoard` (`source/Api/Contracts.cs:21-35`), a row with only `BoardId` and `StateJson` (`source/Api/GameDb.cs:9-14`), and CSS fixed at 3 columns (`source/Api/wwwroot/styles.css:6`). The package has no generator, seed or BFS.
- **Unknown `boardId` at start:** the package returns **404 `NOT_FOUND`** (`source/Api/Routes.cs:31`), body `{ code, message, requestId }`.
- The work to support the 7x7 board, in order, is in ARCHITECTURE.md section 18 (conflict 3) and ADR 0013 D1 (Proposed): store the board with the session by an expand-step migration, load it per session, generate it outside `Rules`, size the grid from `board.width`.
