"""Azure service catalog for the Lucid Azure 2024 shape library.

Every ``className`` below was read from the Lucid MCP server's shape-library
resources (``lucid://shape-libraries/azure-2024/<category>``) and verified by a
live render. Do not invent class names: an unknown className imports as a blank
shape. To add a service, read the category resource, copy the exact ``id``, and
render it once before committing.

Fields per entry:
    cls       Lucid className (namedShape)
    label     default display label when the topology node omits ``label``
    category  grouping used for the legend and Terraform mapping
    accent    optional security accent: "red" (firewalls) or "amber" (WAF/NSG/DDoS)
    aspect    icon (w, h) from the library's defaultWidth/defaultHeight, used to
              keep the native aspect ratio inside the square icon slot
"""

SERVICES = {
    # ---- Networking -------------------------------------------------------
    "azure_firewall":        {"cls": "FirewallsAzure2024", "label": "Azure Firewall", "category": "networking", "accent": "red", "aspect": (120, 102)},
    "firewall_policy":       {"cls": "AzureFirewallPolicyAzure2024", "label": "Firewall Policy", "category": "networking", "accent": "red", "aspect": (120, 88)},
    "firewall_manager":      {"cls": "AzureFirewallManagerAzure2024", "label": "Firewall Manager", "category": "networking", "accent": "red", "aspect": (120, 103)},
    "vpn_gateway":           {"cls": "VirtualNetworkGatewaysAzure2024", "label": "VPN Gateway", "category": "networking", "aspect": (91, 120)},
    "expressroute_gateway":  {"cls": "VirtualNetworkGatewaysAzure2024", "label": "ExpressRoute Gateway", "category": "networking", "aspect": (91, 120)},
    "expressroute_circuit":  {"cls": "ExpressRouteCircuitsAzure2024", "label": "ExpressRoute Circuit", "category": "networking", "aspect": (120, 111)},
    "local_network_gateway": {"cls": "LocalNetworkGatewaysAzure2024", "label": "Local Network Gateway", "category": "networking", "aspect": (120, 120)},
    "bastion":               {"cls": "BastionsAzure2024", "label": "Azure Bastion", "category": "networking", "aspect": (104, 120)},
    "private_dns_zone":      {"cls": "DNSZonesAzure2024", "label": "Private DNS Zones", "category": "networking", "aspect": (120, 120)},
    "dns_zone":              {"cls": "DNSZonesAzure2024", "label": "DNS Zone", "category": "networking", "aspect": (120, 120)},
    "dns_private_resolver":  {"cls": "DNSPrivateResolverAzure2024", "label": "DNS Private Resolver", "category": "networking", "aspect": (120, 106)},
    "private_endpoint":      {"cls": "PrivateEndpointsAzure2024", "label": "Private Endpoint", "category": "networking", "aspect": (120, 115)},
    "private_link_service":  {"cls": "PrivateLinkServiceAzure2024", "label": "Private Link Service", "category": "networking", "aspect": (120, 70)},
    "application_gateway":   {"cls": "ApplicationGatewaysAzure2024", "label": "Application Gateway", "category": "networking", "aspect": (120, 120)},
    "waf_policy":            {"cls": "WebApplicationFirewallPoliciesWAFAzure2024", "label": "WAF Policy", "category": "networking", "accent": "amber", "aspect": (120, 120)},
    "front_door":            {"cls": "FrontDoorAndCDNProfilesAzure2024", "label": "Front Door", "category": "networking", "aspect": (120, 106)},
    "load_balancer":         {"cls": "LoadBalancersAzure2024", "label": "Load Balancer", "category": "networking", "aspect": (120, 120)},
    "nat_gateway":           {"cls": "NATAzure2024", "label": "NAT Gateway", "category": "networking", "aspect": (120, 120)},
    "public_ip":             {"cls": "PublicIPAddressesAzure2024", "label": "Public IP", "category": "networking", "aspect": (120, 97)},
    "route_table":           {"cls": "RouteTablesAzure2024", "label": "Route Table (UDR)", "category": "networking", "aspect": (120, 116)},
    "nsg":                   {"cls": "NetworkSecurityGroupsAzure2024", "label": "NSG", "category": "networking", "accent": "amber", "aspect": (99, 120)},
    "ddos_protection":       {"cls": "DDoSProtectionPlansAzure2024", "label": "DDoS Protection", "category": "networking", "accent": "amber", "aspect": (99, 120)},
    "network_watcher":       {"cls": "NetworkWatcherAzure2024", "label": "Network Watcher", "category": "networking", "aspect": (120, 120)},
    "virtual_network":       {"cls": "VirtualNetworksAzure2024", "label": "Virtual Network", "category": "networking", "aspect": (120, 72)},
    "virtual_wan":           {"cls": "VirtualWANsAzure2024", "label": "Virtual WAN", "category": "networking", "aspect": (120, 119)},
    "virtual_wan_hub":       {"cls": "VirtualWANHubAzure2024", "label": "Virtual WAN Hub", "category": "networking", "aspect": (120, 120)},
    "traffic_manager":       {"cls": "TrafficManagerProfilesAzure2024", "label": "Traffic Manager", "category": "networking", "aspect": (120, 120)},
    "network_interface":     {"cls": "NetworkInterfacesAzure2024", "label": "NIC", "category": "networking", "aspect": (120, 106)},
    "network_manager":       {"cls": "NetworkManagersAzure2024", "label": "Virtual Network Manager", "category": "networking", "aspect": (114, 120)},
    # ---- Compute / containers / web --------------------------------------
    "virtual_machine":       {"cls": "VirtualMachineAzure2024", "label": "Virtual Machine", "category": "compute", "aspect": (120, 111)},
    "vmss":                  {"cls": "VMScaleSetsAzure2024", "label": "VM Scale Set", "category": "compute", "aspect": (120, 120)},
    "aks":                   {"cls": "KubernetesServicesAzure2024", "label": "AKS", "category": "compute", "aspect": (120, 106)},
    "container_apps_environment": {"cls": "ContainerAppsEnvironmentsAzure2024", "label": "Container Apps Env", "category": "compute", "aspect": (120, 120)},
    "container_app":         {"cls": "WorkerContainerAppAzure2024", "label": "Container App", "category": "compute", "aspect": (120, 117)},
    "container_registry":    {"cls": "ContainerRegistriesAzure2024", "label": "Container Registry", "category": "compute", "aspect": (120, 108)},
    "container_instances":   {"cls": "ContainerInstancesAzure2024", "label": "Container Instances", "category": "compute", "aspect": (113, 120)},
    "function_app":          {"cls": "FunctionAppsAzure2024", "label": "Function App", "category": "compute", "aspect": (120, 108)},
    "app_service":           {"cls": "AppServicesAzure2024", "label": "App Service", "category": "compute", "aspect": (120, 120)},
    "app_service_plan":      {"cls": "AppServicePlansAzure2024", "label": "App Service Plan", "category": "compute", "aspect": (120, 120)},
    "app_service_environment": {"cls": "AppServiceEnvironmentsAzure2024", "label": "App Service Environment", "category": "compute", "aspect": (120, 120)},
    "static_web_app":        {"cls": "StaticAppsAzure2024", "label": "Static Web App", "category": "compute", "aspect": (120, 97)},
    "virtual_desktop":       {"cls": "AzureVirtualDesktopAzure2024", "label": "Azure Virtual Desktop", "category": "compute", "aspect": (120, 120)},
    # ---- Data / storage ---------------------------------------------------
    "sql_database":          {"cls": "SQLDatabaseAzure2024", "label": "Azure SQL Database", "category": "data", "aspect": (91, 120)},
    "sql_server":            {"cls": "SQLServerAzure2024", "label": "Azure SQL Server", "category": "data", "aspect": (120, 120)},
    "azure_sql":             {"cls": "AzureSQLAzure2024", "label": "Azure SQL", "category": "data", "aspect": (120, 88)},
    "sql_managed_instance":  {"cls": "SQLManagedInstanceAzure2024", "label": "SQL Managed Instance", "category": "data", "aspect": (120, 119)},
    "cosmos_db":             {"cls": "AzureCosmosDBAzure2024", "label": "Cosmos DB", "category": "data", "aspect": (120, 120)},
    "postgresql":            {"cls": "AzureDatabasePostgreSQLServerAzure2024", "label": "PostgreSQL Flexible", "category": "data", "aspect": (91, 120)},
    "mysql":                 {"cls": "AzureDatabaseMySQLServerAzure2024", "label": "MySQL Flexible", "category": "data", "aspect": (91, 120)},
    "redis":                 {"cls": "CacheRedisAzure2024", "label": "Azure Cache for Redis", "category": "data", "aspect": (120, 98)},
    "storage_account":       {"cls": "StorageAccountsAzure2024", "label": "Storage Account", "category": "data", "aspect": (120, 97)},
    "blob_container":        {"cls": "BlobBlockAzure2024", "label": "Blob Container", "category": "data", "aspect": (120, 97)},
    "file_share":            {"cls": "AzureFilesharesAzure2024", "label": "File Share", "category": "data", "aspect": (120, 120)},
    "storage_queue":         {"cls": "StorageQueueAzure2024", "label": "Storage Queue", "category": "data", "aspect": (120, 97)},
    "data_factory":          {"cls": "DataFactoriesAzure2024", "label": "Data Factory", "category": "data", "aspect": (120, 120)},
    "databricks":            {"cls": "AzureDatabricksAzure2024", "label": "Databricks", "category": "data", "aspect": (111, 120)},
    "synapse":               {"cls": "AzureSynapseAnalyticsAzure2024", "label": "Synapse Analytics", "category": "data", "aspect": (105, 120)},
    "purview":               {"cls": "AzurePurviewAccountsAzure2024", "label": "Purview", "category": "data", "aspect": (120, 76)},
    # ---- AI ---------------------------------------------------------------
    "ai_foundry":            {"cls": "AIStudioAzure2024", "label": "Azure AI Foundry", "category": "ai", "aspect": (112, 120)},
    "ai_foundry_project":    {"cls": "AIStudioAzure2024", "label": "AI Foundry Project", "category": "ai", "aspect": (112, 120)},
    "azure_openai":          {"cls": "AzureOpenAIAzure2024", "label": "Azure OpenAI", "category": "ai", "aspect": (120, 120)},
    "ai_search":             {"cls": "CognitiveSearchAzure2024", "label": "Azure AI Search", "category": "ai", "aspect": (120, 88)},
    "ai_services":           {"cls": "CognitiveServicesAzure2024", "label": "Azure AI Services", "category": "ai", "aspect": (120, 86)},
    "document_intelligence": {"cls": "FormRecognizersAzure2024", "label": "Document Intelligence", "category": "ai", "aspect": (112, 120)},
    "content_safety":        {"cls": "ContentSafetyAzure2024", "label": "Content Safety", "category": "ai", "aspect": (120, 120)},
    "machine_learning":      {"cls": "MachineLearningAzure2024", "label": "Azure Machine Learning", "category": "ai", "aspect": (112, 120)},
    "bot_service":           {"cls": "BotServicesAzure2024", "label": "Bot Service", "category": "ai", "aspect": (120, 120)},
    # ---- Identity / security ---------------------------------------------
    # Lucid's Azure 2024 library has no dedicated "Microsoft Entra ID" glyph; the
    # Entra Domain Services glyph is the Entra pyramid and reads correctly.
    "entra_id":              {"cls": "EntraDomainServicesAzure2024", "label": "Microsoft Entra ID", "category": "identity", "aspect": (120, 107)},
    "managed_identity":      {"cls": "ManagedIdentitiesAzure2024", "label": "Managed Identity", "category": "identity", "aspect": (120, 116)},
    "app_registration":      {"cls": "AppRegistrationsAzure2024", "label": "App Registration", "category": "identity", "aspect": (119, 120)},
    "conditional_access":    {"cls": "ConditionalAccessAzure2024", "label": "Conditional Access", "category": "identity", "aspect": (100, 120)},
    "pim":                   {"cls": "EntraPrivelegedIdentityManagementAzure2024", "label": "Entra PIM", "category": "identity", "aspect": (120, 120)},
    "key_vault":             {"cls": "KeyVaultsAzure2024", "label": "Key Vault", "category": "security", "aspect": (120, 120)},
    "defender_for_cloud":    {"cls": "MicrosoftDefenderForCloudAzure2024", "label": "Defender for Cloud", "category": "security", "aspect": (100, 120)},
    "sentinel":              {"cls": "AzureSentinelAzure2024", "label": "Microsoft Sentinel", "category": "security", "aspect": (99, 120)},
    # ---- Management / monitoring -----------------------------------------
    "log_analytics":         {"cls": "LogAnalyticsWorkspacesAzure2024", "label": "Log Analytics", "category": "monitoring", "aspect": (120, 120)},
    "app_insights":          {"cls": "ApplicationInsightsAzure2024", "label": "Application Insights", "category": "monitoring", "aspect": (84, 120)},
    "monitor":               {"cls": "MonitorAzure2024", "label": "Azure Monitor", "category": "monitoring", "aspect": (120, 120)},
    "policy":                {"cls": "PolicyAzure2024", "label": "Azure Policy", "category": "management", "aspect": (114, 120)},
    "management_group_icon": {"cls": "ManagementGroupsAzure2024", "label": "Management Group", "category": "management", "aspect": (120, 116)},
    "automation_account":    {"cls": "AutomationAccountsAzure2024", "label": "Automation Account", "category": "management", "aspect": (120, 120)},
    "backup_vault":          {"cls": "BackupVaultAzure2024", "label": "Backup Vault", "category": "management", "aspect": (120, 103)},
    "devops":                {"cls": "AzureDevOpsAzure2024", "label": "Azure DevOps", "category": "management", "aspect": (120, 120)},
    # ---- Integration -------------------------------------------------------
    "api_management":        {"cls": "APIManagementServicesAzure2024", "label": "API Management", "category": "integration", "aspect": (120, 111)},
    "service_bus":           {"cls": "AzureServiceBusAzure2024", "label": "Service Bus", "category": "integration", "aspect": (120, 107)},
    "event_grid":            {"cls": "EventGridTopicsAzure2024", "label": "Event Grid", "category": "integration", "aspect": (120, 107)},
    "event_hubs":            {"cls": "EventHubsAzure2024", "label": "Event Hubs", "category": "integration", "aspect": (120, 107)},
    "logic_app":             {"cls": "LogicAppsAzure2024", "label": "Logic App", "category": "integration", "aspect": (120, 120)},
    "app_configuration":     {"cls": "AppConfigurationAzure2024", "label": "App Configuration", "category": "integration", "aspect": (112, 120)},
    # ---- Generic actors ---------------------------------------------------
    "users":                 {"cls": "UsersAzure2024", "label": "Users", "category": "actor", "aspect": (110, 120)},
    "browser":               {"cls": "BrowserAzure2024", "label": "Browser", "category": "actor", "aspect": (120, 97)},
    "on_premises":           {"cls": "LocalNetworkGatewaysAzure2024", "label": "On-premises", "category": "actor", "aspect": (120, 120)},
}

