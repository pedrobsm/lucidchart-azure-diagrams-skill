---
name: lucidchart-azure-diagrams
description: >-
  Generate clean, architecture-review-ready Azure diagrams in Lucidchart through the Lucid MCP server.
  The agent describes the architecture as a declarative topology.json (Tenant/Management Group ->
  Subscription -> Resource Group -> VNet -> Subnet -> resources, plus typed edges) and a deterministic,
  zero-dependency Python layout engine computes every coordinate, routes connectors, and lints the
  geometry before anything is sent to Lucid. Then the agent exports a PNG, inspects it visually, and fixes
  defects until it is presentation-ready.
  USE FOR: "draw/diagram/visualize this Azure architecture in Lucid/Lucidchart", hub-and-spoke or
  landing-zone diagrams, AKS/App Service/Container Apps with Private Endpoints, AI Foundry / RAG
  architectures, turning Terraform (*.tf) or Bicep into an Azure diagram, architecture review boards.
  DO NOT USE FOR: AWS/GCP diagrams, sequence diagrams, ERDs, flowcharts, or draw.io output.
license: MIT
metadata:
  author: lucidchart-azure-diagrams contributors
  version: 1.1.0
  last-updated: 2026-11-30
  requires: Lucid MCP server (tools lucid_create_diagram_from_specification, lucid_export_document_as_PNG), Python 3.8+
---

# Lucidchart Azure Diagrams

You never place shapes by hand. You write **what** exists (`topology.json`). The script decides **where** it goes,
and the PNG review proves it reads well.

```
request / Terraform / Bicep ──► topology.json ──► scripts/layout_to_lucid.py ──► Lucid Standard Import JSON
                                     ▲                    (validate · layout · route · lint · auto-fix)
                                     │                                   │
                                     └──── fix topology ◄── inspect PNG ◄── lucid_create_diagram_from_specification
                                                                             lucid_export_document_as_PNG
```

Paths below are relative to this skill's folder. Run scripts with `python` (or `python3`).

## Step 0 - Preconditions

1. Confirm the Lucid MCP tools exist: `lucid_create_diagram_from_specification` and `lucid_export_document_as_PNG`.
   They are often deferred, so load them before use. If they are missing, stop and tell the user to connect the
   Lucid MCP server (see README).
2. Never guess Lucid class names. Look a service up with `python scripts/layout_to_lucid.py --find <term>`. That's a
   one-line answer, so you don't need to read the 10 KB `references/service-catalog.md`. Every catalog entry has been
   rendered live. Unknown names fail with "did you mean" suggestions.

**Token budget.** Most of the cost of this workflow is payload: the JSON you pass to Lucid, Lucid's preflight report,
and the PNGs. Load the reference files only when the case needs them. Iterate on `--check` output, which is free,
rather than on renders. Create a document only once the lint is clean, and export one full-page PNG plus at most two
zoomed crops per round.

## Step 1 - Build `topology.json`

Work out the containment first, then the flows. Schema: `references/topology-schema.md`. Starting points:
`references/azure-patterns.md`, `examples/*/topology.json`.

**From natural language:** list the subscriptions, resource groups, VNets and subnets (with CIDRs), then the
resources and where each one lives, then the edges. Ask at most one clarifying question, and only if the containment
is genuinely ambiguous. Otherwise assume, and mark anything assumed with `"assumed": true`. That works on nodes and
containers, for example an invented subscription or RG name. Assumed items render with `(?)`, and the legend explains
the mark.

**From Terraform:**
```bash
python scripts/tf_inventory.py path/to/terraform --draft .tmp/topology.draft.json
```
The draft gets containment from real references: `resource_group_name`, `virtual_network_name`, `subnet_id`,
`infrastructure_subnet_id`, `container_app_environment_id`. It gets Private Link edges from
`private_service_connection`, RBAC edges from `azurerm_role_assignment`, and SKUs and model deployments from attributes.
Then refine it by hand. That step is required. Read the `.tf` files and:
- add the **data-flow edges** (who calls whom, protocol and port). IaC rarely states these, so derive them from app
  settings, env vars, ingress and NSG rules;
