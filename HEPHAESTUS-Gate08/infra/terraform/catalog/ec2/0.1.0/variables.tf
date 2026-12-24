variable "name" {
  type        = string
  nullable    = false
  description = "Synthetic HEPHAESTUS lab name."
  validation {
    condition     = can(regex("^heph-[a-z0-9][a-z0-9-]{0,33}$", var.name))
    error_message = "Use an approved synthetic heph- name."
  }
}

variable "instance_type" {
  type        = string
  nullable    = false
  description = "Approved burstable x86_64 instance size."
  validation {
    condition     = contains(["t3.micro", "t3.small", "t3.medium"], var.instance_type)
    error_message = "Instance type must be t3.micro, t3.small or t3.medium."
  }
}

variable "ebs_size_gb" {
  type        = number
  nullable    = false
  description = "Integer root volume size in GiB."
  validation {
    condition     = var.ebs_size_gb >= 20 && var.ebs_size_gb <= 50 && floor(var.ebs_size_gb) == var.ebs_size_gb
    error_message = "Root disk size must be an integer from 20 to 50 GiB."
  }
}

variable "ami_id" {
  type        = string
  nullable    = false
  description = "Gate 06/07 approved Canonical Ubuntu image ID."
  validation {
    condition     = can(regex("^ami-([0-9a-f]{8}|[0-9a-f]{17})$", var.ami_id))
    error_message = "Expected an AMI ID."
  }
}

variable "subnet_id" {
  type        = string
  nullable    = false
  description = "Gate 06/07 approved isolated subnet."
  validation {
    condition     = can(regex("^subnet-([0-9a-f]{8}|[0-9a-f]{17})$", var.subnet_id))
    error_message = "Expected a subnet ID."
  }
}

variable "security_group_id" {
  type        = string
  nullable    = false
  description = "Gate 06/07 approved no-ingress security group."
  validation {
    condition     = can(regex("^sg-([0-9a-f]{8}|[0-9a-f]{17})$", var.security_group_id))
    error_message = "Expected a security group ID."
  }
}
