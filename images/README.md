# Local patched platform image candidates

The NGINX 1.30.8 and Image Updater 1.5.1 recipes preserve their pinned upstream application binaries while updating vulnerable Alpine packages. Fluent Bit 5.2.1 is rebuilt from a pinned upstream source commit with the features used by the two log shippers. These are local candidates; no replacement image has been published or selected in a deployment overlay.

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

[evidence/mac/2026-12-06-minimal-fluent-bit.txt](../evidence/mac/2026-12-06-minimal-fluent-bit.txt) records the exact built image IDs, scans and eight runtime scenarios: upstream/candidate, both architectures and both shipper configs. Actual Loki indexing and Kubernetes/Calico behavior remain pending. The OS scan does not comprehensively inventory bundled native C libraries.

## Validation and adoption

[evidence/mac/2026-12-06-patched-platform-images.txt](../evidence/mac/2026-12-06-patched-platform-images.txt) records the tested local image IDs, reports and limits. Both architectures passed isolated runtime controls and HIGH/CRITICAL vulnerability and secret scans.

Before deployment adoption, publish reviewed multi-platform images, verify the registry platform/config identities against the tested builds, update the image allow-list and deployment pins in a reviewed PR, and require its CI scans to pass. Live Image Updater reconciliation, GitHub write-back, TLS/SSH authentication and actual cluster behavior remain pending.

Grafana's remaining dependency finding is unresolved. Hosted verification of published replacement images is also pending.
