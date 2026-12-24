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
  config = jsondecode(file("${path.module}/gate03.generated.json"))
  roles  = local.config.policies
  path   = "/heph/dev/"
  tags = {
    Project     = "HEPHAESTUS"
    Environment = "dev"
    Gate        = "03"
    ManagedBy   = "Terraform"
  }
}

provider "aws" {
  region              = local.config.region
  profile             = local.config.profile
  allowed_account_ids = [local.config.account]

  default_tags {
    tags = local.tags
  }
}
