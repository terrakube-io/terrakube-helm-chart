# Upgrading

Always run `helm repo update` and review the values you override against the [values reference](../charts/terrakube/README.md#values).

## Unreleased

- Upgrading rotates the historical bundled Valkey password to a release-specific generated Secret. Online Helm upgrades recognize the release's legacy Valkey Secret; offline or GitOps upgrades must set `valkey.auth.createSecret=false` and pre-create `valkey.auth.usersExistingSecret` with the `TerrakubeRedisPassword` key.
- Generated credentials are preserved through upgrades and the Secret is retained for rollback. A fresh install refuses to reuse a retained Secret. After a successful rollback window, delete credentials that are no longer referenced.
- The bundled Valkey ACL is fixed and deny-last. Remove overrides for `password`, `permissions`, `aclConfig` or additional ACL users before upgrading.
- The bundled Valkey is ingress-isolated to this release's API, persistent legacy executor and Valkey pods. Add only trusted clients or metrics collectors to `valkeyNetworkPolicy.extraIngress` before upgrading.
- Legacy ephemeral execution with bundled Valkey now fails validation because those jobs lack release-specific labels. Migrate compatible components to zero-secret mode, disable ephemeral execution, or move to independently isolated external Redis first.
- Rotate by creating a new externally managed Secret name and upgrading all Valkey consumers together. Keep the old Secret and values for rollback, then remove them after verification.
- Zero-secret executor mode is opt-in and disabled by default (`executor.zeroSecret.enabled: false`), so existing installs upgrade unchanged.
- Before enabling `executor.zeroSecret.enabled: true`, upgrade the API and registry to compatible images and drain legacy jobs.
- When enabling `executor.zeroSecret.enabled: true` together with `api.ephemeralExecution.enabled: true`, the API Role requires `create` permission on Secrets in the release namespace (handled automatically by `templates/rbac-api.yaml`).

## API upgrade from 2.34.x to 2.35.0 or later

Plan brief API downtime. Deploy this chart with the new API image in the same
upgrade. While the chart defaults to 2.34.x, set `api.version=2.35.0` and
align the other component versions. Disable automatic rollback to 2.34.x.
Keep one API Deployment per database and stop any external API replicas.

With `api.deploymentStrategy=auto`, API versions before 2.35.0 retain the
Kubernetes default. Newer versions and unrecognized image tags use
`Recreate`. For a custom build with a legacy version number, explicitly set
`api.deploymentStrategy=Recreate`. Check the rendered API Deployment before
upgrading. Kubernetes must terminate the old API pods before the first new
pod registers a Quartz class that older releases cannot load.

The API keeps individual schedules until the shared job successfully scans
the database. Check Redis and database connectivity if the switch stalls.
Once the API logs `Completed migration to clustered VCS OAuth recovery`,
set `api.deploymentStrategy=RollingUpdate` for future upgrades between
compatible versions. With `auto`, later API pod template changes still use
`Recreate`. Other components keep their previous strategies.

For a downgrade, stop all API workers and remove the shared Quartz job with
one isolated 2.35.0 replica using `IO_TERRAKUBE_VCS_RECOVERY_ENABLED=false`.
Verify removal before starting 2.34.x. Follow the
[API rollback guide](https://github.com/terrakube-io/terrakube/blob/2.35.0/docs/contributing/vcs-oauth-recovery.md#manual-rollback-to-234x)
to restore affected schedules using Connect.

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
