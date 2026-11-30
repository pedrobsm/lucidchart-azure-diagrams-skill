# Azure AI Services account (multi-service, hosts the OpenAI model deployments)
resource "azurerm_ai_services" "ai" {
  name                               = "ais-${local.prefix}"
  location                           = azurerm_resource_group.ai.location
  resource_group_name                = azurerm_resource_group.ai.name
  sku_name                           = "S0"
  custom_subdomain_name              = "ais-${local.prefix}"
  public_network_access              = "Disabled"
  outbound_network_access_restricted = true
  local_authentication_enabled       = false

  identity {
    type = "SystemAssigned"
  }
}

resource "azurerm_cognitive_deployment" "chat" {
  name                 = var.chat_model
  cognitive_account_id = azurerm_ai_services.ai.id

  model {
    format  = "OpenAI"
    name    = var.chat_model
    version = "2024-11-20"
  }

  sku {
    name     = "GlobalStandard"
    capacity = 50
  }
}

resource "azurerm_cognitive_deployment" "embeddings" {
  name                 = "text-embedding-3-large"
  cognitive_account_id = azurerm_ai_services.ai.id

  model {
    format  = "OpenAI"
    name    = "text-embedding-3-large"
    version = "1"
  }

  sku {
    name     = "Standard"
    capacity = 120
  }
}

# Azure AI Foundry hub + project (hub-based project model)
resource "azurerm_ai_foundry" "hub" {
  name                    = "aih-${local.prefix}"
  location                = azurerm_resource_group.ai.location
  resource_group_name     = azurerm_resource_group.ai.name
  storage_account_id      = azurerm_storage_account.ai.id
  key_vault_id            = azurerm_key_vault.ai.id
  application_insights_id = azurerm_application_insights.ai.id
  public_network_access   = "Disabled"

  managed_network {
    isolation_mode = "AllowOnlyApprovedOutbound"
  }

  identity {
    type = "SystemAssigned"
  }
}

resource "azurerm_ai_foundry_project" "rag" {
  name               = "aip-${local.prefix}"
  location           = azurerm_ai_foundry.hub.location
  ai_services_hub_id = azurerm_ai_foundry.hub.id

  identity {
    type = "SystemAssigned"
  }
}

resource "azurerm_search_service" "ai" {
  name                          = "srch-${local.prefix}"
  location                      = azurerm_resource_group.ai.location
  resource_group_name           = azurerm_resource_group.ai.name
  sku                           = "standard"
  replica_count                 = 2
  partition_count               = 1
  semantic_search_sku           = "standard"
  public_network_access_enabled = false
  local_authentication_enabled  = false

  identity {
    type = "SystemAssigned"
  }
}
