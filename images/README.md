# Local patched platform image candidates

These recipes preserve the pinned upstream NGINX 1.30.8 and Image Updater 1.5.1 application binaries while updating vulnerable Alpine packages. They are local candidates; no replacement image has been published or selected in a deployment overlay.

Both recipes restore the upstream runtime user and inherit the upstream entrypoint, command and environment. The build fails if the application executable changes during the package update.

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

## Validation and adoption

[evidence/mac/2026-12-06-patched-platform-images.txt](../evidence/mac/2026-12-06-patched-platform-images.txt) records the tested local image IDs, reports and limits. Both architectures passed isolated runtime controls and HIGH/CRITICAL vulnerability and secret scans.

Before deployment adoption, publish reviewed multi-platform images, verify the registry platform/config identities against the tested builds, update the image allow-list and deployment pins in a reviewed PR, and require its CI scans to pass. Live Image Updater reconciliation, GitHub write-back, TLS/SSH authentication and actual cluster behavior remain pending.

Fluent Bit and Grafana findings are separate and unresolved.
