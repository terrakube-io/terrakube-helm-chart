# Configuration

## Node affinity, nodeSelector, taints and tolerations

The API, Registry, Executor and UI support using affinity, taints and tolerations. Use the following examples as reference:

### Example: API

```yaml
api:
  enabled: true
  replicaCount: "1"
  serviceType: "ClusterIP"
  resources:
    limits:
      cpu: 500m
      memory: 1024Mi
    requests:
      cpu: 200m
      memory: 256Mi
  tolerations: # OPTIONAL
  - key: "key1"
    operator: "Equal"
    value: "value1"
    effect: "NoSchedule"
  nodeSelector: # OPTIONAL
    disktype: ssd
  affinity:  # OPTIONAL
    nodeAffinity:
      requiredDuringSchedulingIgnoredDuringExecution:
        nodeSelectorTerms:
        - matchExpressions:
          - key: name
            operator: In
            values:
            - terrakube
  properties:
    databaseType: "POSTGRESQL"
```

## Custom CA certificates at runtime

Add custom CA certificates to the Terrakube components:

Example property ***security.caCerts***

```yaml
security:
  .....
  caCerts:
    terrakubeDemo1.pem: |
      -----BEGIN CERTIFICATE-----

      CERTIFICATE DATA

      -----END CERTIFICATE-----
    terrakubeDemo2.pem: |
      -----BEGIN CERTIFICATE-----

      CERTIFICATE DATA

      -----END CERTIFICATE-----
  ....
```

Terrakube components configuration with custom CA certificates:

```yaml
## API properties
api:
  enabled: true
  replicaCount: "1"
  serviceType: "ClusterIP"
  env:
  - name: SERVICE_BINDING_ROOT
    value: /mnt/platform/bindings
  volumes:
    - name: ca-certs
      secret:
        secretName: terrakube-ca-secrets
        items:
        - key: "terrakubeDemo1.pem"
          path: "terrakubeDemo1.pem"
        - key: "terrakubeDemo2.pem"
          path: "terrakubeDemo2.pem"
        - key: "type"
          path: "type"
  volumeMounts:
  - name: ca-certs
    mountPath: /mnt/platform/bindings/ca-certificates
    readOnly: true
  properties:
    databaseType: "POSTGRESQL"


## Executor properties
executor:
  enabled: true
  replicaCount: "1"
  serviceType: "ClusterIP"
  env:
  - name: SERVICE_BINDING_ROOT
    value: /mnt/platform/bindings
  volumes:
    - name: ca-certs
      secret:
        secretName: terrakube-ca-secrets
        items:
        - key: "terrakubeDemo1.pem"
          path: "terrakubeDemo1.pem"
        - key: "terrakubeDemo2.pem"
          path: "terrakubeDemo2.pem"
        - key: "type"
          path: "type"
  volumeMounts:
  - name: ca-certs
    mountPath: /mnt/platform/bindings/ca-certificates
    readOnly: true
  properties:
    toolsRepository: "https://github.com/terrakube-io/terrakube-extensions"
    toolsBranch: "main"

## Registry properties
registry:
  enabled: true
  replicaCount: "1"
  serviceType: "ClusterIP"
  env:
  - name: SERVICE_BINDING_ROOT
    value: /mnt/platform/bindings
  volumes:
    - name: ca-certs
      secret:
        secretName: terrakube-ca-secrets
        items:
        - key: "terrakubeDemo1.pem"
          path: "terrakubeDemo1.pem"
        - key: "terrakubeDemo2.pem"
          path: "terrakubeDemo2.pem"
        - key: "type"
          path: "type"
  volumeMounts:
  - name: ca-certs
    mountPath: /mnt/platform/bindings/ca-certificates
    readOnly: true
```

If the configuration is correct the pods log will show something like this:

```text
Added 2 additional CA certificate(s) to system truststore
```

## Enable OTEL for Terrakube components

To enable OTEL for Terrakube components use the following configuration example:

