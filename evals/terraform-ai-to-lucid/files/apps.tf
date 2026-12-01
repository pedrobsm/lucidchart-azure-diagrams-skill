resource "azurerm_container_registry" "ai" {
  name                          = "cr${var.workload}${var.environment}"
  location                      = azurerm_resource_group.ai.location
  resource_group_name           = azurerm_resource_group.ai.name
  sku                           = "Premium"
  admin_enabled                 = false
  public_network_access_enabled = false
}

resource "azurerm_container_app_environment" "ai" {
  name                           = "cae-${local.prefix}"
  location                       = azurerm_resource_group.ai.location
  resource_group_name            = azurerm_resource_group.ai.name
  log_analytics_workspace_id     = azurerm_log_analytics_workspace.ai.id
  infrastructure_subnet_id       = azurerm_subnet.aca.id
  internal_load_balancer_enabled = true
  zone_redundancy_enabled        = true

  workload_profile {
    name                  = "Consumption"
    workload_profile_type = "Consumption"
  }
}

resource "azurerm_container_app" "api" {
  name                         = "ca-${local.prefix}-api"
  container_app_environment_id = azurerm_container_app_environment.ai.id
  resource_group_name          = azurerm_resource_group.ai.name
  revision_mode                = "Single"
  workload_profile_name        = "Consumption"

  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.app.id]
  }

  registry {
    server   = azurerm_container_registry.ai.login_server
    identity = azurerm_user_assigned_identity.app.id
  }

  ingress {
    external_enabled = false
    target_port      = 8080
    transport        = "http"
    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }

  template {
    min_replicas = 2
    max_replicas = 10

    container {
      name   = "rag-api"
      image  = "${azurerm_container_registry.ai.login_server}/rag-api:1.4.0"
      cpu    = 1.0
      memory = "2Gi"

      env {
        name  = "AZURE_OPENAI_ENDPOINT"
        value = azurerm_ai_services.ai.endpoint
      }
      env {
        name  = "AZURE_SEARCH_ENDPOINT"
        value = "https://${azurerm_search_service.ai.name}.search.windows.net"
      }
      env {
        name  = "AZURE_CLIENT_ID"
        value = azurerm_user_assigned_identity.app.client_id
      }
    }
  }
}
