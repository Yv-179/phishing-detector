# Base stack: slow or long-lived resources (network, database, image registry, budget).
# The app stack (load balancer, servers, monitoring) is created on top of it.

terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.23"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.7"
    }
  }
}

provider "aws" {
  region              = var.region
  profile             = var.aws_profile
  allowed_account_ids = [var.account_id] # refuse to run in the wrong account

  default_tags {
    tags = {
      Project   = var.name
      Stack     = "base"
      ManagedBy = "terraform"
    }
  }
}
