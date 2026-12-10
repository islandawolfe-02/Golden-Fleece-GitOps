# Optional repository-visibility runbook

The owner reviews any visibility change on the Mac. The current demo uses public repositories and public GHCR packages. Switching privacy is optional; it is not a release or demonstration prerequisite. Git repository visibility and package visibility are separate settings.

## Plan access before changing visibility

| Concern | Required decision and check |
|---|---|
| GitHub plan and protection features | Review the current private-repository Actions, environment-review and branch-protection capabilities before changing visibility. Keep the review gate effective. |
| Argo read access | Supply a separate read-only repository credential matching the exact URL/transport used by the root and child Applications. They currently use HTTPS. |
| Image Updater write access | Its repository-limited SSH write deploy key is independent of Argo's read credential. Retain verified known hosts. |
| GHCR package visibility | Keeping packages public avoids changing workload pull credentials. Private packages require a reviewed registry-access design as well as visibility changes. |

GitHub documents the public/private environment-review differences in [reviewing deployments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/review-deployments). Review current account capabilities rather than assuming a visibility change preserves the same gate or cost profile.

## Rehearsal sequence

1. Record current Argo health, desired revisions and running images. Prepare recovery access before changing a setting.
2. The owner creates the read-only Argo credential by hand. A repository credential uses the label `argocd.argoproj.io/secret-type: repository` and must match the Applications' repository URL. Do not capture credential values.
3. If choosing an SSH read deploy key, first plan matching root/child URL changes and their policy/test updates through a reviewed PR. Creating a credential for an SSH URL alone does not authenticate the existing HTTPS sources.
4. Change visibility only after access is prepared and the owner accepts the account/protection implications. Refresh Argo and verify every Application can read the reviewed revision and become Synced/Healthy.
5. If GHCR also becomes private, prepare the per-namespace `imagePullSecret`, updater registry credential and reviewed `imagePullSecrets` references. Test a fresh image pull through a controlled Git rollout; an already cached image does not prove registry access.
6. Rehearse release write-back and rollback, then record any credential rotation in [the rotation log](key-rotation-log.md).

If access fails, restore the previous visibility/access configuration and verify normal reconciliation. Current public settings and historical successful pulls do not establish this optional private-path rehearsal passed. Record only the access metadata and redacted outcomes with `scripts/capture-evidence.sh`; never record a command that prints credentials.
