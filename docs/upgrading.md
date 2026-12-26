# Upgrading

Always run `helm repo update` and review the values you override against the [values reference](../charts/terrakube/README.md#values).

## Terrakube API 2.35.0

Upgrade the chart together with the API. Set `api.version=2.35.0` while the
chart still defaults to 2.34.x. Keep the other application versions aligned.
Use one Helm release and API Deployment per database. Disable automatic
downgrades. Never roll back the image alone after the shared job registers.

With `api.oauthMigration.mode=auto`, versioned API images from 2.35.0 use a
one-time verifier Job. For a compatible custom image tag, set the mode to
`enabled`. Never force it for 2.34.x. The verifier image can be mirrored with
`api.oauthMigration.image` and must provide Python 3. The Job uses its own
ServiceAccount, with permission to read the named API Deployment, list
namespace pods and patch one ConfigMap. Allow access to the Kubernetes API.
Keep the ConfigMap's `data.approved` value under verifier control in GitOps.

During rollout the individual OAuth schedules continue. Once all old API pods
are gone, the verifier approves the new pods. Watch for the API log message
`Completed migration to clustered VCS OAuth recovery`. If the Job reaches
its 15-minute deadline, fix the rollout, delete the failed verifier Job and
reapply the release. For a rollback, drain all replicas and start one isolated
2.35.0 API with `api.oauthMigration.mode=disabled` to remove the shared job.
Verify removal before restoring 2.34.x. Follow the
[API rollback guide](https://github.com/terrakube-io/terrakube/blob/2.35.0/docs/contributing/vcs-oauth-recovery.md#manual-rollback-to-234x)
to restore missing schedules through Connect.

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
