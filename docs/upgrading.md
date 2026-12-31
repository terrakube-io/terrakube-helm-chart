# Upgrading

Always run `helm repo update` and review the values you override against the [values reference](../charts/terrakube/README.md#values).

## Unreleased

### API upgrade from 2.34.x to 2.35.0 or later

Plan API downtime. Disable automatic rollback in Helm and GitOps. Once the
new API starts, **do not restart 2.34.x against the upgraded database**.

#### Check existing workspaces

Back up Terraform or OpenTofu state for the Terrakube provider. Record
workspace IDs, project assignments and a clean plan. Review
[pool assignments and collection priorities](https://github.com/terrakube-io/terrakube/blob/710f6b656bf4d8651957aefadceef5504deb6e05/docs/ops/execution-settings.md).
An effective agent pool takes precedence over ephemeral execution.

Review workspace and inherited variables **before upgrading the API**.
Legacy and zero-secret ephemeral Jobs can fail before a pod starts.
Set `api.serviceAccountName` when `api.ephemeralExecution.enabled=true`.
Check these settings under `api.ephemeralExecution`.

- For `EPHEMERAL_CONFIG_ENVFROM_CONFIG_MAP`, list each workspace-selected
  map in `allowedConfigMaps` and its permitted keys in `allowedJobEnvVars`.
  An empty key list rejects the Job. Only approved keys are projected.
  Reserve `configMapName` for operator-controlled maps whose entire contents
  are trusted as environment variables.
- For `EPHEMERAL_JOB_ENV_VARS`, remove obsolete entries and approve only
  required names in `allowedJobEnvVars`. Unapproved names reject the Job.
  Reserved settings such as `PATH` and `SERVICE_BINDING_ROOT` remain blocked.
- For the read-only `/mnt/platform/bindings/ca-certificates` mount,
  list the map named by `EPHEMERAL_CONFIG_MAP_NAME` in `allowedConfigMaps`. Set
  `trustedCaConfigMap` to that same name. A path entry alone cannot grant
  this exception. Check [other mount paths and example values](https://github.com/terrakube-io/terrakube/blob/710f6b656bf4d8651957aefadceef5504deb6e05/docs/ops/zero-secret-executor.md#upgrade-compatibility-for-ephemeral-jobs).

#### Upgrade and verify

1. Pause submissions, scheduled runs, autoscaling and GitOps. Drain jobs,
   then stop all API replicas and other writers. Back up PostgreSQL including
   Quartz, all storage buckets and the cache at the same point. Save object
   versions and checksums, Liquibase history and an inventory of Quartz
   jobs and triggers with the backup. Test the restore. Securely retain
   the old chart, values, images, configuration and keys.
2. Prepare the target chart and values. Record the desired replica counts
   for the API, registry and persistent executor. Pin compatible `api.version`,
   `registry.version`, `executor.version` and `ui.version`. Verify the rendered
   images and confirm the API strategy is `Recreate`. The default
   `api.deploymentStrategy=auto` selects it for 2.35 and later versions,
   including prereleases, and for unrecognized tags. For custom builds
   tagged as older versions, set `api.deploymentStrategy=Recreate`.
   Use one API Deployment per database. Confirm every old API pod,
   including external replicas, has exited before 2.35 starts. Keep
   `executor.zeroSecret.enabled=false` during migration. If the bundled
   Valkey policy requires zero-secret workers, temporarily set
   `api.ephemeralExecution.enabled=false` and keep submissions paused.
   Re-enable ephemeral execution after the separate zero-secret rollout.
3. **Stage the upgrade if replacing bundled Valkey.** If keeping external
   Redis (`api.defaultRedis=false`), retain its host and port and skip this
   step. Apply the target chart and values with
   `--set-string api.replicaCount=0,registry.replicaCount=0,executor.replicaCount=0`.
   Leave the components' `enabled` settings unchanged. Helm's `--wait` cannot
   order startup. Wait for the old Valkey pod to exit. Check the EndpointSlices
   of the primary Service named by `TerrakubeRedisHostname` in the API ConfigMap.
   The replacement pod must be its only ready backend. Confirm an authenticated
   `PING` and `INFO` with the application credential before starting clients.
4. Start the API with the prepared chart and values. If you staged the
   upgrade, use the same settings, clear any one-time initialization flags
   and explicitly restore all three recorded counts with `--set-string`.
   Otherwise `--reuse-values` retains the zeros.
   Check readiness, Liquibase and the API log for
   `Completed migration to clustered VCS OAuth recovery`.
   If the scan stalls, check Redis and PostgreSQL. Verify OAuth renewal,
   callback URLs and automatic discovery of a new test module tag.
5. Test login with an authorized and a restricted user. Verify the expected
   access and denials. In a disposable workspace, test state reads, locking,
   a saved plan, approval and apply. Verify running images on each
   component and each pool in use. For ephemeral workers, check a fresh
   Job after re-enabling them, before returning that pool to service. Compare
   workspace IDs and assignments. Require a clean provider plan
   before changing the default project. Resume traffic and automation only
   after checks pass.

For later compatible upgrades, `api.deploymentStrategy=RollingUpdate` avoids
the downtime from `auto`. Enable [zero-secret execution](https://github.com/terrakube-io/terrakube/blob/710f6b656bf4d8651957aefadceef5504deb6e05/docs/ops/zero-secret-executor.md#rollout)
separately after draining legacy jobs. When both zero-secret and ephemeral
execution are enabled, the chart grants the API permission to create Secrets
in the release namespace.

#### Recover 2.34.x

The API can apply Liquibase changesets and register Quartz jobs before it
becomes ready. A Helm rollback cannot undo those writes. Do not retry with
2.34.x against that database. Setting `IO_TERRAKUBE_VCS_RECOVERY_ENABLED=false`
only removes the shared OAuth job. The old API cannot load
`WorkspaceDriftEvaluationJob` or `RepoWebhookOrphanSweepJob`.
Do not delete Quartz rows by hand.

1. Pause GitOps, autoscaling, scheduled runs and new submissions. Drain
   jobs and workers, then stop every API replica and other writers. Take
   a second matched backup.
   Reconcile later writes, infrastructure changes, rotated credentials,
   state lineage, serials and locks. Keep the old API stopped if you lack
   a consistent backup or cannot reconcile changes.
2. Restore the database including Quartz, buckets and deployment configuration
   from the same pre-upgrade point in isolation. Use a fresh, isolated Redis
   or Valkey instance. Recover any required durable entries separately without
   replaying leases or queued work. Keep the original Quartz scheduler name.
   Verify restored objects against the recorded versions and hashes. Stop
   if contents, migration history, job classes or triggers differ from the
   backup.
3. Start the old deployment in isolation. Reconnect only affected VCS
   connections that require reauthorization. Confirm OAuth renewal before
   testing module discovery with a new tag. Repeat the access, image,
   job and provider checks before reopening traffic.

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
