terraform {
  required_version = ">= 1.6.0"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.14.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6.0"
    }
  }

  backend "azurerm" {
    resource_group_name  = "rg-snapnote-tfstate"
    storage_account_name = "stsnapnotetf83865"
    container_name       = "tfstate"
    key                  = "azure.terraform.tfstate"
    use_oidc             = true
  }
}

provider "azurerm" {
  use_oidc = true

  features {
    key_vault {
      purge_soft_delete_on_destroy    = true
      recover_soft_deleted_key_vaults = true
    }
  }
}