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

## Provider mirror for runs

Upgrade the API, registry and executor together to 2.35.0 or later before enabling the mirror. If the chart still defaults to 2.34.x, pin the component versions as described in the [upgrade guide](upgrading.md). Upload the providers you need or configure pull-through caching on the registry. See the [registry mirror guide](https://github.com/terrakube-io/terrakube/blob/main/docs/ops/registry-provider-mirror.md).

The registry and executor images through `2.35.0-beta.7` lack the [mirror installation fixes](https://github.com/terrakube-io/terrakube/pull/4315). This includes the `-alpaquita` variants and any locally retained `-arm` tags. Use a build containing those fixes for pre-release testing. The chart checks the executor image even when only ephemeral workers are enabled.

The executor writes a `provider_installation` block for the run's organization into its CLI configuration. Terraform and OpenTofu use the same registry credentials as private modules.

```yaml
executor:
  properties:
    providerMirror:
      enabled: true
      # only: true
```

With `only: false`, the CLI checks both the mirror and the origin for available versions, even when the mirror has the package. Set `only: true` to omit direct installation. A provider published to Terrakube's private registry must also be mirrored to work in that mode. An unreachable mirror fails `init` in either mode. Test a fresh install on every worker platform before switching to mirror-only installation.

The default base is `https://<ingress.registry.domain>`, or `<public URL>/api/private-registry` with single-domain ingress. For a custom base path set `executor.properties.providerMirror.registryUrl` to an HTTPS URL on that same host and port, for example `https://registry.example.com/team-a/providers`. Use only ASCII letters, digits, `.`, `_`, `~` and `-` in each path segment. A trailing slash is optional. Empty segments, `.` and `..` segments, percent encoding, credentials, queries and fragments are unsupported. The executor appends the mirror endpoint and organization.

The chart appends the `terrakube-executor-mirror` ConfigMap to persistent workers and to the API's list of ConfigMaps for new ephemeral Jobs. Custom ConfigMaps retain their order and must still supply the matching registry domain or public URL and worker settings. If `api.ephemeralExecution.configMapName` has no nonblank names, the chart also supplies `terrakube-executor-config`. For legacy workers with `executor.enabled: false`, put the name of an existing Secret in the `api.ephemeralExecution.secretName` list. Zero-secret workers do not need this Secret.

Keep the mirror configuration under operator control. Do not add these settings to workspace variables or to `EPHEMERAL_JOB_ENV_VARS`.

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
