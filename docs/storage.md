# Storage

## Azure Storage Account

Terrakube requires an Azure Storage account to save the state/output for the jobs and to save the terraform modules when using terraform CLI and it require the following containers:
- registry (blob)
- tfstate (private)
- tfoutput (private)

To create the Azure storage account you can use the following [terraform module](https://github.com/terrakube-io/terraform-azurerm-terrakube-cloud-storage).

## AWS S3

Terrakube requires an AWS S3 bucket to save the state/output for the jobs and to save the terraform modules when using terraform CLI. It can be a private bucket.

### Authentication with IRSA or EKS Pod Identity (recommended)

Instead of static `accessKey`/`secretKey` credentials, leave them empty (or set `storage.aws.enableRoleAuthentication: true`) and bind an IAM role to each component's Kubernetes ServiceAccount via IRSA (`eks.amazonaws.com/role-arn` annotation) or EKS Pod Identity Associations. The same IAM identity also supports AWS RDS IAM Auth and Amazon ElastiCache (Redis/Valkey) IAM Auth:

```yaml
storage:
  defaultStorage: false
  aws:
    bucketName: "my-terrakube-bucket"
    region: "us-east-1" # Optional when AWS_REGION is injected by IRSA / Pod Identity
    enableRoleAuthentication: true

api:
  defaultDatabase: false
  defaultRedis: false
  createServiceAccount: true
  serviceAccountName: "terrakube-api"
  serviceAccountAnnotations: # Only needed for IRSA; omit for EKS Pod Identity
    eks.amazonaws.com/role-arn: "arn:aws:iam::123456789012:role/terrakube-api"
  ephemeralExecution:
    enabled: true
    serviceAccountName: "terrakube-executor"
  properties:
    databaseType: "POSTGRESQL"
    databaseHostname: "terrakube.cluster-xxxx.us-east-1.rds.amazonaws.com"
    databaseName: "terrakube"
    databaseUser: "terrakube_iam"
    databaseSslMode: "require"
    databaseAwsIamAuth: true
    databaseAwsRegion: "us-east-1"
    redisHostname: "my-cache.xxxx.serverless.use1.cache.amazonaws.com"
    redisPort: "6379"
    redisUsername: "terrakube-iam"
    redisAwsIamAuth: true
    redisAwsCacheName: "my-cache"
    redisAwsRegion: "us-east-1"
    redisAwsServerless: true # Set false for provisioned replication groups

executor:
  createServiceAccount: true
  serviceAccountName: "terrakube-executor"
  serviceAccountAnnotations: # Only needed for IRSA; omit for EKS Pod Identity
    eks.amazonaws.com/role-arn: "arn:aws:iam::123456789012:role/terrakube-executor"

registry:
  createServiceAccount: true
  serviceAccountName: "terrakube-registry"
  serviceAccountAnnotations: # Only needed for IRSA; omit for EKS Pod Identity
    eks.amazonaws.com/role-arn: "arn:aws:iam::123456789012:role/terrakube-registry"
```

## GCP Storage

Terrakube requires a storage bucket to save the state/output for the jobs and to save the terraform modules when using terraform CLI.

Creating the bucket with a Terraform module is a work in progress.

## MinIO

Terrakube requires a storage bucket to save the state/output for the jobs and to save the terraform modules when using terraform CLI.

Creating the bucket with a Terraform module is a work in progress.
