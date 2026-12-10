# Rollback runbook

The owner performs release recovery on the Mac using the application repositories and reviewed Git changes. The session-store PVC carries `Prune=false,Delete=false`, and Applications disable pruning. Keep the volume and verify schema compatibility before choosing a rollback image.

## Restore a known-good application release

1. Select an existing compatible `vX.Y.Z` version in the relevant application repository. Run its `rollback.yml` workflow with that version, inspect both-platform verification and approve its guarded release job.
2. The workflow uses `docker buildx imagetools create` to move `release` to the selected image and records the old/new digests in its run summary.
3. Image Updater writes the proposal to `image-updates`. Open its PR by hand. Compare the full digests with the rollback summary, require current scans/platform checks and the equals-release check, then review and merge.
4. Inspect Argo's Git revision and workload rollout. A sync revision alone does not prove the selected image is serving requests.
5. Resume the session recorded before the candidate release. Compare every confirmed state field and retained replay behaviour. Keep this as dated recovery evidence rather than assuming the PVC annotation proves row preservation.

```bash
kubectl --context=minikube -n argocd get application p5-game-api -o 'jsonpath={.status.sync.revision}{"\n"}'
kubectl --context=minikube -n gf-backend rollout status deployment/game-api --timeout=120s
kubectl --context=minikube -n gf-backend get deployment game-api -o 'jsonpath={.spec.template.spec.containers[*].image}{"\n"}'
kubectl --context=minikube -n gf-backend get pvc session-data
```

Backend rollback retags its five components as a release set; frontend rollback targets Harbour. Check the actual workflow summary and resulting proposal. Platform images use separate reviewed pins rather than the six application release streams.

A formerly working version can become ineligible when current scans find HIGH/CRITICAL vulnerabilities. The previous version number alone is not sufficient rollback approval; assess another compatible candidate or roll forward when the old image fails today's gate.

## Emergency revert and re-proposals

An emergency still uses a reviewed revert/pin PR to main and current validation. The workflow enforces equals-release only when the proposal branch is named `image-updates`; an emergency branch does not bypass platform, policy or security checks. Explicitly compare its selected known-good image with the recovery record.

Then reconcile the registry `release` tag through the approved rollback workflow and replace or close the stale proposal. Reverting only Git while `release` still points to the bad candidate causes Image Updater to propose that candidate again. A manually prepared normal promotion should run `EQUALS_RELEASE=1 bash scripts/check-digests.sh` before review.

## Data and roll-forward limits

Images and database state have different lifecycles. A previous image must read the newer schema; expand-then-contract compatibility and a retained-data rollback drill need explicit tests. This repository's manifest checks do not establish every release pair is compatible.

A PVC is not a backup. Manual deletion of the profile, namespace or storage can destroy sessions, and copying a live SQLite file without its WAL is not a verified backup. Preserve the original volume and test restoration separately.

Roll forward with a reviewed patch release when rollback compatibility is uncertain. Workload changes belong in Git; manual image overrides or edits are outside the normal route and can be reverted by self-heal.