- group PaaS into logical `group` containers (for example "Private PaaS"). Put identity, DNS and monitoring in their
  own zone, outside the VNet;
- order columns left → right with `tier` or `arrange` (ingress → compute → private endpoints → PaaS → operations);
- collapse noise: Private DNS zones become one node, and a role assignment becomes node `details` or one edge;
- keep the `source` field (the Terraform address) on nodes. It becomes Lucid `customData`.

**From Bicep or ARM:** there is no parser. Read the files and map each `Microsoft.*` type the same way. The
`TF_MAP` table in `scripts/tf_inventory.py` gives the equivalent service keys.

### Rules that keep diagrams review-ready
- Hierarchy is strict: Subscription › Resource Group › VNet › Subnet › resource. A subnet must be a direct child of a
  VNet, and the engine errors otherwise. Every VNet and subnet carries `cidr`. The engine checks that subnets fit inside
  the VNet and don't overlap.
- PaaS services stay **outside** subnets. Only their Private Endpoints live in a subnet. Draw `PE → service` as a
  `private_link` edge.
- Monitoring (Log Analytics, App Insights, Sentinel) never sits inside a VNet. Global or tenant-level things (Entra ID,
  Front Door, DNS zones) sit outside regional or network containers.
- Every `data_flow` has a protocol and port (`"protocol": "HTTPS", "port": "443"`). Labels stay 2 lines or fewer, about 24
  characters per line.
