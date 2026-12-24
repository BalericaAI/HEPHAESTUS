terraform {
  required_version = "= 1.14.8"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "= 6.66.0"
    }
  }
}
locals {
  settings = jsondecode(file("${path.module}/gate04.generated.json"))
}
provider "aws" {
  region              = local.settings.region
  profile             = local.settings.profile
  allowed_account_ids = [local.settings.account]
  default_tags {
    tags = { Project = "HEPHAESTUS", Environment = "dev", Gate = "04", ManagedBy = "Terraform" }
  }
}