# Friendly aliases accepted in topology.json ``service`` fields.
ALIASES = {
    "firewall": "azure_firewall", "afw": "azure_firewall",
    "vpn": "vpn_gateway", "vnet_gateway": "vpn_gateway", "er_gateway": "expressroute_gateway",
    "dns": "private_dns_zone", "private_dns": "private_dns_zone", "private_dns_zones": "private_dns_zone",
    "pe": "private_endpoint", "appgw": "application_gateway", "app_gateway": "application_gateway",
    "waf": "waf_policy", "lb": "load_balancer", "nat": "nat_gateway", "pip": "public_ip",
    "udr": "route_table", "network_security_group": "nsg", "ddos": "ddos_protection",
    "vm": "virtual_machine", "kubernetes": "aks", "aca": "container_app",
    "container_apps_env": "container_apps_environment", "acr": "container_registry",
    "functions": "function_app", "webapp": "app_service", "web_app": "app_service",
    "sql": "sql_database", "azure_sql_database": "sql_database", "cosmos": "cosmos_db",
    "storage": "storage_account", "blob": "blob_container",
    "foundry": "ai_foundry", "ai_studio": "ai_foundry", "ai_hub": "ai_foundry",
    "openai": "azure_openai", "aoai": "azure_openai",
    "search": "ai_search", "cognitive_search": "ai_search", "azure_ai_search": "ai_search",
    "cognitive_services": "ai_services",
    "entra": "entra_id", "aad": "entra_id", "azure_ad": "entra_id",
    "mi": "managed_identity", "uami": "managed_identity", "kv": "key_vault", "keyvault": "key_vault",
    "defender": "defender_for_cloud", "law": "log_analytics", "log_analytics_workspace": "log_analytics",
    "appinsights": "app_insights", "application_insights": "app_insights",
    "apim": "api_management", "eventhub": "event_hubs", "on_prem": "on_premises", "onprem": "on_premises",
}

