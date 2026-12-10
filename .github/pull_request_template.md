## What changes and why

## Checklist (the reviewer ticks every line)

- [ ] Scope is stated: digest promotion, platform recipe, documentation or another reviewed change. A pure digest promotion changes only the intended pins; any accompanying recipe/golden changes are explained.
- [ ] Every image name is on the allow-list (`promotion/allowed-images.txt` or `third-party-images.txt`).
- [ ] No Secret, key, token or kubeconfig anywhere in the diff.
- [ ] Every new digest has dated scan/platform evidence. Incomplete evidence is recorded in `evidence/scan-results.md` and does not satisfy the required validation gate. Documentation-only changes identify their applicable checks.
- [ ] No tool or co-author attribution in the commit messages.
- [ ] For an `image-updates` proposal: the digests equal what `release` points to now (the `digests` check is green).
- [ ] A manually prepared application-promotion branch also compares approved release digests with `EQUALS_RELEASE=1 bash scripts/check-digests.sh`; ordinary non-proposal CI does not enforce this match automatically.

## Evidence and remaining checks

Link the relevant commands, source revision, image/config identities, date and execution scope. Separate local tests, registry publication, hosted validation and live cluster acceptance. Explain any checklist item that is not applicable. Do not attach credentials or raw unreviewed local output.
