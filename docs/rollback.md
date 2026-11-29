# Rollback runbook (the owner runs this on the Mac)

Every command here is for the owner to run on the Mac, never from the work laptop. Source: plan 3.6 and ADR 0001.
Rule: a rollback goes through Git, so the evidence is Git. The database is kept: the session-store volume claim
carries `Prune=false,Delete=false` (the `Delete=false` annotation on the PVC), so Argo never removes it.

## Primary path: restore a known-good release

1. In the app repo, run the workflow `rollback.yml` with `version=vX.Y.Z`. It retags `release` to that digest with
   `docker buildx imagetools create` (both platforms checked) and writes who, when, from and to to its run summary.
2. The Image Updater proposes the known-good digest on the branch `image-updates`.
3. Open the pull request by hand. CI `validate` runs (the digest must exist for amd64 and arm64 and equal what
   `release` points to now). Compare the digest with the run summary, write the review decision as a comment, merge.
4. Argo rolls the image back. Check: `kubectl -n argocd get application p5-game-api -o jsonpath='{.status.sync.revision}'`.
5. Prove the database was kept: read the session that was started before the bad release by its id; every field must
   be the same (V9).

## Emergency path

Merge a revert pull request (or one pinning the old digest) on `main` at once. The equals-`release` check is not
applied to an emergency revert, or it could never merge. **Then** retag `release` and close the stale `image-updates`
pull request, or the updater proposes the bad digest again.

## Roll forward

Cut a patch release; the same path as any release.

## Never

`kubectl set image`, `kubectl edit` or `kubectl delete` of workloads. Self-heal would revert it and the evidence would
not be in Git.

A rolled-back image must read the newer schema: migrations are expand, then contract. V9 proves it; this repo does
not enforce it.
