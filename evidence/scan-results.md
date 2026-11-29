# Scan results

Rule (plan section 10): an image or tool scan that has not run is `pending scan`. It is never written as a pass.
Each row is filled from a real run: command, exit, date and where it ran. Nothing is invented.

| What | Command | Exit | Date | Where | Result |
|---|---|---|---|---|---|
| Trivy on every pinned image digest | `aquasecurity/trivy-action` over `scripts/list-images.sh --json` (validate.yml, scan job) | TBD | TBD | pending scan (needs network: CI) | pending scan |
| Weekly Trivy on the digests on `main` | scan.yml | TBD | TBD | pending scan (needs network: CI) | pending scan |
| `kustomize` and `kubeconform` binaries | none: pinned by version and SHA-256 in `tools.lock` only | n/a | n/a | n/a | pending scan: no CVE scan of the tool binaries (honest limit, plan section 10) |
| PyYAML (the only Python dependency) | `pip-audit` | TBD | TBD | pending scan (needs network) | pending scan |
| Known-vulnerable fixture proving the Trivy job can fail | TBD: the fixture entry is chosen when online | TBD | TBD | pending (needs network) | TBD (blocked: network) |

Waivers: none. A finding with no fix may be waived only by the owner, case by case, with a written reason and an expiry date; the gate itself is never loosened.
