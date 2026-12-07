# Deploy key rotation log

The owner records every rotation of the Image Updater deploy key (and, once the repo is private, Argo's read key) here,
made on the Mac. **Never write key material in this file**: dates and reasons only. Source: plan 3.3. Rotate every 90
days, or at once on a leak.

## How to rotate (the owner runs this on the Mac)

1. Make a new key (`ssh-keygen -t ed25519`, no passphrase: the controller cannot type one).
2. Add its public half in GitHub as a deploy key with write access to this repo only.
3. Replace the Secret `image-updater-deploy-key` in `argocd` with the new private half, then delete the loose key files.
4. Delete the old deploy key in GitHub.
5. On a leak only: check every branch for commits the old key wrote.
6. Add a row below.

| Date | Key | Reason | Old key removed | New key added | Branches checked (leak only) | Done by |
|---|---|---|---|---|---|---|
| 2026-12-07 | updater write key | first creation; rotate by 2027-03-07 | n/a | yes | n/a | islandawolfe-02 |
