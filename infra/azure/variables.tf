variable "location" {
  type    = string
  default = "swedencentral"
}

variable "swa_location" {
  type    = string
  default = "eastus2"
}

variable "entra_client_id" {
  type    = string
  default = "7e8a88d9-9eb3-4f6f-814c-644d239e9e00"
}

variable "entra_tenant_id" {
  type    = string
  default = "a617e5d3-e1ae-413c-a44b-cb9b4f833f5c"
}

variable "api_image" {
  type    = string
  default = "mcr.microsoft.com/azuredocs/containerapps-helloworld:latest"
}

variable "aws_region" {
  type    = string
  default = "eu-north-1"
}

variable "aws_s3_bucket" {
  type    = string
  default = "placeholder-bucket"
}

variable "aws_access_key_id" {
  type      = string
  sensitive = true
  default   = "placeholder-key"
}

variable "aws_secret_access_key" {
  type      = string
  sensitive = true
  default   = "placeholder-secret"
}
