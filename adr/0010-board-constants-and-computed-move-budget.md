# ADR 0010: Board constants, random treasures and a computed move budget

- Status: **Accepted** (owner, 2026-11-28). The owner delegated the values to the architect on 2026-11-28 and then decided them; they are recorded here as decisions.
- Date: 2026-11-28
- Relation to ADR 0008: ADR 0008 is Accepted and is not edited. This ADR settles the four open choices that ADR 0008 left open (treasures, wall density, move budget, seed in the API) and replaces its proposed name `MaximumWallPlacementAttempts` and its value 50 with `MaximumGenerationAttempts` = 100. Where the two disagree, this ADR wins. Everything else in ADR 0008 stands.

## Context
ADR 0008 chose a 7x7 board with random walls and a BFS reachability check. It left the treasures, the wall count, the move budget and the seed open. Two problems follow from random treasures and a fixed budget: a fixed budget may be too small for a far-apart layout (unfair), and BFS alone proves only that every cell can be reached, not that the board can be won in the budget. The owner wants every board to be provably winnable.

## Options
1. **Fixed treasures, fixed move budget** (ADR 0008's recommendation). Simplest; the budget does not depend on the layout. Weak replay value and a known limit: reachability only.
2. **Random treasures, fixed move budget.** More variety, but some boards are unfair or unwinnable in the budget.
3. **Random treasures, budget computed per board (chosen).** Fair by construction; needs a shortest-route calculation (a few BFS runs and 6 orderings).
4. **Fully random start and exit too.** Largest test surface; hardest to explain live. Skipped.

## Trade-offs
- Option 3 adds a pure calculation (BFS distances plus a loop over the 3! = 6 treasure orders) and its tests. All plain C#, no dependency, explainable line by line.
- A computed budget makes the "winnable" claim provable, which closes the limit in ADR 0008 ("with a fixed budget the BFS proves reachability only").
- The seed is stored and logged, not returned: a bug can still be reproduced from the log, and the browser cannot learn or replay the layout. Cost: reproducing needs access to the log (Loki or `kubectl logs`).

## Decision
The values below are constants, the same for every new or reset session on the 7x7 board.

| Constant | Value | Reason (short; full text in variable-description.md) |
|---|---|---|
| start | (0,0), fixed | same for every game, so the player and the tests know where play begins |
| exit | (6,6), fixed | the farthest corner from the start, so a route is always long |
| `TreasureCount` | 3, random cells | enough to need a planned route (6 orders), small enough for a brute-force check |
| treasure value | 10 each | the supplied treasure is worth 10; a full 7x7 game scores 30 |
| `WallCount` | 10, random cells | a fixed count (about 20% of 49 cells), so the difficulty is constant and does not drift with a density formula |
| overlaps | none; nothing on the start or the exit | each cell holds at most one thing, so the rules never have to pick between a wall and a treasure |
| `MaximumGenerationAttempts` | 100 | each attempt is a 49-cell BFS, so 100 is cheap; the cap stops an endless loop; failure is very unlikely at 10 walls, so the fallback is a rare safety net |
| `ExtraMovesAllowed` | 10 | slack on top of the shortest route so a human who wanders a little can still win |

Rules:
- **Placement.** The generator picks `TreasureCount` treasure cells and `WallCount` wall cells at random from the 47 cells that are neither start nor exit, with no overlap. Randomness stays in the `BoardGenerator` and the seeded random source (ADR 0008); the rules core stays pure.
- **Check each attempt.** A BFS from the start must reach every treasure and the exit. If it fails, the layout is discarded and a new one is tried, up to `MaximumGenerationAttempts`. If all fail, the known-good fallback layout is used and a warning is logged (ADR 0008). The fallback is a file with its own treasures, walls and budget, validated at startup by the same validator.
- **Move budget (core, no longer a stretch).** The budget is computed per board: the shortest route that starts at the start, visits all 3 treasures in the best of the 6 orders (using BFS distances between the points), and ends at the exit, plus `ExtraMovesAllowed`. Five BFS runs (start and 3 treasures as sources) give every distance needed. The budget is stored with the session. `reference` keeps its supplied budget of 6.
- **Seed.** Stored with the session. Logged once at board creation with `requestId` and `sessionId`. **Not** returned by the API.
- **Assumption (owner to confirm, Q23).** On the 7x7 board the game is complete when the player stands on the exit with all 3 treasures collected (score 30). The budget formula assumes this. If the owner wants completion with fewer treasures, the budget is still sufficient, but the rules text changes.

## Consequences
- **Validator gains a rule:** the stored budget is at least the shortest route (so the board is winnable). Startup checks it on the fallback; every generated board is checked before it is stored.
- **Tests (RED then GREEN):** (1) seeded generation is reproducible; (2) the property test over N seeds (N a named constant, `SolvabilitySeedCount`, value owner-confirmed) asserts for every board: the counts are right (3 treasures, 10 walls), nothing overlaps, nothing is on the start or exit, BFS reaches everything, `budget >= shortest route`, and `budget == shortest route + ExtraMovesAllowed`; (3) a winnability check for each board: replay the best route through the real rules core (`decide`) and assert the game completes with score 30 inside the budget; (4) a known small board with a hand-computed shortest route; (5) a failing random source proves the fallback and its warning; (6) the seed appears in the creation log line with requestId and sessionId, and never in an API response.
- **Stored per session:** `boardId`, `walls`, `treasures`, the move budget and the seed. Because treasures are now random, they must be stored, not read from the template. Only size, start and exit come from the template. This narrows the template-edit limit in ADR 0008 to size, start and exit. A migration adds the new columns; old rows are `reference` sessions.
- **API:** Start and Get return `walls`, `treasures` and `movesRemaining` (initially the budget), and no seed (api-endpoints.md).
- **Closed:** the open choices 1 to 4 of ADR 0008; the old limit "BFS proves reachability only".
- **Limit (shortcut):** the best-route search is a brute-force loop over treasure orders. It is fine for 3 treasures (6 orders). Upgrade if the treasure count grows past about 8 (40320 orders), for example with dynamic programming.
- **Seed in logs:** Loki is unauthenticated (ARCHITECTURE.md section 10). A seed reveals one session's layout only and is not personal data; accepted.
- No new dependency. Scan: nothing beyond the existing gate.

## Addendum 2026-11-28: owner confirmation
The owner confirmed on 2026-11-28: the game completes on the exit with all 3 treasures (score 30), and `SolvabilitySeedCount` = 1000. The "Assumption (owner to confirm, Q23)" bullet above is therefore settled; the decision itself is unchanged.

## Addendum 2026-11-28 (second): BFS count corrected (the decision is unchanged)
The Decision text says "Five BFS runs (start and 3 treasures as sources)". That lists **four** sources: the start and the three treasures. Four BFS runs give every distance the route calculation needs. The fifth BFS in the per-attempt flow is the generator's reachability check, a separate step. The route and budget calculation therefore needs **four** BFS runs plus the 6 treasure orders.
