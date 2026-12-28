# Upgrading

Always run `helm repo update` and review the values you override against the [values reference](../charts/terrakube/README.md#values).

## Unreleased

- Zero-secret executor mode is opt-in and disabled by default (`executor.zeroSecret.enabled: false`), so existing installs upgrade unchanged.
- Before enabling `executor.zeroSecret.enabled: true`, upgrade the API and registry to compatible images and drain legacy jobs.
- When enabling `executor.zeroSecret.enabled: true` together with `api.ephemeralExecution.enabled: true`, the API Role requires `create` permission on Secrets in the release namespace (handled automatically by `templates/rbac-api.yaml`).

MCP is disabled by default. Existing installations need no changes. To enable it, deploy an API image
with MCP support and register the broker callback on your Dex client. Use `https://<api-host>/mcp-oauth/callback`
or `https://<shared-host>/api/mcp-oauth/callback` for [single-domain deployments](ingress.md#single-domain-deployment-experimental).
Create a dedicated Secret with a `McpSecret` key containing a base64 encoding of at least 32 random bytes.
Set `api.mcp.existingSecret` to its name and `api.mcp.enabled` to `true`. Keep the key stable across restarts
and replicas. Replacing it invalidates existing registrations and grants.

### Upgrading an MCP preview

The API derives separate signing and grant encryption keys from the existing `McpSecret`. No additional Secret or chart value is required. Keep the current Secret when upgrading.

1. Set `api.mcp.enabled=false` on the old deployment and wait for all API replicas to finish rolling out. This stops old grant writers.
2. Upgrade the API with MCP still disabled. A one-time database change deletes pre-v2 MCP grants and registrations. Other Terrakube credentials are unaffected.
3. Once every replica runs the new image, enable MCP again. Clients must register again and sign in. For Codex, run `codex mcp logout terrakube` and then `codex mcp login terrakube`.

Before rollback, disable MCP and wait for the rollout. Keep it disabled on the old preview build. A rollback cannot restore deleted grants. Re-enable MCP only after all replicas are back on the current version.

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