```yaml
## API properties
api:
  enabled: true
  replicaCount: "1"
  serviceType: "ClusterIP"
  otel:
    enabled: true
    metrics:
      port: 8081
      host:
    traces:
      type: jaeger # or zipkin
      endpoint: http://jaeger-collector:14268/api/traces


## Executor properties
executor:
  enabled: true
  replicaCount: "1"
  serviceType: "ClusterIP"
  otel:
    enabled: true
    metrics:
      port: 8081
      host:
    traces:
      type: zipkin # or jaeger
      endpoint: zipkin:9411/api/v2/spans

## Registry properties
registry:
  enabled: true
  replicaCount: "1"
  serviceType: "ClusterIP"
  otel:
    enabled: false # or true
    metrics:
      port: 8081
      host:
    traces:
      type: zipkin # or jaeger
      endpoint: zipkin:9411/api/v2/spans
```

## Dynamic credentials

To enable the feature use the following:

```yaml
api:
  dynamicCredentials:
    enabled: true
    publicKey: |
      -----BEGIN PUBLIC KEY-----
      REDACTED
      -----END PUBLIC KEY-----
    privateKey: |
      -----BEGIN PRIVATE KEY-----
      REDACTED
      -----END PRIVATE KEY-----
  volumes:
    - name: dynamic-credentials
      secret:
        secretName: terrakube-dynamic-credentials
        items:
          - key: public-key.pem
            path: public-key.pem
          - key: private-key.pem
            path: private-key.pem
  volumeMounts:
  - name: dynamic-credentials
    mountPath: /etc/terrakube/credentials
    readOnly: true
```

## Bundled Valkey credentials and network access

The default `valkey.auth.usersExistingSecret: "@release"` derives the Secret name
from the Valkey service name, for example `my-release-valkey-credentials`. The
chart generates a 64-character password and retrieves it with `lookup` on
upgrades. An install fails if that Secret already exists. The API and persistent
legacy executor read only the `TerrakubeRedisPassword` key. Use a dedicated
Secret because Valkey mounts the entire Secret.

To manage the credential externally, create the Secret before installation and
disable chart ownership.

```yaml
valkey:
  auth:
    createSecret: false
    usersExistingSecret: my-valkey-credentials
    aclUsers:
      default:
        passwordKey: TerrakubeRedisPassword
```

Use a non-empty `TerrakubeRedisPassword` value without a trailing newline.
An init container checks the credential against the generated ACL before the
server starts. If that check fails, correct the Secret and recreate the pod.
Use managed credentials for offline rendering and GitOps. Upgrades using
generated credentials require live access to the existing Secret.

To run replicas, set `valkey.replica.enabled=true` and choose a
`valkey.replica.persistence.size` for each pod. The chart adds a separate
`replica` identity and generates a second password. For a managed Secret, add a distinct
`TerrakubeValkeyReplicationPassword` key before enabling replicas. Use a long
random value with only letters, digits or `._+=/-` and no trailing newline.
The replica user can run only `PING`, `REPLCONF` and `PSYNC`. Protect this key
and the replica volumes like the full dataset. The replication stream carries
all keys and the upstream chart writes the password into the replica configuration.
Standalone mode omits this user and needs only the application password.

Bundled Valkey listens on 6379 and its health probes use that port. Keep
`valkey.service.port` at 6379. The optional read Service can expose a different
`valkey.replica.service.port` and still target port 6379 on the pods.

The default `valkeyNetworkPolicy` admits port 6379 only from this release's API,
legacy persistent executor and Valkey pods. Its selectors match the dependency's
`app.kubernetes.io/name` and `app.kubernetes.io/instance` labels.
Zero-secret executors do not receive Valkey access.
Add narrowly scoped rules under `valkeyNetworkPolicy.extraIngress` for other trusted
clients or metrics collectors. Clusters need a NetworkPolicy-capable CNI for this
isolation to take effect.

