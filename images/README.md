# Patched platform images

The NGINX 1.30.8 and Image Updater 1.5.1 recipes preserve their pinned upstream application binaries while updating vulnerable Alpine packages. Fluent Bit 5.2.1 is rebuilt from a pinned upstream source commit with the features used by the two log shippers. Grafana uses a reviewed server/dependency rebuild with inherited assets and a signed Loki datasource. Both architectures were published under ghcr.io/islandawolfe-02/golden-fleece-gitops and adopted through reviewed index pins; hosted acceptance is recorded in the [scan ledger](../evidence/scan-results.md).

Every result is dated. Later advisories affected the previous Image Updater and Collector pins. [GitOps PR 10](https://github.com/islandawolfe-02/Golden-Fleece-GitOps/pull/10) adopted the Image Updater replacement with SQLite 3.54.1-r0 and Python 3.14.11-r0 under index `sha256:7419a1bfbd6b0db35f1fd5058a13ea46e88e947b0b04464f9dd4ec2c0838362e`, alongside the approved backend v0.1.1 and frontend v1.0.1 indexes. [Main validation 48487845406](https://github.com/islandawolfe-02/Golden-Fleece-GitOps/actions/runs/48487845406) passed all 24 selected image/platform scan jobs and native Grafana checks at source `8775bf1`. Follow [promotion](../docs/operations.md#release-promotion) and require current checks for each later replacement; an earlier pass does not clear a new build.

The NGINX and Image Updater recipes restore the upstream runtime user and inherit the upstream entrypoint, command and environment. Those builds fail if the application executable changes during the package update.

## Build locally

Build one platform at a time with separate tags:

```bash
docker buildx build --platform linux/arm64 --target patched --load \
  -f images/nginx/Containerfile -t gfq-local/nginx-patched:trial-arm64 images/nginx

docker buildx build --platform linux/arm64 --target patched --load \
  -f images/image-updater/Containerfile -t gfq-local/image-updater-patched:trial-arm64 images/image-updater
```

For amd64, change both the platform and tag suffix to amd64. The upstream stage is available as a baseline control with --target upstream.

Any rebuild is a new candidate: exact direct-package pins do not freeze repository metadata or all transitive packages. Scan the resulting image IDs and repeat the runtime controls; do not transfer an earlier pass to a new build.

## Build Fluent Bit locally

The recipe keeps tail input, Loki output, SQLite positions, TLS and HTTP health endpoints. Unused plugins are disabled so curl and systemd are not runtime dependencies. OpenSSL and Zstandard remain patched shared libraries visible in the runtime inventory. Alpine's separate FTS library is linked to ChunkIO through one explicit CMake adaptation.

Download the exact source archive into the ignored tools folder; the Containerfile independently checks its SHA-256 before unpacking:

```bash
mkdir -p .tools/fluent-bit-build
curl -fsSL --proto '=https' --tlsv1.2 --max-time 180 \
  https://codeload.github.com/fluent/fluent-bit/tar.gz/d83ce705c6abae6526dfdeecbc736aa199eda339 \
  -o .tools/fluent-bit-build/fluent-bit-source.tar.gz
printf '%s  %s\n' \
  c2eedd8f9cd78ab049991b7c528da8d358fd620ff5411a5c4c8c3ed1b6223014 \
  .tools/fluent-bit-build/fluent-bit-source.tar.gz | shasum -a 256 -c -
docker buildx build --platform linux/arm64 --load --provenance=false --sbom=false \
  -f images/fluent-bit/Containerfile -t gfq-local/fluent-bit-minimal:trial-arm64 .tools/fluent-bit-build
```

For amd64, change both the platform and tag suffix. The runtime uses UID/GID 10001 and expects its config at /fluent-bit/etc/fluent-bit.conf, supplied by the deployment ConfigMap. The current shipper configs and resource limits are unchanged.

[evidence/mac/2026-12-06-minimal-fluent-bit.txt](../evidence/mac/2026-12-06-minimal-fluent-bit.txt) records the exact built image IDs, scans and eight runtime scenarios: upstream/candidate, both architectures and both shipper configs. The delivery/restart/outage controls used an isolated endpoint. Actual shipper-to-Loki indexing and Kubernetes/Calico outage controls need separate live acceptance evidence. The OS scan does not comprehensively inventory bundled native C libraries.

## Validation and adoption

[evidence/mac/2026-12-06-patched-platform-images.txt](../evidence/mac/2026-12-06-patched-platform-images.txt) records the tested local image IDs, reports and limits. Both architectures passed isolated runtime controls and HIGH/CRITICAL vulnerability and secret scans.

The December 6 published child config IDs matched the tested local images; [publication evidence](../evidence/mac/2026-12-06-published-platform-images.txt) records the indexes, children, configs and anonymous reads. Require equivalent identity/access checks and current scans for each replacement. The later approved application/controller promotion reached the cluster through reviewed GitOps PR 10; its [rollout record](../evidence/mac/2026-12-10-release-rollout-docs.txt) does not establish every credential-failure, logging-outage or storage-recovery drill passed. Dedicated live checks remain separately scoped in [operations](../docs/operations.md) and the [project status](https://github.com/islandawolfe-02/Golden-Fleece-Quest/blob/main/PROJECT-STATUS.md).

## Build and check Grafana

Grafana 13.3.2+gfq.1 uses the official distroless-slim filesystem with a rebuilt server. Its pinned source commit is b8e90ef2a99c8629339e7233a7a813456d87c075. The frozen dependency files upgrade OpenFGA to 1.23.0, with one upstream logger compatibility method (upstream commit 856bcd8b1120ba2044ca9365eda0aad6e30441fc). The Containerfile checks all four resulting file hashes before and after compilation. It uses a pinned Go 1.27.4 SDK, bounded dependency fetching and an offline compiler; no package manager enters the runtime.

The official signed Loki datasource 13.2.6 is packaged separately because the slim parent omits it. It contains its own Go 1.27.3 backend and x/net 0.63.0. The preparation script verifies both archive checksums, the plugin file inventory and its backend checksum. Grafana itself must accept the cryptographic signature during the runtime test. Plugins live under /opt/grafana/plugins so the deployment's data emptyDir cannot hide them; automatic plugin downloads are disabled. Upstream license notices and frontend assets are inherited.

Build inputs and receipts stay under .git/local-docs. The signed plugin manifest contains upstream CRLF bytes; keep it unchanged rather than normalizing a signed file to satisfy repository text guards.

On the native architecture (use amd64 on an AMD64 host):

```bash
python3 images/grafana/prepare.py arm64
docker buildx build --platform linux/arm64 --load --provenance=false --sbom=false \
  --progress=plain -f images/grafana/Containerfile \
  -t gfq-local/grafana:trial-arm64 .git/local-docs/grafana-build/arm64
docker buildx build --platform linux/arm64 --target evidence \
  --output type=local,dest=.git/local-docs/grafana-evidence \
  -f images/grafana/Containerfile .git/local-docs/grafana-build/arm64
python3 scripts/check-grafana-runtime.py gfq-local/grafana:trial-arm64
```

The workflow's grafana-native job runs this build on native AMD64, scans its exact config ID with pinned Trivy 0.77.0 and a fresh database, and compares every core/plugin Go dependency against independently exported build metadata. It also checks the installed binary hashes against the build output. An empty package report, missing binary inventory, HIGH/CRITICAL finding or secret fails the job. No waiver or ignore-unfixed flag is used. The deployment-image scan jobs check the current overlay pins on both linux/amd64 and linux/arm64 with Trivy 0.77.0, vulnerability and secret scanners, and the HIGH/CRITICAL gate.

The native runtime check uses the real provisioning files and Loki configuration, 500m CPU, 256 MiB memory, non-root UID 472, a read-only filesystem, dropped capabilities and no published ports. It proves signed-plugin loading, both read-only dashboards, indexed log values through each panel query, an absent request ID returning no log lines, rejected writes/admin/password access, and re-provisioning after restart. Emulation is rejected because it does not measure the native deployment budget.

[evidence/mac/2026-12-06-grafana-build-runtime.txt](../evidence/mac/2026-12-06-grafana-build-runtime.txt) records the completed local checks and remaining limits. Hosted native AMD64 at 256 MiB passed in run 47641331577 for the recipe-built candidate; the exact published overlay digest passed native runtime in run 47646719816. The later chart changes passed local datasource/query/restart controls in [the chart receipt](../evidence/mac/2026-12-08-grafana-request-charts.txt) and main validation run 48120895845. The short and broader dependency tests passed on original/patched source; the CI build does not re-run those large source suites. Workspace modules are bound to the source archive rather than a published module version. Bundled frontend JavaScript is not comprehensively inventoried. Browser visual acceptance and dedicated live logging/storage failure drills are separate from these container/API checks.

Build caches can consume several GiB. Keep needed candidate images and receipts before removing unused cache with the local cleanup instructions. Any rebuild needs a new scan and runtime check; an earlier image's result does not clear a new build. No image publication or deployment pin change is performed by this job.


## Native CI build cache

The native Grafana job can reuse its completed AMD64 Docker image and build inventories. Its exact cache key includes the runner OS/architecture, every tracked images/grafana input, the cache helper and validate.yml. A changed recipe or dependency file causes a cold rebuild; no broad restore key is used. The first cache population still compiles the server. Validation also runs after a push to main, so a default-branch cache is populated for later PRs; caches created only within one PR are not accessible from sibling PRs.

The cache contains a compressed image, its config ID, the two Go inventories and binary hashes. Checksums and the AMD64 config identity are verified before reuse. Trivy reports/databases and runtime results are never cached: the fresh full-inventory image scan and both native runtime checks run on every job.

Each entry is capped at 1 GiB. Saving is skipped if the cache-usage API is unavailable or the entry would take reported repository usage over the helper's 8 GiB budget. The helper does not enable paid capacity or change account quotas. Account billing/limits need their own current review. GitHub can evict entries; key changes or a miss take the cold build path. Cache availability and speed depend on the actual key/hit and are not a guaranteed runtime bound.
