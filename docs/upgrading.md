# Upgrading

Always run `helm repo update` and review the values you override against the [values reference](../charts/terrakube/README.md#values).

## Unreleased

- Zero-secret executor mode is opt-in and disabled by default (`executor.zeroSecret.enabled: false`), so existing installs upgrade unchanged.
- Before enabling `executor.zeroSecret.enabled: true`, upgrade the API and registry to compatible images and drain legacy jobs.
- When enabling `executor.zeroSecret.enabled: true` together with `api.ephemeralExecution.enabled: true`, the API Role requires `create` permission on Secrets in the release namespace (handled automatically by `templates/rbac-api.yaml`).

## Terrakube 2.34.4

For an upgrade from 2.34.3, keep your current hostnames and leave `ingress.singleDomain.enabled` and `executor.zeroSecret.enabled` off. Zero-secret execution requires compatible API, registry and executor images from 2.35 or later. The experimental single-domain option requires a core version that supports `TerrakubePublicUrl`.

Explicit image versions take precedence over `appVersion`. If you pin images, update `api.version`, `executor.version`, `registry.version` and `ui.version` together. Check the executor image on a new Kubernetes Job if you use ephemeral execution.

Check GitHub webhook delivery after upgrading. New and replacement hooks verify TLS by default. If you used `latest`, check the running version first. Do not downgrade a database that has already run 2.35. See the [2.34.4 release notes](https://github.com/terrakube-io/terrakube/releases/tag/2.34.4).

## 4.7.18

- The init container restart policy is configurable with `executor.initRestartPolicy`. `Always` uses a native sidecar on Kubernetes 1.29+.

## 4.7.16

- Executor secrets are loaded through an in-memory `emptyDir` by default (`executor.emptyDirSecret: true`). This needs executor image 2.34.0 or later. Set the executor and API versions together.

## 4.7.0

- Bitnami Redis is replaced by the Valkey chart. The `redis` values block is now `valkey`.
- The default Redis password moved from `redis.auth.password` to `valkey.auth.aclUsers.default.password`.
- The Redis service name changed from `<release>-redis-master` to `<release>-valkey`. Update anything that connects to the bundled Redis directly.
- External Redis (`api.defaultRedis: false`) is unchanged.

## 2.0.0

- Authentication uses Dex. It needs Terrakube 2.6.0 or later. Values from earlier chart versions are not compatible.
