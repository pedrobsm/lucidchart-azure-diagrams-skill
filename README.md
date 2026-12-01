# lucidchart-azure-diagrams

An Agent Skill for Claude Code, GitHub Copilot and Cursor. It produces **clean, architecture-review-ready Azure diagrams
in Lucidchart** through the [Lucid MCP server](https://github.com/lucidsoftware/lucid-mcp-server).

The agent describes *what* the architecture is: containment, services and typed connections. A deterministic,
zero-dependency Python engine decides *where* everything goes. It computes every coordinate, routes every connector
against a measured model of Lucid's elbow lines, lints the geometry, auto-fixes connectors that would run along
container borders, and only then sends the result to Lucid. Finally the agent exports a PNG, inspects it visually, and
iterates until the diagram is presentation-ready.

![Hub-and-spoke landing zone rendered in Lucidchart](docs/images/hub-spoke-landing-zone.png)
<sub>Test 1: hub-and-spoke landing zone, generated from a natural-language description, rendered live in Lucidchart (final iteration).</sub>

![AI landing zone rendered from Terraform](docs/images/terraform-ai-landing-zone.png)
<sub>Test 2: private RAG on Azure AI Foundry, generated from the multi-file Terraform in `examples/terraform-ai-landing-zone` (final iteration).</sub>

---

## Why

LLMs are good at architecture and bad at pixel geometry. When an LLM writes Lucid Standard Import JSON directly, the
results are familiar: child shapes spilling over container titles, cramped icons, arrows through unrelated services,
and labels stacked on each other. This skill splits the job:

| The LLM does | The engine does |
|---|---|
| reads the request, Terraform or Bicep | validates ids, references, containment cycles, and CIDR containment and overlap |
| writes a declarative `topology.json` | sizes containers bottom-up (45 px sides and bottom, 60 px title band) |
| chooses tiers, groups and labels | places nodes on a collision-free grid (icon gaps of 180 px or more horizontally and 130 px or more vertically) |
| inspects the rendered PNG | routes elbow connectors by scoring every side combination against modelled Lucid paths |
| fixes the topology when the PNG shows a defect | places labels clear of icons, titles and other lines, applies the Azure palette, builds the legend, lints |

## Features

- **Strict Azure hierarchy:** Tenant → Management Group → Subscription → Region / Resource Group → VNet (CIDR) →
  Subnet (CIDR, optional NSG) → resources, using Lucid's native Azure 2024 containers and icons.
- **Validation that fails fast:** duplicate or missing ids, unknown services (with "did you mean"), edges to unknown ids,
  containment cycles, a subnet outside its VNet, overlapping subnets, subnets not inside a VNet, and invalid CIDRs.
- **Azure palette:** grey dashed subscriptions and RGs, `#0078D4` VNets, dotted `#2B88D8` subnets, red frames for
  firewalls, amber for WAF, NSG and DDoS. Data paths are solid. Control-plane, identity and telemetry links are dashed.
  Peering is thick and bidirectional. Private Link is purple. Forced routes (UDR) are orange.
- **Typed edges with protocol and port labels:** `data_flow`, `control_plane`, `peering`, `private_link`, `route`.
- **Connector router:** models Lucid's elbow geometry (jog at the midpoint, 40 px same-side loops), avoids icons and
  container titles, spreads attachment points, bundles fan-outs into a single trunk, and keeps lines off container borders
  by growing padding automatically.
- **Label placement:** tries positions along the modelled path and avoids icons, titles, other labels and other lines.
- **Terraform to diagram:** `tf_inventory.py` extracts resources, variables and locals, then drafts a topology whose
  containment comes from real references.
- **A verified catalog of 92 Azure services:** every class name was read from the Lucid MCP shape library and rendered
  live (`docs/images/service-catalog.png`).
- **Token-lean:** a legend that adds no preflight noise, `--find` catalog lookup, and the Lucid spec read only right before
  the first create.
- Python 3.8+ **standard library only**, with no `pip install` step.

---

## Install

### 1. Connect the Lucid MCP server

The skill calls `lucid_create_diagram_from_specification` and `lucid_export_document_as_PNG`.

| Agent | How |
|---|---|
| Claude Code | `claude mcp add --transport http lucid https://mcp.lucid.app/mcp`, then authenticate with `/mcp` (OAuth). Claude.ai and Claude Desktop users can add Lucid from the connector directory instead. |
| GitHub Copilot (VS Code) | add the server to `.vscode/mcp.json`: `{"servers": {"lucid": {"type": "http", "url": "https://mcp.lucid.app/mcp"}}}` |
| Cursor | add it to `~/.cursor/mcp.json` or `.cursor/mcp.json`: `{"mcpServers": {"lucid": {"url": "https://mcp.lucid.app/mcp"}}}` |

See the [Lucid MCP server docs](https://github.com/lucidsoftware/lucid-mcp-server) for admin controls and account requirements.

### 2. Install the skill

The repository root *is* the skill folder (`SKILL.md` + `scripts/` + `references/` + `examples/`).

**Claude Code** (personal, for all projects):
```bash
git clone https://github.com/pedrobsm/lucidchart-azure-diagrams-skill ~/.claude/skills/lucidchart-azure-diagrams
```
For a single project, use `.claude/skills/lucidchart-azure-diagrams/` instead. Claude Code discovers the skill
automatically from its `description`. You can also invoke it explicitly ("use the lucidchart-azure-diagrams skill").

**GitHub Copilot** (agent mode, Agent Skills):
```bash
git clone https://github.com/pedrobsm/lucidchart-azure-diagrams-skill .github/skills/lucidchart-azure-diagrams
```
For personal installs, use your Copilot skills directory if your Copilot version supports one (for example `~/.copilot/skills/`).

**Cursor:** clone it anywhere in the workspace (for example `.cursor/skills/lucidchart-azure-diagrams`). If your Cursor
version doesn't load Agent Skills natively, add a rule that points the agent at the skill:
```markdown
<!-- .cursor/rules/lucidchart-azure-diagrams.mdc -->
---
description: Azure architecture diagrams in Lucidchart
globs:
alwaysApply: false
---
When asked to diagram Azure architecture in Lucid/Lucidchart, follow
.cursor/skills/lucidchart-azure-diagrams/SKILL.md exactly (topology.json → scripts/layout_to_lucid.py → Lucid MCP → PNG review).
```

Requirements: Python 3.8 or later on `PATH`. There are no other dependencies.

### 3. Try it

> *"Draw our hub-and-spoke landing zone in Lucidchart: hub VNet 10.0.0.0/16 with Azure Firewall, VPN Gateway and
> Bastion; one spoke 10.1.0.0/16 with App Service and private endpoints to SQL and Storage; route 0.0.0.0/0 via the
> firewall."*

> *"Diagram the Terraform in ./infra in Lucid."*

---

## How it works

```
request / *.tf / Bicep ─► topology.json ─► layout_to_lucid.py ─────────────► Lucid Standard Import JSON
                              ▲             validate → measure (bottom-up)        │
                              │             → place → route → label → lint        ▼
                              │             → auto-fix border hugging   lucid_create_diagram_from_specification
                              └─ fix ◄─ visual review ◄─ lucid_export_document_as_PNG
```

1. **Validate.** Check the schema, ids, references, cycles, nesting rules, CIDR containment and overlap, and edge types.
2. **Measure, bottom-up.** Node footprints are the icon plus wrapped label lines. Containers wrap their children's
   arrangement (`row`, `column`, `grid` or `tiers`), then add padding: 45 px sides and bottom, and a 60 px title band.
   The title band also widens to fit long names and CIDRs.
3. **Place.** Give siblings absolute positions, stretch rows and columns to equal sizes (optional), and align top-level
   blocks to their ingress node (`align_with`).
4. **Route.** For every edge, try each allowed side pair and model Lucid's path for it. Score each path for crossed icons
   or labels, crossed container titles, shared corridors, lines hugging borders, length and bends, and keep the cheapest.
   Same-type fan-outs of three or more edges share a trunk.
5. **Label.** Try positions along the path and avoid icons, titles, other labels and other lines.
6. **Lint and auto-fix.** Check overlaps, padding, title clearance, edges through nodes, shared corridors, and duplicate
   labels. If a connector runs along a container border, grow that container's padding (or slide the block) and lay out
   again, for up to four passes.

The measured Lucid behaviours behind this are documented in [`references/lucid-schema-notes.md`](references/lucid-schema-notes.md).

### Minimal `topology.json`

```json
{
  "title": "Web app with private SQL",
  "children": [
    { "id": "rg", "kind": "resource_group", "label": "rg-web", "details": "West Europe", "children": [
      { "id": "vnet", "kind": "vnet", "label": "vnet-web", "cidr": "10.10.0.0/16", "children": [
        { "id": "snet_app", "kind": "subnet", "label": "snet-app", "cidr": "10.10.1.0/24", "nsg": true,
          "children": [ { "id": "app", "service": "app_service", "label": "App Service", "sku": "P1v3" } ] },
        { "id": "snet_pe", "kind": "subnet", "label": "snet-pe", "cidr": "10.10.2.0/24",
          "children": [ { "id": "pe_sql", "service": "private_endpoint", "label": "pe-sql" } ] } ] },
      { "id": "sql", "service": "sql_database", "label": "Azure SQL", "sku": "GP Gen5 2 vCore" } ] }
  ],
  "edges": [
    { "from": "app", "to": "pe_sql", "type": "data_flow", "protocol": "TDS", "port": "1433" },
    { "from": "pe_sql", "to": "sql", "type": "private_link" }
  ]
}
```

Full schema: [`references/topology-schema.md`](references/topology-schema.md). Patterns:
[`references/azure-patterns.md`](references/azure-patterns.md). Services: [`references/service-catalog.md`](references/service-catalog.md).

### CLI

```bash
python scripts/layout_to_lucid.py topology.json -o .tmp/diagram.lucid.json   # build (compact JSON)
python scripts/layout_to_lucid.py topology.json --check                      # validate + lint only
python scripts/layout_to_lucid.py topology.json -o out.json --pretty --report .tmp/report.json
python scripts/layout_to_lucid.py --find "front door"                        # look up a service key
python scripts/layout_to_lucid.py --list-services                            # verified catalog (markdown)

python scripts/tf_inventory.py ./infra                       # inventory JSON (resources, attributes, references)
python scripts/tf_inventory.py ./infra --draft .tmp/topology.draft.json
```
Exit codes: `0` ok, `1` geometry errors, `2` topology errors, `3` I/O. Pass the output file's contents to
`lucid_create_diagram_from_specification` with `use_assisted_layout: false`.

### Tests

```bash
python -m unittest discover -s tests -v
```
There are 23 stdlib tests. They cover the validation errors, geometry invariants (clearance, title band, padding),
determinism, input immutability, the elbow path model, label markup, and the Terraform inventory and draft for the
example.

---

## Live test results

Both tests ran end to end against a live Lucidchart account through the Lucid MCP server. Each render was exported to
PNG, inspected visually (whole page plus zoomed crops), and fixed in the engine or the topology before re-rendering.
Temporary renders stayed in `.tmp/`, which git ignores. Only the final, clean renders are committed, in `docs/images/`.

### Test 1: hub-and-spoke Azure landing zone (natural language)

`examples/hub-spoke-landing-zone/topology.json`: tenant → Platform and Landing Zones MGs; Connectivity subscription
(hub `10.0.0.0/16` with Azure Firewall, VPN Gateway, Bastion and Private DNS zones); Management/Identity subscription
(Entra ID, Log Analytics, Key Vault); Workload subscription (spoke `10.1.0.0/16` with an App Service subnet, a
`PrivateEndpointSubnet` to Azure SQL and Storage, and a UDR `0.0.0.0/0` routed through the firewall). 13 nodes, 18
containers, 9 edges.

| Iteration | Defects found in the PNG | Fix (engine or topology) |
|---|---|---|
| 1 | multi-line edge labels rendered about 2× larger; subtitle centred; the UDR line crossed the Bastion icon; three elbows shared one corridor; peering and UDR labels collided; `TDS`/`HTTPS` labels stacked; the S2S line jogged through the "Platform" title; Private Link lines snaked back because PaaS sat below the VNet | measured Lucid's elbow geometry and wrote a **path-model router** (side scoring, icon and title avoidance, corridor penalty); a **label placer**; per-line `<p>` labels; two-paragraph title; `align_with`; PaaS moved to the right of the spoke |
| 2 | multi-line labels still large (`<br>` inside a styled `<p>`); app → platform Key Vault edge shared the peering corridor; S2S label sat on a border | probed line-label markup in Lucid (one `<p>` per line works); dropped the atypical cross-MG Key Vault edge; wider root gap |
| 3 | clean at overview scale; zoom showed a Private Link jog hugging the spoke VNet border, and the DNS "VNet link" jog on the Platform MG border | **border-hugging lint**; `uniform_node_height` + `offset_top` to align PE and PaaS rows (making the lines straight); DNS link folded into node details |
| 4 | the UDR's bottom loop ran about 5 px from the spoke VNet border and its label touched the Management subscription border (Lucid's same-side loop stub is about 40 px, not 28) | `STUB = 40`; **automatic border-clearance pass** (grow padding or slide the foreign block, then re-layout) |
| 5 | none (whole page plus zoomed crops) | final |

### Test 2: Terraform to Lucidchart (AI landing zone)

`examples/terraform-ai-landing-zone/`: 8 files and 34 `azurerm` resources (VNet, delegated ACA subnet, PE subnet, NSGs,
AI Services with gpt-4o and embedding deployments, AI Foundry hub and project, AI Search, Container Apps environment and
app, ACR, Key Vault, Storage, six Private Endpoints, seven Private DNS zones, a UAMI and RBAC). `tf_inventory.py`
resolved every name through variables and locals, and derived the containment and the six Private Link edges from
references. The refined topology has 19 nodes, 8 containers and 12 edges.

| Iteration | Defects found | Fix |
|---|---|---|
| draft | lint: shared corridors and edges through nodes; one RBAC edge attributed to the wrong principal | `tf_inventory` resolves user-assigned identity consumers only; manual refinement into tiers (VNet, then Private PaaS, then Identity/DNS/Ops) |
| 1 | four fan-out edges left the app at four heights and tangled near the icon; a label sat on a parallel line; the ACA subnet was stretched mostly empty | **fan-out bundling** (one shared stub and trunk); label penalty for sitting on another edge's line; `stretch: false` |
| 2 | the bus trunk ran 3 px from the ACA subnet border | border-hugging lint, then `snet_aca.right` auto-padding (the engine now fixes this by itself) |
| 3 | none | final |

### Skill evaluation (with vs without the skill)

Three realistic prompts live in [`evals/`](evals/): a hub with two spokes and ExpressRoute, the Terraform AI landing
zone, and a small Front Door web app. Each case runs as a dry run (it produces `diagram.lucid.json` without creating a
Lucid document). The deterministic grader (`python evals/grade.py <iteration-dir>`) checks eight things per case:
structural validity, no overlaps, nothing straddling a container edge, title bands kept clear, required CIDRs, required
services and links, placement rules, and no connector crossing a container title (paths modelled with Lucid's measured
elbow geometry).

| configuration | pass rate | mean tokens | mean time |
|---|---|---|---|
| no skill | 92% | 166k | 634 s |
| skill v1.0 (initial) | 88% | 94k | 274 s |
| **skill v1.1 (current)** | **100%** | **86k** | **187 s** |

Without the skill, agents built their own geometry checkers from scratch (11 to 48 tool calls, up to 18 minutes per
diagram). The v1.1 changes came out of this evaluation:
- a lint rule for connectors crossing container titles (v1.0 shipped that defect silently in 3 of 3 cases);
- a legend made of line samples, which adds no Lucid preflight noise (about 40 fewer findings, roughly 8k tokens, per create);
- `assumed` on containers;
- `--find` catalog lookup, and the Lucid spec read deferred until right before the first create;
- a fix for `align_with` stacking blocks when no tiers were given.

### Catalog smoke test

All 92 catalog services were rendered in one document to confirm that every `className` resolves to an icon
(`docs/images/service-catalog.png`). The AKS pattern (`examples/aks-private-endpoints`) passes the engine lint but has
not been rendered live yet.

---

## Repository layout

```
SKILL.md                         agent instructions (triggers, workflow, review checklist)
scripts/layout_to_lucid.py       validation + layout + routing + lint + auto-fix → Lucid JSON
scripts/azure_catalog.py         verified services, containers, edge styles, accents
scripts/tf_inventory.py          Terraform inventory + draft topology
references/topology-schema.md    full topology.json schema
references/azure-patterns.md     hub-and-spoke, AKS + PE, AI Foundry RAG blueprints
references/lucid-schema-notes.md measured Lucid rendering behaviour + expected preflight noise
references/service-catalog.md    generated catalog table
examples/                        validated topologies (+ Terraform sample)
docs/images/                     final renders exported from Lucidchart
tests/test_layout.py             stdlib unit tests
evals/                           eval prompts + deterministic grader (claude plugin eval layout)
```

## Limitations

- Lucid decides the elbow jog position (the midpoint) and the same-side stub (about 40 px). The engine works around both
  through layout, but very dense pages can still need a human nudge. The lint names the edge and suggests the knob.
- One page per topology. For more than about 25 nodes, split into an overview page and detail pages.
- Bicep and ARM are mapped by the agent following `SKILL.md`. Only Terraform has a parser.
- Lucid's own create preflight reports expected false positives (icon `text-fit`, legend spacing). See
  [`references/lucid-schema-notes.md`](references/lucid-schema-notes.md).

## Credits

- Lucid MCP authoring conventions (Standard Import, `namedShape`/`namedContainer`, the validate → create → export loop)
  are adapted from [lucidsoftware/lucid-mcp-server](https://github.com/lucidsoftware/lucid-mcp-server) (MIT). Lucid's
  trademarks are not covered by that license.
- Azure diagramming conventions (VNet and subnet containers carrying CIDRs, protocol and port labels on every flow,
  monitoring outside the network, a cap on cross-zone dashed lines) were inspired by
  [thomast1906/github-copilot-agent-skills](https://github.com/thomast1906/github-copilot-agent-skills). No text or
  code was copied, because that repository has no license.
- Azure service icons render from Lucid's Azure 2024 shape library. Microsoft and Azure names are trademarks of Microsoft.

## License

[MIT](LICENSE)
