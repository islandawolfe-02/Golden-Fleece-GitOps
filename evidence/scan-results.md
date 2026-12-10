# Scan results

Each result is tied to its date, source or image identity and execution scope. An unperformed assessment remains `pending scan`; an unrecorded assessment is not a pass. Earlier successful scans remain historical results when a later database reports a vulnerability; documentation edits do not refresh those scans.

| What | Command | Exit | Date | Where | Result |
|---|---|---|---|---|---|
| Initial maintained platform indexes | Trivy 0.77.0 via validate.yml, run 47646719816 | 0 | 2026-12-06 | GitHub CI, linux/amd64 and linux/arm64 | passed: all 12 then-selected image/platform jobs; application release pins were added later |
| Initial v0.1.0 application indexes in overlays/mac: game-api, session-store, hint, model, collector, harbour | Trivy 0.77.0 via validate.yml, run 47859188021 | 0 | 2026-12-07 | GitHub CI, linux/amd64 and linux/arm64 | passed: all 12 application image/platform jobs at that source; later validation is listed below |
| Scheduled Trivy scan at source 11bdfd3 | [scan.yml run 47764403914](https://github.com/islandawolfe-02/Golden-Fleece-GitOps/actions/runs/47764403914) | 0 | 2026-12-07 | GitHub CI, linux/amd64 and linux/arm64 | workflow passed for that commit's selected pins; not a new scan of current or proposed images |
| Image Updater v1.5.1: `quay.io/argoprojlabs/argocd-image-updater@sha256:7f85ddf6089fe61be3b7e05f3d9d3aa9376076a884e83477d6249784e00305f9` | Trivy via validate.yml, run 47641331577 | 1 | 2026-12-06 | GitHub CI, linux/amd64 | failed: HIGH findings; superseded by the reviewed derived-image proposal |
| nginx-unprivileged 1.30.8-alpine: `docker.io/nginx/nginx-unprivileged@sha256:00dd7b9d89a7683b2681184cbaa9535aa98d93d3a138ddd9ad323a16f000e35c` | Trivy via validate.yml, run 47641331577 | 1 | 2026-12-06 | GitHub CI, linux/amd64 | failed: HIGH findings; superseded by the reviewed derived-image proposal |
| fluent-bit 5.2.1: `cr.fluentbit.io/fluent/fluent-bit@sha256:8db4e4fc1009fd6dabac7e6a3366ad006ca0c3a140ea938db79044d52964943d` | Trivy via validate.yml, run 47641331577 | 1 | 2026-12-06 | GitHub CI, linux/amd64 | failed: HIGH findings; superseded by the reviewed derived-image proposal |
| loki 3.7.11: `docker.io/grafana/loki@sha256:4c86f2ad5003304c8da84d29da2279b04eb999d716f8089c88e4fa4a44b0781e` | Trivy 0.77.0 via validate.yml, run 48120895845 | 0 | 2026-12-08 | GitHub CI, linux/amd64 and linux/arm64 | passed at the recorded main validation source |
| grafana 13.3.2: `docker.io/grafana/grafana@sha256:81556409ba48b2b922e0adb69a2511337d8ba7578f11962eefa6149a2d815101` | Trivy via validate.yml, run 47641331577 | 1 | 2026-12-06 | GitHub CI, linux/amd64 | failed: HIGH findings; superseded by the reviewed derived-image proposal |
| netshoot v0.17 (superseded probe): `docker.io/nicolaka/netshoot@sha256:7c6d613e96cbd29bc74f2d1d35035eeb2ec5e7b1cfbbc3277bd697bc3db7b40a` | Trivy 0.70.0 via validate.yml, run 46949604245 | 1 | 2026-12-03 | GitHub CI, linux/amd64 | failed: 229 HIGH, 17 CRITICAL occurrences; replaced after a smaller candidate was assessed |
| Alpine 3.25.0 probe: `docker.io/library/alpine@sha256:69447917796609cfd4bc55d0e4989e311549510ca3c5ee4eb768e25dce5f78bc` | Trivy 0.77.0, vulnerability/secret scans and nc controls; [probe receipt](mac/2026-12-06-alpine-probe.txt) | 0 | 2026-12-06 | Mac; linux/arm64 and linux/amd64 | passed: 16 OS packages per architecture, 0 HIGH/CRITICAL/secrets and nc controls; later live TCP matrix evidence covers its own scope |
| Main validation at source 2899f03, including frontend v1.0.0 and maintained images | [validate.yml run 48120895845](https://github.com/islandawolfe-02/Golden-Fleece-GitOps/actions/runs/48120895845) | 0 | 2026-12-08 | GitHub CI, both-platform image scans and native AMD64 Grafana | full workflow passed; later advisories do not erase this dated outcome |
| Image Updater index 0fc1b035… and Collector index ef2d1cc4… retained on main | [Dependabot PR 9 validation, run 48178572974](https://github.com/islandawolfe-02/Golden-Fleece-GitOps/actions/runs/48178572974) | 1 | 2026-12-08 | GitHub CI, linux/amd64 and linux/arm64 | failed: sqlite-libs 3.53.4-r0, three HIGH findings; the cache Action changes did not remove these image findings |
| Replacement Image Updater index `sha256:7419a1bfbd6b0db35f1fd5058a13ea46e88e947b0b04464f9dd4ec2c0838362e` | Existing full-inventory Trivy 0.77.0 and restricted-runtime receipts summarized in [the documentation record](mac/2026-12-10-gitops-docs.txt) | 0 | 2026-12-10 | Mac; native arm64 and emulated amd64 runtime, scans of both exact configs | zero HIGH/CRITICAL and detected secrets; registry children matched tested configs; published candidate, not an adopted main pin |
| `kustomize` and `kubeconform` binaries | Version/archive SHA-256 checks in `tools.lock` | n/a | Not a CVE scan | Local/CI integrity checks | No binary vulnerability assessment recorded here; archive verification is a separate claim |
| Runner/local PyYAML | Import/version output; no exact repository package pin | n/a | Audit not recorded | Environment-specific dependency | No `pip-audit` clearance recorded here; import success is not a vulnerability assessment |
| Scanner failure controls | Local known-vulnerable Grafana baseline plus parser/guard negative fixtures | Scope-dependent | 2026-12-06 onward | Local candidate tests and repository self-tests | Do not infer a continuously exercised live vulnerable-image control in CI from static negative fixtures |


## Patched platform publication (2026-12-06)

All eight local candidate configs passed fresh Trivy 0.77.0 vulnerability/secret scans with complete previously verified inventories, then were published without rebuilding. The registry config identities match those scans; [publication evidence](mac/2026-12-06-published-platform-images.txt) lists every index, child and config digest. Anonymous index/child/config access passed for all four packages. All 12 image/platform scan jobs passed in run 47646719816. The native AMD64 recipe-built Grafana passed at 256 MiB in run 47641331577; the exact published Grafana overlay index also passed native AMD64 runtime in run 47646719816 at 500m CPU / 256 MiB. No earlier image result is treated as proof that an unrun adoption check passed.

Waivers: none. A finding with no fix may be waived only by the owner, case by case, with a written reason and an expiry date; the gate itself is never loosened.

## Current adoption boundary (2026-12-10)

The Image Updater replacement belongs to `fix/image-updater-os-security`. The merged backend fix updates libc6/libc-bin in the three .NET images and sqlite-libs in Collector; its commit-tag publication passed. Version-release approval, new application digest selection and GitOps acceptance remain separate from this documentation update. The old pins are not cleared by successful scans of replacements.

## Note on the test summary (step 20b, 2026-11-29)

Earlier evidence files (steps 17 to 20a) record `scripts/run-tests.sh all` as "exit 0 with 2 PENDING lines". That is superseded: since step 20b `all` also runs the release-readiness gates and ends with `NOT DEPLOYABLE YET: N gates PENDING or FAILING` (exit 3) until every gate passes, or `ALL GATES PASS` (exit 0). The earlier files are kept unchanged as history.
