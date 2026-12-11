output "api_url" {
  value = "https://${azurerm_container_app.api.ingress[0].fqdn}"
}

output "web_url" {
  value = "https://${azurerm_static_web_app.web.default_host_name}"
}

output "swa_deployment_token" {
  value     = azurerm_static_web_app.web.api_key
  sensitive = true
}

output "webhook_secret" {
  value     = random_password.webhook_secret.result
  sensitive = true
}

output "key_vault_name" {
  value = azurerm_key_vault.kv.name
}
