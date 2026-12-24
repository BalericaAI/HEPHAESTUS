output "role_arns" {
  value = local.role_arns
}

output "runtime_instance_profile_name" {
  value = aws_iam_instance_profile.runtime.name
}

output "runtime_instance_profile_arn" {
  value = aws_iam_instance_profile.runtime.arn
}

output "state_key" {
  value = "dev/identity/terraform.tfstate"
}
