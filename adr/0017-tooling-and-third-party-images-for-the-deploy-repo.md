# ADR 0017: Tooling and third-party images for the deploy repo (`Golden-Fleece-GitOps`)

- Status: **Accepted** (owner, 2026-11-29; closed by the parent on the owner's instruction)
- Date: 2026-11-29
- Relates to: ADR 0011 (new deploy repo, Accepted), ADR 0001 (Image Updater), ADR 0009 (Fluent Bit), golden-fleece-gitops.md (planning notes, not in this repo) sections 1.5, 10 and 11

## Context
ADR 0011 says the new deploy repo has no renderer and checks itself with "one small tested script" and CI (`kustomize build`, schema check, policy check, digest check). It does not name the tools. The project rule is: no new dependency without an ADR, every tool pinned exactly, and a scan named for each. The repo also runs about seven third-party images that no app repo builds (Argo CD and its Redis, Image Updater, NGINX for the gateway, Fluent Bit, Loki, Grafana). Choosing the check tools and the policy language is costly to reverse because every later rule is written in it.

## Options
1. **Small own scripts (bash and Python with PyYAML) plus `kustomize` and `kubeconform` binaries (proposed).** One rule per function, one failing fixture per rule, readable line by line.
2. **`conftest` (OPA, Rego) or Kyverno CLI.** Standard policy engines, but a second language the owner must explain live, and one more binary to pin and scan.
3. **`kube-linter` or `kubescape` as the policy gate.** Ready-made rules, but they do not know our project rules (allowed Application projects, the flow matrix, the allow-list of images), so we would still write scripts.
4. **Python standard library only (no PyYAML).** No dependency, but the standard library has no YAML parser; the checks would have to read `kustomize build` output as text, which is fragile.
Skipped, one line each: Helm unit-test plugins (no Helm in this repo); Renovate (a bot to run; see the plan, GQ10); gitleaks (a grep check plus GitHub secret scanning is enough for three secrets).

## Trade-offs
| | 1 Own scripts | 2 conftest or Kyverno | 3 kube-linter | 4 stdlib only |
|---|---|---|---|---|
| New dependencies | PyYAML, kustomize, kubeconform | a policy engine, kustomize, kubeconform | a linter, kustomize | kustomize |
| Explainable line by line | yes | harder (a new language) | partly | fragile text parsing |
| Covers our own rules (projects, flows, allow-list) | yes | yes, in Rego | no | yes but brittle |
| CVE surface | one Python package, two Go binaries | more | more | smallest |

## Decision (proposed)
Option 1.
- `kustomize` and `kubeconform`: downloaded in CI and on the owner's machines at an exact version, verified against a SHA-256 in `tools.lock`. Versions and checksums: `TBD (blocked: network)`.
- PyYAML: exact pin, the only Python dependency. Version `TBD (blocked: network)`.
- Scans (each `pending scan (needs network: Mac or CI)` until run): `pip-audit` for PyYAML; Trivy (itself pinned by digest) for every pinned third-party image digest and every app image digest, in `validate.yml` on pull requests and weekly in `scan.yml`; a HIGH or CRITICAL finding fails the job. The `kustomize` and `kubeconform` binaries are pinned and checksummed but **not CVE-scanned** (honest limit; upgrade: an OSV-based scan of `tools.lock`).
- Third-party images are pinned by digest by hand, bumped by a reviewed PR with a Trivy scan (plan GQ10). Dependabot covers `github-actions`; whether it reads image references in Kubernetes YAML is a verify item.
- Beginner-readable rule applies to the scripts: plain names, one job per function, a comment per function, named constants with a why.

## Consequences
- The repo has one dependency a Python person can read and about five exact-pinned tools.
- Every rule has one failing fixture (RED) and a passing manifest (GREEN), kept as evidence.
- If PyYAML or the binaries cannot be downloaded on the work laptop, the render-based checks are `pending (CI or Mac)`, never "passed".
- Cost to reverse: moderate (rules rewritten in another language), which is why this is an ADR.
- The owner accepted it on 2026-11-29 together with the GitOps plan.

## Local derived-image trials (2026-12-06)

The owner approved local patched builds and scans before any publishing or deployment. Current upstream NGINX and Image Updater images failed the HIGH/CRITICAL gate; local recipes under `images/` update only five vulnerable Alpine packages and assert unchanged application executables.

Both architectures passed the local controls recorded in `evidence/mac/2026-12-06-patched-platform-images.txt`. This records the local trials, not approval to publish or adopt replacement images. Maintaining and publishing derived images adds project ownership of their rebuilds and scans; those release steps and any deployment pin changes remain pending. The existing severity gate stays unchanged.

The local trial also includes Fluent Bit 5.2.1 rebuilt from a pinned release commit on Alpine, with only the shipper features used here and patched shared crypto/compression libraries. Its source archive, build tools and runtime packages are pinned; a small CMake adaptation links Alpine's FTS library to ChunkIO. Both architectures passed scans and eight upstream/candidate runtime scenarios at the existing shipper resource limits (`evidence/mac/2026-12-06-minimal-fluent-bit.txt`). This extends the local trial record; publication, registry pin changes and cluster verification remain pending.

## Implementation status (2026-12-10)

The earlier sections retain the accepted design and dated trial state. Kustomize 5.8.3 and kubeconform 0.8.0 are now pinned with archive checksums in `tools.lock`. Argo CD and Image Updater remote sources use full commit references. Actual CI currently imports runner-provided PyYAML and prints its version; an exact repository PyYAML pin and a recorded package audit are not established by those steps.

Trivy 0.77.0 validation and weekly/manual workflows scan the selected image indexes on amd64 and arm64 with vulnerability/secret scanners and the HIGH/CRITICAL gate. Tool-binary download verification is a separate integrity claim, not a CVE scan of the binaries.

The December 6 local platform trials were followed by [publication and config-identity verification](../evidence/mac/2026-12-06-published-platform-images.txt) and hosted pin validation. The [scan ledger](../evidence/scan-results.md) records later advisories and the replacement indexes adopted by PR 10 at `8775bf1`, whose main validation passed on 2026-12-10; old failing pins retain their original outcomes. Native container/runtime checks and live Kubernetes acceptance remain separate scopes.

Dependabot currently updates GitHub Actions only in this repository. Kubernetes image selections and maintained platform recipes use reviewed manual changes and the application Image Updater route described in [operations](../docs/operations.md). The [decision index](README.md) points to the current implementation for other historical planning details.
