output "container_app_fqdn" {
  description = "Internal FQDN of the RAG API (reachable only inside the VNet)."
  value       = azurerm_container_app.api.latest_revision_fqdn
}

output "ai_services_endpoint" {
  value = azurerm_ai_services.ai.endpoint
}

output "foundry_project_id" {
  value = azurerm_ai_foundry_project.rag.id
}

output "search_service_name" {
  value = azurerm_search_service.ai.name
}
