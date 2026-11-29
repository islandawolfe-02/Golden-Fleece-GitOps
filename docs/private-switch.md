# Private switch runbook (the owner runs this on the Mac)

Every command here is for the owner to run on the Mac, never from the work laptop. Source: plan 14 GQ12 and
the M8b private-repo rehearsal in the project ARCHITECTURE.md. **Making a repo private is the owner's call**:
do it a week before the demo and rehearse a full sync afterwards. Blast radius: Argo cannot read this repo until the
read Secret exists. Reversible: make the repo public again.

## Decisions (recommended, awaiting the owner)

| Question | Recommendation |
|---|---|
| When | about a week before the demo, then rehearse |
| Do the GHCR packages also go private | no, keep them public: there are then no pull Secrets to make or rotate (GHCR is a separate setting) |
| Argo read credential | a separate read-only deploy key, not the updater's write key |

## Steps

| # | Step | Notes |
|---|---|---|
| 1 | In GitHub, set the repo private | the Image Updater write key keeps working (it is a deploy key on this repo) |
| 2 | Create a read-only deploy key for Argo; create the Secret in `argocd` with the label `argocd.argoproj.io/secret-type: repository` and the repo URL | by hand; the Secret is never committed; Argo finds it by URL |
| 3 | Force a refresh of `p5-root` and confirm every Application is Synced | proves Argo can still read |
| 4 | Only if the GHCR packages also turn private: an `imagePullSecret` per namespace plus the updater registry credential, and an `imagePullSecrets` entry by name in each Deployment, added by a reviewed pull request | not needed with the recommended answer |
| 5 | Restart one pod and watch it pull | a deliberate check, not an assumption |
| 6 | Rotate the updater deploy key once and log it in `docs/key-rotation-log.md` | practice for V10 |

Keep all output with `scripts/capture-evidence.sh` (never capture a command that prints a Secret; the script refuses).
