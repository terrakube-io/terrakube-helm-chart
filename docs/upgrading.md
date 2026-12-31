# Upgrading

Always run `helm repo update` and review the values you override against the [values reference](../charts/terrakube/README.md#values).

## Unreleased

- [Outbound executors](pull-executors.md) are opt-in. Keep `executor.dispatchMode: PUSH` and `api.pullEnabled: false` until the central API, UI and executor images support pull. Enable zero-secret and per-target FIFO before enabling pull. Drain all runners and reconcile held workspaces before disabling the feature or downgrading.
- Zero-secret executor mode is opt-in and disabled by default (`executor.zeroSecret.enabled: false`), so existing installs upgrade unchanged.
- Before enabling `executor.zeroSecret.enabled: true`, upgrade the API and registry to compatible images and drain legacy jobs.
- When enabling `executor.zeroSecret.enabled: true` together with `api.ephemeralExecution.enabled: true`, the API Role requires `create` permission on Secrets in the release namespace (handled automatically by `templates/rbac-api.yaml`).

MCP is disabled by default. Existing installations need no changes. To enable it, deploy an API image
with MCP support and register the broker callback on your Dex client. Use `https://<api-host>/mcp-oauth/callback`
or `https://<shared-host>/api/mcp-oauth/callback` for [single-domain deployments](ingress.md#single-domain-deployment-experimental).
Create a dedicated Secret with a `McpSecret` key containing a base64 encoding of at least 32 random bytes.
Set `api.mcp.existingSecret` to its name and `api.mcp.enabled` to `true`. Keep the key stable across restarts
and replicas. Replacing it invalidates existing registrations and grants.

When switching to `api.mcp.enabled=true`, remove `McpEnabled`, `McpSecret` and
`McpMetadataUrls` from `api.env` in the same upgrade. Move any metadata URLs to
`api.mcp.metadataUrls`. With `api.mcp.enabled=false`, the chart preserves manual entries.

### Upgrading an MCP preview

The API derives separate signing and grant encryption keys from the existing `McpSecret`. No additional Secret or chart value is required. Keep the current Secret when upgrading.

1. **Disable MCP on the current API image.** Set `api.mcp.enabled=false`. This leaves manual settings intact. Check `api.env` and every ConfigMap and Secret listed in `api.configMaps` and `api.secrets` (`envFrom`). Remove `McpEnabled` or set it to `"false"` in every source that enables it. If you cannot change a shared source, set a single explicit override in `api.env` for the duration of the upgrade or rollback. Preserve any unrelated entries.

   ```yaml
   api:
     mcp:
       enabled: false
     env:
       - name: McpEnabled
         value: "false"
   ```

2. **Restart and verify before migration.** Stop any external API replicas. Apply the settings without changing the image. If only an external ConfigMap or Secret changed, restart the Deployment with `kubectl rollout restart deployment/terrakube-api -n <namespace>` so the Pods reload their environment. Wait for `kubectl rollout status deployment/terrakube-api -n <namespace>` to succeed. Verify MCP is disabled on every replica before continuing.
3. Upgrade the API with MCP still disabled. A one-time database change deletes pre-v2 MCP grants and registrations. Other Terrakube credentials are unaffected.
4. Once every replica runs the new image, enable MCP again. When switching to chart-managed settings, remove the temporary override and all three manual MCP entries from `api.env` in the same upgrade. Clients must register again and sign in. For Codex, run `codex mcp logout terrakube` and then `codex mcp login terrakube`.

**Before rollback**, repeat steps 1 and 2 and wait for the rollout to finish. Check the target revision's `api.env`, `api.configMaps` and `api.secrets` as well. If that revision would enable MCP, deploy the old image with the disabled settings instead of restoring that revision. Keep MCP disabled on the old preview build. A rollback cannot restore deleted grants. Re-enable MCP only after all replicas are back on the current version.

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
