# `topology.json` schema (v1.0)

A topology describes **structure and relationships only**. It contains no coordinates. `scripts/layout_to_lucid.py`
turns it into Lucid Standard Import JSON.

```jsonc
{
  "schema_version": "1.0",
  "title": "AI Landing Zone - Private RAG",          // diagram title (also the page title)
  "page_title": "optional shorter page tab name",
  "metadata": {                                     // shown under the title, joined with " · "
    "subtitle": "...", "version": "v1.0", "author": "...", "date": "2026-11-30", "source": "Terraform: ..."
  },
  "settings": { "uniform_node_height": true },      // optional layout overrides (see below)
  "arrange": "tiers",                               // how top-level blocks are arranged
  "legend": { "position": "right" },                // or "bottom", or false to hide it
  "children": [ /* containers and nodes, nested */ ],
  "edges":    [ /* typed connections */ ]
}
```

## Two equivalent forms

- **Nested:** each container has `children`. This is the easiest to read and write.
- **Flat:** top-level `containers: [...]` and `nodes: [...]`, each item with `"parent": "<container id>"`. This is
  convenient when the topology is generated from IaC. The engine detects containment cycles and missing parents.
  You can mix both forms.

## Containers

| field | type | meaning |
|---|---|---|
| `id` | string | required, unique. Starts with a letter, then `[A-Za-z0-9_.-]`, 64 characters or fewer |
| `kind` | string | `tenant`, `management_group`, `subscription`, `region`, `resource_group`, `vnet`, `subnet`, `group`, `external` (aliases: `mg`, `sub`, `rg`, `snet`, `zone`, `on_premises`, `internet`) |
| `label` | string | title shown in the container header |
| `cidr` | string or list | VNet or subnet address space. Validated: each subnet must fit inside its VNet, siblings must not overlap, and the engine warns when VNets overlap |
| `details` | string | extra header text, for example a region or "delegated: Microsoft.App" |
| `assumed` | bool | appends `(?)` to the title (for example, an invented subscription or RG name) and adds the assumption row to the legend |
| `nsg` | bool | subnet only: uses the "Subnet with NSG" icon |
| `arrange` | `row`, `column`, `grid`, `tiers` | how the children are laid out. Defaults to `row`. Node-only containers with more than 4 nodes default to `grid` |
| `columns` | int | column count for `grid` |
| `tiers` | list | explicit tier order for `arrange: "tiers"`. Otherwise numeric tiers are sorted and strings keep their first-seen order |
| `tier` | int or string | the column this item belongs to when its parent uses tiers |
| `stretch` | bool | equalise sibling container sizes per row and column. Defaults to `true`. Set `false` when it leaves big empty areas |
| `align` | `left`, `center`, `right` | content alignment inside the container. Defaults to `center` |
| `offset_top` | number | extra space under the header. Use it to align rows across sibling columns (for example, a PaaS column next to a VNet: `60`) |
| `margin_top`, `margin_left` | number | extra space *before* this container inside its parent |
| `align_with` | node id | top-level blocks only: slide vertically so the block's first node lines up with this node, which makes the connecting line straight |
| `style` | object | override `stroke`, `width`, `style`, `fill` (hex colours) |
| `children` | list | nested containers and nodes |

Nesting rules the validator enforces:
- `subnet` must be a direct child of `vnet` (error);
- a `vnet` cannot be nested in a `vnet` or `subnet` (error);
- a node sitting directly in a VNet gets a warning: put it in a subnet, or outside the VNet if it is PaaS;
- monitoring services inside a VNet or subnet get a warning;
- an inverted hierarchy, for example a subscription inside a resource group, gets a warning.

## Nodes

| field | type | meaning |
|---|---|---|
| `id` | string | required, unique |
| `service` | string | key or alias from `references/service-catalog.md`, or `generic` for a plain labelled card |
| `label` | string | first label line (bold). Defaults to the service's display name |
| `sku` | string | second line (grey) |
| `details` | string or list | further grey lines, for example IPs or "deployments: gpt-4o" |
| `assumed` | bool | appends `(?)` and adds an "assumption" row to the legend |
| `accent` | `red`, `amber`, `none` | security frame. Defaults come from the catalog (firewalls are red; WAF, NSG and DDoS are amber) |
| `note` | string | Lucid shape note, shown on hover |
| `source` | string | provenance, for example a Terraform address. Stored as Lucid `customData` |
| `lucid_class` | string | escape hatch for a Lucid class name that is not in the catalog. It produces a warning, so render-check it once |

Labels wrap at about 26 characters. Keep labels short and put configuration in `sku` and `details`.

## Edges

| field | type | meaning |
|---|---|---|
| `from`, `to` | id | any node or container (for example, VNet → VNet for peering, or subnet → firewall for a UDR) |
| `type` | string | `data_flow` (default), `control_plane`, `peering`, `private_link`, `route`. Aliases: `identity`, `monitoring`, `telemetry` → `control_plane`; `udr` → `route`; `private_endpoint` → `private_link` |
| `label` | string | first label line |
| `protocol`, `port` | string | second label line, for example `HTTPS 443`. Required in spirit for `data_flow`: the engine warns if a data flow has no label |
| `bidirectional` | bool | draw an arrow at both ends. Defaults to `true` for peering |
| `from_side`, `to_side` | `left`, `right`, `top`, `bottom` | pin the attachment sides. Otherwise the router chooses |
| `label_position` | 0-1 | force the label position along the path |
| `line_type` | `straight`, `elbow` | force the Lucid line type |
| `color` | hex | override the stroke colour |
| `id` | string | optional. Otherwise generated as `e<n>_<from>_<to>` |

## Settings (all optional)

| key | default | meaning |
|---|---|---|
| `icon_size` | 64 | icon slot (square). Icons keep their native aspect ratio and are bottom-aligned |
| `node_width` | 200 | footprint width reserved for the icon and its label column |
| `node_gap_x`, `node_gap_y` | 180, 130 | minimum icon-edge spacing between sibling nodes |
| `min_clearance` | 60 | minimum gap between any two node footprints |
| `pad_side`, `pad_bottom`, `pad_top` | 45, 45, 60 | container inner padding. The top band holds the title and CIDR |
| `container_gap` | 80 | gap between sibling containers (the connector corridor) |
| `root_gap` | 140 | gap between top-level blocks |
| `max_row_nodes` | 4 | node-only containers wrap into a grid after this many nodes |
| `uniform_node_height` | false | give every node the same footprint height, which aligns rows across columns |
| `stretch` | true | global default for container stretching |
| `legend` | true | draw the legend |