Legacy ephemeral jobs do not expose stable, release-specific pod labels. The chart
therefore rejects `api.ephemeralExecution.enabled=true` with bundled Valkey unless
zero-secret mode is enabled. Before upgrading, either migrate compatible API, registry
and executor images to zero-secret mode, disable ephemeral execution, or use external
Redis protected by an independently managed policy. The chart never falls back to
namespace-wide Valkey ingress.

The application ACL removes administrative and dangerous commands, then allows
only `INFO` from those groups. The API and executor use it for Spring Boot's
Redis health check. Authenticated clients can read server statistics and
version information. The chart rejects inline passwords, extra ACL users,
`aclConfig`, reordered rules and additional grants.

### Rotate an externally managed Valkey Secret

1. Pause GitOps, autoscaling and new submissions. Drain jobs and record the
   API, registry and persistent executor replica counts. Give the replacement
   Secret a new name. Include the application key and, when using replicas,
   the separate replication key.
   Keep the previous Secret and values through the rollback window.
2. Follow the [staged upgrade](upgrading.md#bundled-valkey-migration). Set
   `valkey.auth.createSecret=false` and `valkey.auth.usersExistingSecret` to
   the new name. Hold the three workloads at zero replicas while Valkey
   switches credentials. Helm's `--wait` cannot order startup.
3. Wait for the old primary to exit. Check that the replacement is the only
   ready backend for the primary Service. Verify an authenticated `PING` and
   `INFO` with the new application credential and check that each replica
   reports `master_link_status:up`. Restore the recorded counts explicitly
   with the new Secret still selected. Verify Redis health before resuming
   traffic, jobs and automation.

For a credential-only rollback, repeat the same steps with the previous
Secret. If the 2.35 API has started, keep the old API stopped until
you have reconciled writes and restored the matching pre-upgrade database,
object storage and configuration. A chart rollback alone cannot undo migrations.

## Zero-secret executor

Legacy authentication is the default. Upgrade the API and registry before switching workers. Drain old jobs, then set `executor.zeroSecret.enabled=true` with matching 2.35.0 or later images once available. For custom tags, verify bootstrap support in all three builds before enabling it. Persistent workers omit the legacy Secret even with `emptyDirSecret` enabled. External executor ConfigMaps must supply the same mode settings as the generated one. Remove credential overrides first.

With `api.ephemeralExecution.enabled=true`, the API also needs Secret creation in the release namespace. External RBAC must grant `create` only on Secrets plus the Job permissions from `charts/terrakube/templates/rbac-api.yaml`. Prefer a dedicated namespace. Restrict Pod creation, exec and Secret access. Executor accounts need no extra permissions. Kubernetes collects each claim Secret with its Job. For rollback drain workers and restore legacy credentials before switching modes.

Under `api.ephemeralExecution`, use `allowedConfigMaps` for trusted sources and `allowedConfigMapMountPaths` or `allowedPluginCacheMountPaths` for exact additional destinations. For the read-only CA binding also set `trustedCaConfigMap` to the allowed certificate map. Run `bash charts/terrakube/test-zero-secret.sh` after building chart dependencies.

See the [executor rollout guide](https://github.com/terrakube-io/terrakube/blob/main/docs/ops/zero-secret-executor.md) for the matching application release. Configure cache and token limits under `api.executorGateway`. For example, to rebuild the cache on first use and enable an ephemeral pool alongside the persistent executor, use the following values with compatible images:

```yaml
registry:
  version: "2.35.0"
executor:
  version: "2.35.0"
  zeroSecret:
    enabled: true
api:
  version: "2.35.0"
  serviceAccountName: terrakube-api
  executorGateway:
    BinaryCacheTrustExisting: false
    BinaryCacheWarmDays: 30
  ephemeralExecution:
    enabled: true
    allowedConfigMaps: [worker-ca]
    trustedCaConfigMap: worker-ca
    allowedConfigMapMountPaths: [/opt/project/config]
    allowedJobEnvVars: [PROJECT_SETTING]
```
