#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
render() { "${HELM:-helm}" template check . --set api.serviceAccountName=check "$@"; }
for empty in true false; do
  legacy=$(render --set executor.emptyDirSecret=$empty)
  [[ $legacy == *terrakube-executor-secrets* ]]
  for enabled in true false; do
    result=$(render --set executor.zeroSecret.enabled=true,executor.enabled=$enabled,executor.emptyDirSecret=$empty,api.ephemeralExecution.enabled=true,executor.existingSecret=true)
    [[ $result != *terrakube-executor-secrets* && $result == *ExecutorEphemeralConfigMap* && $result == *ApiTerraformStateImpl* && $result == *'resources: ["secrets"]'* ]]
  done
done
persistent=$(render --set executor.zeroSecret.enabled=true,security.caCerts.cert=dummy)
[[ $persistent != *terrakube-executor-secrets* && $persistent == *terrakube-ca-secrets* && $persistent != *'resources: ["secrets"]'* ]]
for override in 'executor.volumes[0].secret.secretName=terrakube-executor-secrets' 'executor.volumes[0].projected.sources[0].secret.name=terrakube-executor-secrets' 'executor.env[0].name=InternalSecret' 'api.env[0].name=ExecutorBootstrapAuthEnabled' 'executor.initContainers[0].envFrom[0].secretRef.name=terrakube-executor-secrets'; do
  if render --set executor.zeroSecret.enabled=true --set "$override" >/dev/null 2>&1; then exit 1; fi
done
for flag in --set --set-string; do
  mixed=$(render --set executor.zeroSecret.enabled=true,api.ephemeralExecution.enabled=true,api.executorGateway.BinaryCacheWarmDays=0,api.executorGateway.BinaryCacheTrustExisting=false "$flag" api.ephemeralExecution.backoffLimit=0)
  [[ $mixed == *'BinaryCacheWarmDays: "0"'* && $mixed == *'BinaryCacheTrustExisting: "false"'* && $mixed == *'ExecutorEphemeralBackoffLimit'* ]]
done
# Helm can parse large numeric overrides as floats. Spring requires decimal integers.
limits=$(render --set executor.zeroSecret.enabled=true --set api.executorGateway.BinaryCacheMaxArchiveBytes=268435456)
[[ $limits == *'BinaryCacheMaxArchiveBytes: "268435456"'* && $limits == *'ExecutorStorageMaxArtifactBytes: "536870912"'* ]]
