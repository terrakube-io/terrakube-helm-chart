{{- define "terrakube.pullClient" -}}
- name: pull-{{ .role }}
  image: {{ .root.Values.executor.image }}:{{ default .root.Chart.AppVersion .root.Values.executor.version }}
  env:
    - name: ExecutorPullRole
      value: {{ .role | quote }}
    - name: AzBuilderApiUrl
      value: {{ .root.Values.executor.apiServiceUrl | quote }}
    {{- if .root.Values.security.caCerts }}
    - name: SERVICE_BINDING_ROOT
      value: /mnt/platform/bindings
    {{- end }}
  volumeMounts:
    - name: pull-id
      mountPath: /run/terrakube-id
    {{- if eq .role "register" }}
    - name: pull-enroll
      mountPath: /run/terrakube-enroll
      readOnly: true
    {{- else }}
    - name: pull-work
      mountPath: /run/terrakube-work
    {{- end }}
    {{- if .root.Values.security.caCerts }}
    - name: ca-certs
      mountPath: /mnt/platform/bindings/ca-certificates
      readOnly: true
    {{- end }}
  securityContext:
    allowPrivilegeEscalation: false
    runAsNonRoot: true
    capabilities:
      drop: ["ALL"]
{{- end }}
