# ADR 0007: Move safety: session version (ETag) and idempotency key

- Status: Accepted (owner, 2026-11-28: option 4, both; the idempotency key is now IN scope, not a stretch)
- Date: 2026-11-28 (drafted and revised against the real package; accepted the same day)

## Context
A double-click or a retried request can send the same move twice. East then East is legal, so the rules alone cannot tell
a double-submit from a real second move. The rules core already rejects an action after completion with `GAME_COMPLETE`; this ADR adds protection
for stale and repeated requests.

**Facts from the package** (`week5-package-facts.md`):
- Every `/api/*` request already runs one at a time through a global `SemaphoreSlim(1,1)` (`source/Api/Plumbing.cs:22-32,83-89`), so
  two moves never interleave **inside one `game-api` process** ("not a multi-instance database concurrency solution", `Plumbing.cs:18-21`).
  What remains is the **stale or repeated request** (a second East after the first completed is a valid, separate move).
- The table `Sessions` has only `SessionId`, `BoardId`, `StateJson`; no version column (`source/Api/Migrations/20261010222958_InitialSessions.cs:13-24`).
  One transaction per write (`source/Api/SqliteStore.cs:20-36`). The schema is not to be changed casually (`source/Api/GameDb.cs:17-18`), so changes go through new migrations.
- Error body is `{ code, message, requestId }` (`source/Api/Contracts.cs:17-18`); the browser reads those names. Codes in use: `INVALID_REQUEST`, `NOT_FOUND`, `ILLEGAL_ACTION`, `GAME_COMPLETE`, `SAVE_FAILED`, `HINT_UNAVAILABLE`, `INTERNAL_ERROR`. New codes are additions, not renames. The supplied checker's handling of an unknown code or header: `TBD (blocked: source/Tests/Program.cs not yet read)`.
- With split B, `session-store` is the single writer (`Recreate`), so it is the one place that sees the truth.

## Options (all considered)
1. Nothing extra. Double-submit stays possible.
2. Session version as an ETag only (stops stale and repeated moves; a retry after a lost response gets 412, not the original answer).
3. Idempotency-Key only (exact replay; no stale-state protection).
4. **Both 2 and 3. Chosen by the owner.**

## Decision (ACCEPTED: option 4)

### Core: version and ETag
- A new integer column `Version`, added by an **expand** migration: `INTEGER NOT NULL DEFAULT 0`, so an older image still reads and writes rows (rollback works, ADR 0001 M3). Rises by one on each accepted move.
- State responses (session GET, start, action success) carry an `ETag` header holding the version (exact format `TBD (backend deep dive)`). It is a header, not a body field, so the body contract is unchanged.
- `If-Match` is optional. If present and different from the stored version: **412** with code `STALE_VERSION` in the supplied `{ code, message, requestId }` body, and **nothing is changed**. Absent: the supplied behaviour.
- `session-store` checks inside its existing transaction (concurrency token; catches the specific `DbUpdateConcurrencyException`, not `catch (Exception)`; week4-coding-standards.md C12). Named constant for the code (E3).

### Now in scope: Idempotency-Key on the action route
- Request header `Idempotency-Key` on `POST /api/sessions/{id}/actions`. Optional for clients, so the supplied checker is unaffected. The React UI sends **one new key per click** (and reuses it only for a retry of the same click).
- `session-store` (the single writer) keeps a table, created by **its own expand migration** (a new table, so old images ignore it), with: the key, the session id, a hash of the request body, the response status and the response body, and the time it was created. (Column names and the hash function: `TBD (backend deep dive)`.)
- Same key and same body: the stored response is **replayed** (same status and body, and a header such as `Idempotency-Replayed: true` is proposed, `TBD`); no second move, no second write.
- Same key and a **different** body (or a different session): **422** with code `IDEMPOTENCY_KEY_REUSED` (name proposed; owner may rename), nothing changed.
- Retention: `IdempotencyKeyRetention` = **24 hours** (proposed value, a named constant with a comment: long enough to cover any realistic retry or double-click and a browser left open overnight; short so the table stays tiny on the 1Gi volume). **Cleanup on write, no background job:** each time a new key is stored, rows older than the retention are deleted in the same transaction. An expired key behaves like a new key.
- The same key is also what makes a **retry after a timeout safe** in the `game-api` to `session-store` call (ADR 0006): a retried write with the same key replays instead of moving twice.
- The key is validated: length cap and safe characters (named constants), so it cannot pollute logs or storage (see the log-injection row in section 10).

Skipped, in one line each: a distributed lock (one replica, one writer); a background cleanup job (cleanup on write is enough); storing keys in memory (lost on restart, breaks the replay promise); making the header mandatory (breaks the supplied checker).

## Trade-offs
- Cost: one column, one table, one hash, two migrations and a retention rule. Value: the owner can show optimistic concurrency and exact replay, the two standard answers to "what if the user clicks twice".
- ETag and Idempotency-Key overlap on purpose: the ETag answers "your view is out of date", the key answers "I already did this".
- The supplied browser sends neither header (`source/Api/wwwroot/client.js:7-26`), which is why both stay optional.
- Memory and CPU: negligible (one small table in the existing SQLite file; a hash per request).

## Consequences
- **Tests, RED then GREEN, output kept:**
  - double-click with the same key gives **one move**, and the replayed response is byte-identical;
  - same `If-Match` sent twice gives one move and one 412 `STALE_VERSION`;
  - a reused key with a different body gives 422 `IDEMPOTENCY_KEY_REUSED`;
  - expiry: a key older than the retention is treated as new, and the old row is removed on the next write;
  - **after every rejection** (412, 422) an independent GET shows the stored state unchanged;
  - an old image still reads a migrated database (expand safety).
- A rejected request never writes (criterion 2). The idempotency record is written only together with an accepted move, in the same transaction.
- Risk (low): key guessing or replay. Keys are scoped to a session id and a body hash, there is no authentication in this product (out of scope), and anyone who can call the API can already move. The replay returns only what that caller already received. Recorded in section 10.
- No new package. Scan: nothing beyond the existing gate.

## Addendum 2026-11-28: small items decided by the owner (the Accepted decision above is not rewritten)
The owner accepted the recommendations of services plan Q8 on 2026-11-28:
- The error code for a reused key with another body or another session stays **`IDEMPOTENCY_KEY_REUSED`** (422).
- A replayed response carries the header **`Idempotent-Replayed: true`** (a widely used convention, not a standard).
- Key retention stays **24 hours**; an older key behaves like a new key and its row is deleted on the next write.
Details and tests: [golden-fleece-quest-services.md](../golden-fleece-quest-services.md) sections 3.2, 3.3, 4 (M4) and step 10.
