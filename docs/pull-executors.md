# Deploy an outbound Agent

Use compatible builds of the chart, API, executor and UI. The sample image tag is a
placeholder. Existing installations default to PUSH.

1. Upgrade the central release with zero-secret execution enabled. Keep per-target
   FIFO enabled. After all components are compatible set `api.pullEnabled=true`.
2. In the organization's Agent settings add a Pull pool, choose its concurrency
   limit and generate an enrollment token. Store it as key `token` of Secret
   `enrollment` in a dedicated namespace. Use a secret manager or a protected file.
3. Copy [the example](../examples/pull-executor.yaml), supply the API HTTPS URL,
   registry hostname and compatible executor image. Configure `security.caCerts`
   for a private CA. Allow DNS, HTTPS to the central API and registry, and required
   source, provider and infrastructure endpoints. Deny inbound application traffic.
4. Install the remote release with the same chart.

```sh
helm upgrade --install remote charts/terrakube -n terrakube-pull -f agent.yaml
kubectl -n terrakube-pull rollout status deployment/terrakube-executor
```

Verify three runner identities in the UI before assigning workspaces. Each Pod
registers independently. The enrollment Secret mounts only in registration init.
The supervisor retains the Pod key in a memory volume. The worker handles one job
at a time and receives scoped execution credentials. The chart creates no executor
Service for a pull release. Avoid custom mounts and environment overrides that could
expose credentials to jobs. Restrict access to the namespace and use trusted workloads.

Rotation affects new registrations. Update the Secret after rotation. Revoke any
compromised runners separately. Scale out by increasing replicaCount. Drain and verify
all work is idle before scaling in or rolling the Deployment. Kubernetes can otherwise
stop a running apply. Reconcile held workspaces before removing the remote release,
switching workspaces back to PUSH, or disabling the central feature.
