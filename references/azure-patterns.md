# Azure architecture patterns → topology blueprints

Each pattern lists what reviewers expect to see, how to structure it in `topology.json`, and the mistakes that make the
diagram misleading. Full working files:

| pattern | example | status |
|---|---|---|
| Hub-and-spoke landing zone | `examples/hub-spoke-landing-zone/topology.json` | rendered live in Lucid and PNG-reviewed |
| AI Foundry / private RAG | `examples/terraform-ai-landing-zone/topology.json` (+ `.tf`) | rendered live in Lucid and PNG-reviewed |
| AKS with Private Endpoints | `examples/aks-private-endpoints/topology.json` | passes the engine lint; not yet rendered live |

---

## 1. Hub-and-spoke landing zone (CAF / ALZ)

**Reviewers expect:** the management group split (Platform vs Landing Zones); a Connectivity subscription with a hub VNet
containing `AzureFirewallSubnet`, `GatewaySubnet` and `AzureBastionSubnet` (exact names, each with a CIDR); spoke VNets
in workload subscriptions; **peering** hub ↔ spoke; a **UDR 0.0.0.0/0 → firewall private IP** on spoke subnets;
centralised Private DNS zones; and a Management/Identity subscription with Log Analytics.

**Structure:**
```
tenant (kind tenant)
├─ mg_platform (management_group, arrange column)
│  ├─ sub_conn › rg_hub › vnet_hub (10.0.0.0/16) › [GatewaySubnet, AzureFirewallSubnet, AzureBastionSubnet]
│  │                   └─ private_dns_zone (in the RG, outside the VNet)
│  └─ sub_mgmt › entra_id, rg_mgmt › [log_analytics, key_vault]
└─ mg_lz › sub_wl › rg_app (arrange row)
             ├─ vnet_spoke (10.1.0.0/16) › [snet-app (nsg), PrivateEndpointSubnet (nsg) › pe-*]
             └─ group "PaaS" (arrange column, offset_top 60) › sql, storage
external on-prem (tier 0, align_with: vpn gateway)
```
**Edges:** on-prem → VPN GW (`data_flow`, IPsec UDP 500/4500); VPN GW → firewall; `vnet_hub ↔ vnet_spoke` (`peering`);
`snet_app → azure_firewall` (`route`, "UDR 0.0.0.0/0", "next hop 10.0.1.4"); app → PE (`data_flow`, TDS 1433, HTTPS 443);
PE → PaaS (`private_link`); firewall → Log Analytics (`control_plane`, "Diagnostic settings").

**Pitfalls:**
- Drawing Firewall, Bastion or the Gateway outside their mandated subnets, or with the wrong subnet names.
- Long cross-subscription control-plane lines (workload app → platform Key Vault). Workloads normally own their Key Vault,
  so state the link in node `details` instead.
- Putting a "VNet link" edge from the DNS zones to each spoke. Say "linked to hub and spoke VNets" in `details` instead.
- Forgetting `align_with` on the on-prem block. Without it, the ingress line jogs through the tenant header.

## 2. AKS with Private Endpoints

**Reviewers expect:** a private API server; the node subnet (Azure CNI / Overlay) with its CIDR; ingress (Application
Gateway WAF_v2 with AGIC, or an internal LB); egress via UDR to the hub firewall when the cluster is in a spoke; Private
Endpoints for ACR, Key Vault and the data stores; workload identity; Container Insights.

**Structure:** `rg (arrange tiers)` › tier 0 `vnet` [`snet-appgw` › appgw (amber accent), `snet-aks-nodes` › aks,
`snet-pe` (arrange column) › pe-acr, pe-kv, pe-postgres] · tier 1 `group Private PaaS` (column, `offset_top: 60`) ›
acr, kv, pg in the **same order as the PEs** · tier 2 `group Operations` › law, workload identity.

**Edges:** clients → appgw (HTTPS 443); appgw → aks (AGIC, HTTPS 443); aks → each PE (`data_flow` with its port; three or
more of them bundle automatically into one trunk); PE → service (`private_link`, no label: the legend covers it).

**Pitfalls:** don't draw pods or services as Azure icons (AKS is the cluster; Kubernetes objects belong on a separate
detail page). Order the PE column the same way as the PaaS column so the Private Link lines stay straight.

## 3. AI Foundry / private RAG

**Reviewers expect:** the request path (client → app → model and search), with **every** PaaS dependency reached through a
Private Endpoint; the Foundry hub and project relationship; model deployments (name and SKU) on the AI Services node; the
identity that the app uses and its RBAC roles; Private DNS zones; and logging.

**Structure (see the example):** `external Corporate network (align_with the app)` › users (`assumed` if the client path
is not in the IaC). `rg` (arrange tiers):
- tier 0 `vnet` (`stretch: false`) › `snet-aca` (delegated Microsoft.App) › group "cae-… (internal LB)" › container app;
  `snet-private-endpoints` (column) › pe-ais, pe-srch, pe-aih, pe-kv, pe-blob, pe-acr;
- tier 1 `group Private PaaS` (column, `offset_top: 60`) › ai_services (details: deployments), ai_search, ai_foundry
  hub, key_vault, storage, acr, in the PE order;
- tier 2 `group Identity, DNS and operations` › ai_foundry_project, managed_identity (details: roles), private DNS (n
  zones), log_analytics, app_insights.

Set `"settings": {"uniform_node_height": true}` so the PE and PaaS rows line up.

**Edges:** users → app (HTTPS 443); app → pe-ais ("chat + embeddings"), → pe-srch ("hybrid query"), → pe-kv ("secrets"),
→ pe-acr ("image pull"), all HTTPS 443 (these become one bus); PE → service (`private_link`); project → hub
(`control_plane`).

**Pitfalls:**
- Drawing the app → OpenAI call straight to the AI Services account. With public access disabled, the path goes through the PE.
- Four separate RBAC edges from the app. Put the roles on the identity node instead.
- An App Insights → Log Analytics edge inside the same column. Same-column links can't route cleanly (Lucid's loop cuts
  through the labels), so write "workspace-based" in `details`.
- Hub-based Foundry (`azurerm_ai_foundry`) versus Foundry projects on an AI Services account: label which model you are
  drawing, because reviewers will ask.
