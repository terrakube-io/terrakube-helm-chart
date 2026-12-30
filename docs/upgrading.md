# Upgrading

Always run `helm repo update` and review the values you override against the [values reference](../charts/terrakube/README.md#values).

## Unreleased

- Review [bundled Valkey migration](#bundled-valkey-migration) before upgrading from 4.7.x.
- Zero-secret executor mode is opt-in and disabled by default (`executor.zeroSecret.enabled: false`).
- Before enabling `executor.zeroSecret.enabled: true`, upgrade the API and registry to compatible images and drain legacy jobs.
- When enabling `executor.zeroSecret.enabled: true` together with `api.ephemeralExecution.enabled: true`, the API Role requires `create` permission on Secrets in the release namespace (handled automatically by `templates/rbac-api.yaml`).

## Bundled Valkey migration

If staying on external Redis (`api.defaultRedis=false`), keep your configured
`api.properties.redisPort` and skip this section.

Bundled Valkey requires port 6379 for its listener and health probes. Remove
any custom `valkey.service.port` or pass `--set valkey.service.port=6379`
when reusing saved values.

Drain running jobs and plan a short interruption while Valkey and its clients
switch credentials.
Legacy ephemeral jobs lack release labels. Disable ephemeral execution, enable
zero-secret mode on compatible images, or use external Redis before upgrading.
Check that your network plugin enforces NetworkPolicy and review
`valkeyNetworkPolicy.extraIngress` for trusted clients.

Remove old ACL overrides and inline passwords. With current chart defaults,
Helm checks ownership of the old Valkey Secret and generates a new password on
the first live upgrade. Subsequent upgrades preserve it. For GitOps or offline
rendering use an [existing Secret](configuration.md#bundled-valkey-credentials-and-network-access).

**Switching from external Redis**. Back up any data you need first. The chart
does not copy data from external Redis. Check any existing
`valkey.dataStorage.persistentVolumeClaimName` and retained replica claims for
old data before enabling Valkey. Use fresh storage if you need an empty instance.
For the first live upgrade set `api.defaultRedis=true` and
`valkey.auth.initializeOnUpgrade=true`.
On the next upgrade, explicitly set `valkey.auth.initializeOnUpgrade=false`.
When using `--reuse-values`, pass `--set valkey.auth.initializeOnUpgrade=false`
on that upgrade. Removing it from a values file alone leaves the saved opt-in
in place.

Helm checks the previous release's API or executor ConfigMap and requires the
target Service and workload names to be free.
An existing generated Secret still takes precedence. Restore a lost Secret from
backup before retrying an upgrade.

**Replicas**. For operator-managed credentials, add the separate
[replication key](configuration.md#bundled-valkey-credentials-and-network-access)
before upgrading. Verify `master_link_status:up` in `INFO replication` on each
replica before resuming jobs.

If reusing 4.7.x values, apply the [migration overlay](../examples/valkey-upgrade.yaml)
from the same checkout. It clears the old inline password and supplies the new
ACL and Secret settings. Put it after any saved values file. Reapply any
external Secret settings last. A bare `--reuse-values` with the old defaults
fails validation to prevent reinstating the old credentials.

```sh
helm upgrade "$RELEASE" ./charts/terrakube -n "$NAMESPACE" \
  --reuse-values -f examples/valkey-upgrade.yaml --wait
```

Check Redis health on the API and any persistent executor using Valkey before
reopening traffic. Pod readiness alone does not exercise the `INFO` command.
Retain the previous values and Secrets for rollback. A chart-only rollback to
4.7.x restores the old credential. The generated Secret is kept for a later
upgrade. Delete unused Secrets after the rollback window. If you also changed
the API version, follow the recovery steps below before attempting rollback.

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
