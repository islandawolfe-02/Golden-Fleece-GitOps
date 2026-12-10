# Decision-record index

These are the accepted project decision records copied into GitOps during the original design work. Their dates, alternatives, planning assumptions and later addenda are historical evidence. An Accepted status records a design choice; it does not mean every proposed verification task or old placeholder was subsequently completed.

Use the current [README](../README.md), [operations](../docs/operations.md), [bootstrap](../docs/bootstrap.md), [image recipes](../images/README.md) and [scan ledger](../evidence/scan-results.md) for execution. The original records retain references to earlier layouts, setup environments and external planning files. Those references are context, not instructions to recreate a working cluster or change a current pin.

| Record | Decision | Current implementation or guide |
|---|---|---|
| [0001](0001-deploy-route-pull-based-gitops.md) | Pull-based delivery and approved release-tag promotion | [Promotion resource](../base/image-updater/promotion-config.yaml), [release operation](../docs/operations.md#release-promotion). |
| [0002](0002-api-gateway-reverse-proxy.md) | Harbour reverse proxy | [Frontend edge](https://github.com/islandawolfe-02/Golden-Fleece-Quest-Web/tree/main/harbour). |
| [0003](0003-egress-gateway-for-hint-path.md) | Gateway path with enforcing network policy | [Gateway](../base/egress-gateway), [policies](../base/network-policies). |
| [0004](0004-frontend-liveliness-libraries.md) | Frontend presentation libraries | [Pinned frontend dependencies](https://github.com/islandawolfe-02/Golden-Fleece-Quest-Web/blob/main/package.json). |
| [0005](0005-https-for-the-apis.md) | Browser TLS and internal trust boundary | [Bootstrap](../docs/bootstrap.md), [system security](https://github.com/islandawolfe-02/Golden-Fleece-Quest/blob/main/SECURITY.md). |
| [0006](0006-backend-resilience-telemetry-openapi-dependencies.md) | Backend resilience and API tooling | [Backend architecture](https://github.com/islandawolfe-02/Golden-Fleece-Quest-Services/blob/main/docs/architecture.md). |
| [0007](0007-move-safety-version-and-idempotency.md) | Version and replay protection | [Backend API contract](https://github.com/islandawolfe-02/Golden-Fleece-Quest-Services/blob/main/docs/api-endpoints.md). |
| [0008](0008-enhanced-treasure-hunt-boards.md) | Generated board behaviour | [Backend boards](https://github.com/islandawolfe-02/Golden-Fleece-Quest-Services/tree/main/src/Boards). |
| [0009](0009-ship-nginx-logs-to-loki.md) | Fluent Bit sidecars and indexed access records | [Harbour manifests](../base/harbour), [gateway manifests](../base/egress-gateway), [operations](../docs/operations.md#logs-and-grafana). |
| [0010](0010-board-constants-and-computed-move-budget.md) | Board constants and move budget | [Board notes](https://github.com/islandawolfe-02/Golden-Fleece-Quest-Services/blob/main/boards/README.md). |
| [0011](0011-new-deploy-repo-for-p5-kustomize-app-of-apps.md) | Separate Kustomize-native deployment repository | [Root Application](../bootstrap/root-app.yaml), [children](../apps), [overlays](../overlays/mac). |
| [0013](0013-extend-the-supplied-source.md) | Owned extensions to the supplied application | [System overview](https://github.com/islandawolfe-02/Golden-Fleece-Quest). |
| [0014](0014-dev-and-test-only-tooling-for-the-services-repo.md) | Backend development/test tooling | [Backend testing guide](https://github.com/islandawolfe-02/Golden-Fleece-Quest-Services/blob/main/docs/testing.md). |
| [0015](0015-mutation-testing-with-stryker-net.md) | Scoped mutation testing | [Mutation evidence](https://github.com/islandawolfe-02/Golden-Fleece-Quest-Services/blob/main/evidence/mutation-survivors.md). |
| [0016](0016-frontend-build-and-test-tooling.md) | Frontend build and browser gates | [Frontend README](https://github.com/islandawolfe-02/Golden-Fleece-Quest-Web). |
| [0017](0017-tooling-and-third-party-images-for-the-deploy-repo.md) | Repository tools and maintained images | [tools.lock](../tools.lock), [image guide](../images/README.md), [scan ledger](../evidence/scan-results.md). |

The project-wide current architecture is in the [overview repository](https://github.com/islandawolfe-02/Golden-Fleece-Quest/blob/main/ARCHITECTURE.md). The root private reference files in an owner's clone are not required public documentation dependencies.
