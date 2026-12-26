# App stack: load balancer, NAT Gateways, servers and their permissions.
# Fast to create and destroy. Holds everything that is only needed while the site runs. It reads the network and database details from the base stack.

terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.23"
    }
  }
}

data "terraform_remote_state" "base" {
  backend = "local"

  config = {
    path = "${path.module}/../base/terraform.tfstate"
  }
}

locals {
  base = data.terraform_remote_state.base.outputs
  name = local.base.name
}

provider "aws" {
  region              = local.base.region
  profile             = local.base.aws_profile
  allowed_account_ids = [local.base.account_id]

  default_tags {
    tags = {
      Project   = local.name
      Stack     = "app"
      ManagedBy = "terraform"
    }
  }
}
