---
tags: [skill-creator]
max_turns: 40
timeout_seconds: 1200
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

I need a Lucidchart diagram for our architecture review next week. Hub VNet vnet-hub 10.100.0.0/16 in sub-connectivity with AzureFirewallSubnet 10.100.0.0/26 (Azure Firewall Premium, private IP 10.100.0.4), GatewaySubnet 10.100.1.0/27 (ExpressRoute gateway, ErGw2AZ, connected to our on-prem DC over ExpressRoute) and AzureBastionSubnet 10.100.2.0/26. Two spokes in sub-landingzone-prod, both peered to the hub: vnet-web 10.101.0.0/16 with snet-appgw 10.101.0.0/24 (App Gateway WAF_v2) and snet-aks 10.101.4.0/22 (AKS cluster), and vnet-data 10.102.0.0/16 with snet-pe 10.102.1.0/24 holding private endpoints to a Cosmos DB account and a Key Vault. Every spoke subnet sends 0.0.0.0/0 to the firewall. Don't create the Lucid document yet - I want to review the import first, so just save the Lucid Standard Import JSON as diagram.lucid.json (keep any working files next to it).
