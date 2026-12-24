terraform {
  required_version = "= 1.14.8"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "= 6.66.0"
    }
  }
}

# Bootstrap state is local by design; protect and back it up independently.
provider "aws" {
  region              = var.region
  profile             = var.aws_profile
  allowed_account_ids = [var.expected_account_id]

  default_tags {
    tags = {
      Project     = "HEPHAESTUS"
      Environment = "dev"
      ManagedBy   = "Terraform"
    }
  }
}