# Container kinds -> Lucid namedContainer class and default palette.
# ``order`` is the expected nesting depth; the validator warns on inversions
# (for example a subnet that is not inside a VNet).
CONTAINERS = {
    "tenant":           {"cls": None, "order": 0, "stroke": "#605E5C", "width": 2, "style": "solid", "fill": "#FFFFFF", "font": 16},
    "management_group": {"cls": None, "order": 1, "stroke": "#8A8886", "width": 2, "style": "solid", "fill": "#FFFFFF", "font": 15},
    "subscription":     {"cls": "SubscriptionContainerAzure2024", "order": 2, "stroke": "#8A8886", "width": 2, "style": "dashed", "fill": "#FFFFFF", "font": 15},
    "region":           {"cls": None, "order": 3, "stroke": "#A19F9D", "width": 1.5, "style": "dashed", "fill": "#FFFFFF", "font": 14},
    "resource_group":   {"cls": "ResourceGroupContainerAzure2024", "order": 3, "stroke": "#A19F9D", "width": 1.5, "style": "dashed", "fill": "#FAF9F8", "font": 14},
    "vnet":             {"cls": "VirtualNetworkContainerAzure2024", "order": 4, "stroke": "#0078D4", "width": 2, "style": "solid", "fill": "#F3F9FD", "font": 14},
    "subnet":           {"cls": "SubnetContainerAzure2024", "order": 5, "stroke": "#2B88D8", "width": 1.5, "style": "dotted", "fill": "#FFFFFF", "font": 13},
    "group":            {"cls": None, "order": -1, "stroke": "#8A8886", "width": 1.5, "style": "solid", "fill": "#FFFFFF", "font": 14},
    "external":         {"cls": None, "order": -1, "stroke": "#8A8886", "width": 1.5, "style": "dashed", "fill": "#FAFAFA", "font": 14},
}
SUBNET_NSG_CLS = "SubnetWithNsgContainerAzure2024"
CONTAINER_ALIASES = {
    "mg": "management_group", "sub": "subscription", "rg": "resource_group",
    "virtual_network": "vnet", "snet": "subnet", "zone": "group", "boundary": "group",
    "on_premises": "external", "internet": "external",
}