- Draw at most about 2 long cross-zone control-plane lines. Fold the rest into node `details` (for example "RBAC: OpenAI
  User"). Never draw the same relationship twice.
- Put the main path left → right. Use `align_with` on an external block (on-premises, users) so its ingress line is
  straight.
- Aim for 25 nodes or fewer per page. For more than that, make an overview diagram plus detail diagrams.

## Step 2 - Lay out and lint (deterministic)

```bash
python scripts/layout_to_lucid.py topology.json -o .tmp/diagram.lucid.json
```
- Exit code `2`: topology errors (missing or duplicate ids, unknown service, an edge to an unknown id, a containment cycle,
  bad or overlapping CIDRs). Fix them and re-run. Unknown services print "did you mean" suggestions.
- Exit code `1`: geometry errors (overlap, padding). These shouldn't happen. Report them as a bug, with the topology.
- `WARN layout` lines are the pre-render review. Fix them **before** rendering:

| Warning | Fix in `topology.json` |
|---|---|
| `edge X passes through node Y` | reorder children or tiers so the endpoints are adjacent; set `from_side`/`to_side`; or drop the edge |
| `edge X crosses the title of C` | the line would strike through a container's name or CIDR. Move the endpoint so the path stays below the title band (for example, put that node in another tier), set sides, or fold the relation into node `details`. Telemetry edges are the usual cause |
| `edges X and Y share a corridor` | move one endpoint to another tier, use different sides, or merge the edges |
| `edge X runs along the border of C` | normally fixed automatically (`INFO auto-padding`). If it persists, set `align` on C or add `margin_top` |
| `label could not find a clear spot` | shorten the label, or set `label_position` (0-1) |
| `share endpoint ... same label` | make the labels say what differs |

`INFO auto-padding …` is expected. The engine grew a container, or slid a block, so that a connector doesn't run on a
border.

## Step 3 - Create in Lucid

The create tool requires you to read `lucid://skills/diagram-specification` before your first call in a session
(about 10 KB). Read it here, once, with the MCP resource tool. Don't read it earlier: dry runs and lint iterations never
need it, and this skill already encodes what matters from it (`references/lucid-schema-notes.md`).

Then call `lucid_create_diagram_from_specification` with:
- `title`: the diagram title,
- `product`: `"lucidchart"`,
- `use_assisted_layout`: **`false`** (always; assisted layout would discard the computed geometry),
- `standard_import_json`: the **exact file contents** of `.tmp/diagram.lucid.json`. Read the file and pass it verbatim. Do not
  re-type or "fix" it.

The create response includes Lucid's `input_preflight`. These findings are **expected noise** for this skill and can be
ignored:
- `text-fit` on service icons: icon labels deliberately render *below* the 64 px icon, and the engine reserves the space;
- `container-padding` (Lucid wants 80 px; this skill uses 45 px sides and bottom plus a 60 px title band);
- `shape-clearance` between a container title (`*__title`) and its first child;
- `connector-geometry-preflight-skipped`: the engine already models elbow paths.

The engine's `--check` lint covers more than Lucid's preflight does, and it is not truncated.

Act on anything else, especially an `error`. Keep the returned `documentId`.

## Step 4 - Export the PNG and inspect it (mandatory)

1. Call `lucid_export_document_as_PNG(document_id)`. The image appears inline. Save a copy under `.tmp/` if the host gives a path.
2. Inspect the whole page, then zoom into dense regions with `bounding_box` (canvas coordinates, about 1400×700 crops).
3. Audit against this checklist and note every defect:
   - [ ] every container title and CIDR is readable and not overlapped by a child, line or label;
   - [ ] no icon label is clipped or collides with another label, icon or line;
   - [ ] no connector passes through an icon or label, or runs on top of a container border;
   - [ ] every edge label is the same small size (about 11 px) and sits on its own line, not on another line;
   - [ ] arrows point the right way, peering is bidirectional, and no line is ambiguous where it crosses others;
   - [ ] the hierarchy reads correctly (sub › RG › VNet › subnet), PaaS sits outside subnets, and monitoring sits outside the VNet;
   - [ ] the legend shows only the edge types, container kinds and accents that are used;
   - [ ] no large empty areas inside containers. If there are, set `"stretch": false` on the parent.
4. Fix the defects **in `topology.json`** (structure, order, sides, labels, `align`, `margin_top`, `offset_top`, `stretch`),
   then repeat Steps 2-4. Never hand-edit the generated Lucid JSON. Two or three iterations is normal.
5. Finish only when the checklist passes. Then give the user the Lucid edit URL, a one-line summary of the assumptions, and
   any defects you knowingly left in.

## Quick reference

- Node: `{"id", "service", "label", "sku", "details", "tier", "assumed", "note", "source", "accent"}`
- Container: `{"id", "kind", "label", "cidr", "details", "assumed", "nsg", "arrange", "columns", "tiers", "align", "stretch", "offset_top", "margin_top", "margin_left", "align_with", "children"}`
- Edge: `{"from", "to", "type", "label", "protocol", "port", "from_side", "to_side", "label_position", "bidirectional"}`
- Edge types: `data_flow` (solid black), `control_plane` (dashed grey: identity, telemetry, management), `peering`
  (thick blue, both arrows), `private_link` (dashed purple), `route` (dashed orange, UDR / forced tunnelling).
- Security accents are automatic: a red frame for firewalls, amber for WAF, NSG and DDoS. Override with `"accent": "none"`.
- `python scripts/layout_to_lucid.py --find <term>` looks up one service. `--list-services` prints the whole verified catalog.

## Files

- `scripts/layout_to_lucid.py`: validation, layout, routing, legend, lint and auto-fix (stdlib only)
- `scripts/azure_catalog.py`: verified service, container and edge styles. Extend it here.
- `scripts/tf_inventory.py`: Terraform inventory and draft topology (stdlib only)
- `references/topology-schema.md`: the full schema
- `references/azure-patterns.md`: hub-and-spoke, AKS with private endpoints, and AI Foundry / RAG blueprints
- `references/lucid-schema-notes.md`: measured Lucid rendering behaviour that the engine relies on
- `references/service-catalog.md`: service keys, aliases, Lucid classes and styles
