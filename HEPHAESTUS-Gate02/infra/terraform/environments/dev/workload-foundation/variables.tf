variable "expected_account_id" {
  type        = string
  description = "Independently approved commercial AWS sandbox account."
  validation {
    condition     = can(regex("^[0-9]{12}$", var.expected_account_id)) && var.expected_account_id != "000000000000"
    error_message = "Use the independently approved 12-digit sandbox account ID."
  }
}
variable "region" {
  type        = string
  description = "Approved commercial AWS region."
  validation {
    condition     = can(regex("^[a-z]{2}-[a-z]+-[0-9]+$", var.region)) && !startswith(var.region, "cn-")
    error_message = "Use an approved commercial AWS region."
  }
}
variable "aws_profile" {
  type        = string
  description = "Named human operator profile using temporary credentials."
  validation {
    condition     = length(trimspace(var.aws_profile)) > 0 && var.aws_profile != "default"
    error_message = "Use an explicit non-default operator profile."
  }
}

variable "az_a_id" {
  type        = string
  description = "Approved available standard AZ ID."
  validation {
    condition     = can(regex("^[a-z0-9]+-az[0-9]+$", var.az_a_id))
    error_message = "Use an AWS availability zone ID (not a zone name)."
  }
}

variable "az_b_id" {
  type        = string
  description = "Second approved available standard AZ ID."
  validation {
    condition     = can(regex("^[a-z0-9]+-az[0-9]+$", var.az_b_id)) && var.az_b_id != var.az_a_id
    error_message = "Select a second distinct AWS availability zone ID."
  }
}
