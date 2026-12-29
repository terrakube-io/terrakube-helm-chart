#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
render() { "${HELM:-helm}" template check . --set api.serviceAccountName=check,api.version=2.35.0,registry.version=2.35.0,executor.version=2.35.0 "$@"; }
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

# Reject each incompatible component independently, including the chart fallback.
for component in api executor registry; do
  for version in "" v2.34.3 2.34.1; do
    if error=$(render --set executor.zeroSecret.enabled=true --set-string "$component.version=$version" 2>&1); then
      echo "Unexpected success for $component.version=$version" >&2
      exit 1
    fi
    [[ $error == *"requires $component.version"* ]]
  done
done

# --reuse-values replaces the new defaults with the previous chart's values.
# 4.7.20 and 4.7.21 shipped identical values.
old=$(mktemp -d)
trap 'rm -rf "$old"' EXIT
valkey_upgrade="$PWD/../../examples/valkey-upgrade.yaml"
cp -R . "$old/chart"
git show terrakube-4.7.20:charts/terrakube/values.yaml > "$old/chart/values.yaml"
if render --is-upgrade -f "$old/chart/values.yaml" >/dev/null 2>&1; then
  echo "Reusing the historical bundled credentials should fail" >&2
  exit 1
fi
managed='valkey.auth.createSecret=false,valkey.auth.usersExistingSecret=cache-credentials'
saved=$(render --is-upgrade -f "$old/chart/values.yaml" -f "$valkey_upgrade" --set "$managed")
[[ $saved == *cache-credentials* && $saved == *check-valkey-access* && $saved != *'+@all'* ]]
cd "$old/chart"
if render --is-upgrade >/dev/null 2>&1; then
  echo "Reusing the historical bundled credentials should fail" >&2
  exit 1
fi
reused=$(render --is-upgrade -f "$valkey_upgrade" --set "$managed")
[[ $reused == *cache-credentials* && $reused == *check-valkey-access* && $reused != *'+@all'* ]]
# Legacy ephemeral workers use an external Redis. Keep the original regression
# checks independent of the bundled credential migration.
render_external() { render --is-upgrade --set api.defaultRedis=false "$@"; }
ephemeral=api.ephemeralExecution.enabled=true
flags='ExecutorEphemeral(AutomountServiceAccountToken|AllowWorkspace(ServiceAccountOverride|ConfigMapOverride|ProxyEnvVars|PvcOverride))'
for mode in false true; do
  upgrade=$(render_external --set "$ephemeral,executor.zeroSecret.enabled=$mode")
  [[ ! $upgrade =~ $flags && $upgrade != *ExecutorBootstrapRefreshLeadSeconds* ]]
  if [[ $mode == true ]]; then
    [[ $upgrade == *ApiTerraformStateImpl* && $upgrade != *terrakube-executor-secrets* ]]
  else
    [[ $upgrade == *terrakube-executor-secrets* ]]
  fi
done
explicit=$(render_external --set "$ephemeral,executor.zeroSecret.enabled=true,executor.zeroSecret.refreshLeadSeconds=0,api.ephemeralExecution.automountServiceAccountToken=false")
[[ $explicit == *'ExecutorBootstrapRefreshLeadSeconds: "0"'* ]]
grep -A1 'name: ExecutorEphemeralAutomountServiceAccountToken' <<< "$explicit" | grep -q 'value: "false"'
