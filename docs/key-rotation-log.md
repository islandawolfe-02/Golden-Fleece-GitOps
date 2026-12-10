# Deploy key rotation log

The owner records credential lifecycle events on the Mac. Dates, scope and outcomes belong here; private material does not. The current credential is Image Updater's repository-limited write key. A future private-repository read credential has a separate scope and lifecycle.

Rotate at the project's 90-day interval or immediately after suspected exposure. The first-creation row below is a recorded event, not a completed rotation rehearsal.

## Rotate the updater write key

1. Create a replacement key locally and add only its public half as a write deploy key on this repository. The unattended controller's private key must be usable without an interactive passphrase prompt.
2. The owner updates `image-updater-deploy-key` in `argocd` by hand, preserving the `sshPrivateKey` field, `insecure=false` and verified GitHub host keys. Never print or commit its contents.
3. Verify controller authentication and a controlled write to the permitted proposal branch. Confirm the new credential works before revoking the old deploy key during a routine rotation.
4. Remove the old deploy key from GitHub and remove temporary local private-key files. For suspected exposure, revoke the compromised credential promptly and coordinate replacement/recovery.
5. Review branches and workflow activity for unexpected writes when investigating exposure. Confirm protected-main behaviour separately; proposal success alone does not prove main-write refusal.
6. Add a row with the actual date, reason and verification result. Use redacted logs that contain no credential values.

| Date | Key | Reason | Old key removed | New key added | Branches checked (leak only) | Done by |
|---|---|---|---|---|---|---|
| 2026-12-07 | updater write key | first creation; rotate by 2027-03-07 | n/a | yes | n/a | islandawolfe-02 |
