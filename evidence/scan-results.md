# Scan results

Rule (plan section 10): an image or tool scan that has not run is `pending scan`. It is never written as a pass.
Each row is filled from a real run: command, exit, date and where it ran. Nothing is invented.

| What | Command | Exit | Date | Where | Result |
|---|---|---|---|---|---|
| Trivy on every pinned image digest | `aquasecurity/trivy-action` over `scripts/list-images.sh --json` (validate.yml, scan job) | TBD | TBD | pending scan (needs network: CI) | pending scan |
| Weekly Trivy on the digests on `main` | scan.yml | TBD | TBD | pending scan (needs network: CI) | pending scan |
| Image Updater v1.5.1: `quay.io/argoprojlabs/argocd-image-updater@sha256:7f85ddf6089fe61be3b7e05f3d9d3aa9376076a884e83477d6249784e00305f9` | Trivy via validate.yml | TBD | TBD | pending scan (needs network: CI) | pending scan |
| `kustomize` and `kubeconform` binaries | none: pinned by version and SHA-256 in `tools.lock` only | n/a | n/a | n/a | pending scan: no CVE scan of the tool binaries (honest limit, plan section 10) |
| PyYAML (the only Python dependency) | `pip-audit` | TBD | TBD | pending scan (needs network) | pending scan |
| Known-vulnerable fixture proving the Trivy job can fail | TBD: the fixture entry is chosen when online | TBD | TBD | pending (needs network) | TBD (blocked: network) |

Waivers: none. A finding with no fix may be waived only by the owner, case by case, with a written reason and an expiry date; the gate itself is never loosened.

## Note on the test summary (step 20b, 2026-11-29)

Earlier evidence files (steps 17 to 20a) record `scripts/run-tests.sh all` as "exit 0 with 2 PENDING lines". That is superseded: since step 20b `all` also runs the release-readiness gates and ends with `NOT DEPLOYABLE YET: N gates PENDING or FAILING` (exit 3) until every gate passes, or `ALL GATES PASS` (exit 0). The earlier files are kept unchanged as history.
