variable "aws_region" {
  type    = string
  default = "eu-north-1"
}

variable "azure_api_url" {
  type    = string
  default = "https://placeholder.azurecontainerapps.io"
}

variable "webhook_secret" {
  type      = string
  sensitive = true
  default   = "placeholder-webhook-secret"
}
