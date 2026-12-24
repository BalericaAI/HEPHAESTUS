output "state_bucket" {
  value       = aws_s3_bucket.state.bucket
  description = "Dedicated sandbox state bucket."
}
output "region" {
  value = var.region
}
output "state_keys" {
  value = {
    management          = "dev/management/terraform.tfstate"
    workload_foundation = "dev/workload-foundation/terraform.tfstate"
  }
}
