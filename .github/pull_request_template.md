## What changes and why

## Checklist (the reviewer ticks every line)

- [ ] A digest-only change touches only `overlays/mac/*/kustomization.yaml` and the digest lines.
- [ ] Every image name is on the allow-list (`promotion/allowed-images.txt` or `third-party-images.txt`).
- [ ] No Secret, key, token or kubeconfig anywhere in the diff.
- [ ] A scan of every new digest ran, or the scan is written down as `pending scan` in `evidence/scan-results.md`.
- [ ] No tool or co-author attribution in the commit messages.
- [ ] For an `image-updates` proposal: the digests equal what `release` points to now (the `digests` check is green).
