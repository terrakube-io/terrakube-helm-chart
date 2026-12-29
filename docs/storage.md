# Storage

## Azure Storage Account

Terrakube requires an Azure Storage account to save the state/output for the jobs and to save the terraform modules when using terraform CLI and it require the following containers:
- registry (blob)
- tfstate (private)
- tfoutput (private)

To create the Azure storage account you can use the following [terraform module](https://github.com/terrakube-io/terraform-azurerm-terrakube-cloud-storage).

## AWS S3

Terrakube requires an AWS S3 to save the state/output for the jobs and to save the terraform modules when using terraform CLI, it could be a private bucket.

Creating the bucket with a Terraform module is a work in progress.

To connect with an IAM role (EKS Pod Identity or IRSA) instead of access keys, leave `accessKey` and `secretKey` empty and set `enableRoleAuthentication`. The api, registry and legacy executor then use the AWS SDK default credentials. Give these service accounts access to the bucket:

- `api.serviceAccountName`
- `registry.serviceAccountName`
- `executor.serviceAccountName`, only for legacy executors (`executor.zeroSecret.enabled: false`, the default)

With `executor.zeroSecret.enabled: true` (Terrakube 2.35.0 or later), the executor uses the API for state and logs, so do not grant its service account access to the bucket. See [Zero-secret executor](configuration.md#zero-secret-executor).

```yaml
storage:
  defaultStorage: false
  aws:
    bucketName: "my-bucket"
    region: "us-east-1"
    enableRoleAuthentication: true
```

## GCP Storage

Terrakube requires a storage bucket to save the state/output for the jobs and to save the terraform modules when using terraform CLI.

Creating the bucket with a Terraform module is a work in progress.

## MinIO

Terrakube requires a storage bucket to save the state/output for the jobs and to save the terraform modules when using terraform CLI.

Creating the bucket with a Terraform module is a work in progress.
