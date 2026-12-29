{{/*
Expand the name of the chart.
*/}}
{{- define "terrakube.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Create a default fully qualified app name.
We truncate at 63 chars because some Kubernetes name fields are limited to this (by the DNS naming spec).
If release name contains chart name it will be used as a full name.
*/}}
{{- define "terrakube.fullname" -}}
{{- if .Values.fullnameOverride }}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- $name := default .Chart.Name .Values.nameOverride }}
{{- if contains $name .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}
{{- end }}

{{/*
Match the vendored Valkey chart's fullname calculation. Keep this in sync with
valkey/templates/_helpers.tpl because parent templates must reference resources
created by the dependency.
*/}}
{{- define "terrakube.valkeyFullname" -}}
{{- if .Values.valkey.fullnameOverride }}
{{- .Values.valkey.fullnameOverride | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- $name := default "valkey" .Values.valkey.nameOverride }}
{{- if contains $name .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}
{{- end }}

{{/*
The upstream 0.9.4 dependency reads usersExistingSecret as a literal string.
Resolve the release marker at its fullname entry point, before it emits the
Secret reference in either workload. Never evaluate user input as a template.
The marker is deliberately not a Kubernetes name. A dependency change must
fail the packaged chart tests rather than fall back to a shared Secret.
*/}}
{{- define "valkey.fullname" -}}
{{- $ctx := dict "Values" (dict "valkey" .Values) "Release" .Release -}}
{{- $name := include "terrakube.valkeyFullname" $ctx -}}
{{- if and .Values.auth.createSecret (eq .Values.auth.usersExistingSecret "@release") -}}
{{- $_ := set .Values.auth "usersExistingSecret" (printf "%s-credentials" $name) -}}
{{- end -}}
{{- if and .Values.auth.enabled (hasKey .Values.auth "createSecret") -}}
{{- /* The dependency writes every configured ACL identity. Standalone pods must never
       obtain a replication grant or require the extra credential. */ -}}
{{- if not .Values.replica.enabled -}}
{{- $_ := unset .Values.auth.aclUsers "replica" -}}
{{- end -}}
{{- $check := include "terrakube.valkeyCredentialCheck" . | fromYaml -}}
{{- $extra := .Values.extraInitContainers | default list -}}
{{- if not (has $check $extra) -}}
{{- $_ := set .Values "extraInitContainers" (prepend $extra $check) -}}
{{- end -}}
{{- end -}}
{{- $name -}}
{{- end }}

{{/*
The upstream init script accepts an empty file. Check both the mounted key
and the ACL it actually generated before allowing the server to start.
*/}}
{{- define "terrakube.valkeyCredentialCheck" -}}
name: check-valkey-credential
image: {{ include "valkey.image" . | quote }}
imagePullPolicy: {{ .Values.image.pullPolicy }}
securityContext:
  {{- toYaml .Values.securityContext | nindent 2 }}
command:
  - sh
  - -ec
  - |
    password=$(cat /valkey-users-secret/TerrakubeRedisPassword)
    test -n "$password" || { echo "Empty Valkey credential" >&2; exit 1; }
    digest=$(sha256sum /valkey-users-secret/TerrakubeRedisPassword | cut -d ' ' -f 1)
    grep -Fq "user default on #$digest " /etc/valkey/users.acl
    {{- if .Values.replica.enabled }}
    replica=$(cat /valkey-users-secret/TerrakubeValkeyReplicationPassword)
    case "$replica" in
      ""|*[!A-Za-z0-9._+=/-]*) echo "Invalid Valkey replication credential" >&2; exit 1 ;;
    esac
    test "$replica" != "$password" || { echo "Valkey credentials must differ" >&2; exit 1; }
    digest=$(sha256sum /valkey-users-secret/TerrakubeValkeyReplicationPassword | cut -d ' ' -f 1)
    grep -Fq "user replica on #$digest " /etc/valkey/users.acl
    {{- end }}
volumeMounts:
  - name: valkey-users-secret
    mountPath: /valkey-users-secret
    readOnly: true
  - name: valkey-acl
    mountPath: /etc/valkey
    readOnly: true
{{- end }}

{{- define "terrakube.valkeySecretName" -}}
{{- if eq .Values.valkey.auth.usersExistingSecret "@release" -}}
{{- printf "%s-credentials" (include "terrakube.valkeyFullname" .) -}}
{{- else -}}
{{- .Values.valkey.auth.usersExistingSecret -}}
{{- end -}}
{{- end }}

{{- define "terrakube.valkeyPasswordEnv" -}}
- name: TerrakubeRedisPassword
  valueFrom:
    secretKeyRef:
      name: {{ include "terrakube.valkeySecretName" . | quote }}
      key: TerrakubeRedisPassword
{{- end }}

{{/*
Valkey applies rules from left to right. After removing administrative and
dangerous commands, allow only INFO for Spring Boot's Redis health check.
*/}}
{{- define "terrakube.valkeyPermissions" -}}
~* &* +@read +@write +@connection +@transaction +@scripting +@pubsub -@admin -@dangerous +info
{{- end }}

{{/*
Create chart name and version as used by the chart label.
*/}}
{{- define "terrakube.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Common labels
*/}}
{{- define "terrakube.labels" -}}
helm.sh/chart: {{ include "terrakube.chart" . }}
{{ include "terrakube.selectorLabels" . }}
{{- if .Chart.AppVersion }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
{{- end }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end }}

{{/*
Selector labels
*/}}
{{- define "terrakube.selectorLabels" -}}
app.kubernetes.io/name: {{ include "terrakube.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
API labels
*/}}
{{- define "terrakube-api.labels" -}}
app.kubernetes.io/component: terrakube-api
{{ include "terrakube.selectorLabels" . }}
{{- end }}

{{/*
Executor labels
*/}}
{{- define "terrakube-executor.labels" -}}
app.kubernetes.io/component: terrakube-executor
{{ include "terrakube.selectorLabels" . }}
{{- end }}

{{/*
OpenLDAP labels
*/}}
{{- define "terrakube-openldap.labels" -}}
app.kubernetes.io/component: terrakube-openldap
{{ include "terrakube.selectorLabels" . }}
{{- end }}

{{/*
Registry labels
*/}}
{{- define "terrakube-registry.labels" -}}
app.kubernetes.io/component: terrakube-registry
{{ include "terrakube.selectorLabels" . }}
{{- end }}

{{/*
UI labels
*/}}
{{- define "terrakube-ui.labels" -}}
app.kubernetes.io/component: terrakube-ui
{{ include "terrakube.selectorLabels" . }}
{{- end }}
{{/*
Single-domain deployment: public URL of the shared host, e.g. https://terrakube.example.com.
*/}}
{{- define "terrakube.publicUrl" -}}
{{- if .Values.ingress.singleDomain.useTls }}https{{ else }}http{{ end }}://{{ .Values.ingress.singleDomain.domain }}{{- if .Values.ingress.singleDomain.port }}:{{ .Values.ingress.singleDomain.port }}{{- end }}
{{- end }}

{{/*
True when single-domain mode is on; per-component ingresses and routes are then skipped.
*/}}
{{- define "terrakube.singleDomain" -}}
{{- if and .Values.ingress.singleDomain .Values.ingress.singleDomain.enabled }}true{{ end }}
{{- end }}