ACCENTS = {
    "red":   {"stroke": "#D13438", "fill": "#FDF3F4", "label": "Firewall / perimeter control"},
    "amber": {"stroke": "#C19C00", "fill": "#FFF9E5", "label": "WAF / NSG / DDoS control"},
}

# Edge types -> stroke and arrowheads. ``aliases`` maps natural names to a type.
EDGES = {
    "data_flow":     {"color": "#323130", "width": 2,   "style": "solid",  "start": "none",  "end": "arrow", "legend": "Data flow (protocol/port)"},
    "control_plane": {"color": "#8A8886", "width": 1.5, "style": "dashed", "start": "none",  "end": "arrow", "legend": "Control plane / identity / telemetry"},
    "peering":       {"color": "#0078D4", "width": 3,   "style": "solid",  "start": "arrow", "end": "arrow", "legend": "VNet peering"},
    "private_link":  {"color": "#8661C5", "width": 2,   "style": "dashed", "start": "none",  "end": "arrow", "legend": "Private Link / Private Endpoint"},
    "route":         {"color": "#D83B01", "width": 2,   "style": "dashed", "start": "none",  "end": "arrow", "legend": "Forced route (UDR)"},
}
EDGE_ALIASES = {
    "data": "data_flow", "dataflow": "data_flow", "traffic": "data_flow",
    "control": "control_plane", "identity": "control_plane", "monitoring": "control_plane",
    "telemetry": "control_plane", "management": "control_plane", "auth": "control_plane",
    "vnet_peering": "peering", "privatelink": "private_link", "private_endpoint": "private_link",
    "udr": "route", "forced_tunnel": "route", "routing": "route",
}


def resolve_service(name):
    """Return (key, entry) for a service name or alias, or (None, None)."""
    if not name:
        return None, None
    key = str(name).strip().lower().replace("-", "_").replace(" ", "_")
    key = ALIASES.get(key, key)
    return (key, SERVICES[key]) if key in SERVICES else (None, None)
