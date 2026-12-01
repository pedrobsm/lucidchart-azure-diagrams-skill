# Lucid MCP / Standard Import notes (measured, not assumed)

Everything below was observed by importing JSON through the Lucid MCP server
(`lucid_create_diagram_from_specification`) and exporting PNGs (`lucid_export_document_as_PNG`). The layout engine
depends on these behaviours. If Lucid changes one, update the engine constant named here.

## Tools used

| Tool | Use |
|---|---|
| `get_mcp_resource("lucid://skills/diagram-specification")` | the authoritative Standard Import spec. The create tool requires that you read it first |
| `get_mcp_resource("lucid://shape-libraries/azure-2024/<category>")` | Azure shape catalog. Each entry's `id` is the `className` |
| `lucid_validate_diagram_specification(standard_import_json)` | optional dry run (structure and geometry findings) |
| `lucid_create_diagram_from_specification(title, product="lucidchart", standard_import_json, use_assisted_layout=false)` | create the document. The response carries `documentId`, `editUrl` and `input_preflight` |
| `lucid_export_document_as_PNG(document_id, page=1, bounding_box={x,y,w,h})` | render. `bounding_box` takes canvas coordinates and is good for zoom-in review |

The document JSON is `{"version":1,"pages":[{"id","title","shapes":[...],"lines":[...]}]}`. A page **must** have a `title`.

## Shapes

- **Service icons**: `{"type":"namedShape","className":"FirewallsAzure2024","boundingBox":{...},"text":"..."}`. The
  text renders **below** the icon's bounding box, centred, at the given font size, and does **not** wrap. The engine
  reserves `label_gap + 16 px per line` under each icon and wraps labels itself. Lucid's preflight still reports `text-fit`
  for these shapes. That is a false positive here.
- **Azure containers**: `{"type":"namedContainer","className":"SubscriptionContainerAzure2024"|"ResourceGroupContainerAzure2024"|"VirtualNetworkContainerAzure2024"|"SubnetContainerAzure2024"|"SubnetWithNsgContainerAzure2024", "text": "...", "style": {...}}`
  renders the Azure icon at the top-left and the HTML `text` beside it, inside the top band of about 60 px. `style.stroke`
  (colour, width, `solid`, `dashed` or `dotted`) and `style.fill` **are honoured**, which is how subscriptions get grey dashed
  borders, VNets blue and subnets dotted.
- **Generic containers**: `rectangleContainer` has no `text`. Its `containerTitle` renders as a grey tab **outside and
  above** the box, which does not suit review diagrams. So tenant, management group, region and group headers are a
  separate `text` shape placed inside the top band.
- **z-order** follows array order. The engine emits containers outer → inner, then accent frames, then icons, then text.
- Accent frames (firewall, WAF, NSG) are `rectangleContainer`s around the icon and its label. Connectors attach to the
  **frame**, so all four sides are usable (an icon's bottom side is covered by its label).

## Text

- A shape's HTML `text` honours an explicit `font-size` on the outer `<p>`. Without one, Lucid auto-scales the font to the box.
- **Line labels:** a `<br>` inside a single styled element makes Lucid ignore the font size and auto-scale, so
  multi-line labels came out about 2× larger. One styled paragraph per line keeps the size:
  `<p style="font-size:11px;text-align:center">line 1</p><p style="font-size:11px;text-align:center">line 2</p>`.
- A title and subtitle need two `<p>` elements. With `<br>` the second line lost its left alignment.
- No emoji: Lucid renders them as black boxes.

## Lines

- `lineType: "elbow"` with both endpoint `position`s pinned draws an orthogonal path:
  - between facing left/right sides: horizontal → vertical **at the x-midpoint of the two attach points** → horizontal
    (the same applies to top/bottom, using the y-midpoint);
  - from one side to a perpendicular side: an L-shape;
  - between two sides that face the same way (for example bottom → bottom): Lucid runs out about **40 px** past the farther
    point, then across, then back (`STUB = 40` in the engine). With the default 45 px container padding, that loop lands on
    the parent's border. This is why the engine has an automatic border-clearance pass.
- You cannot set the jog position, and Standard Import has no waypoints. So corridors are controlled through layout: the
  gaps, the alignment, and which attachment sides are chosen.
- `position` on an endpoint must be given on **both** endpoints or neither.
- Label `position` is a fraction of the **rendered path length**. The engine models the same path to place labels.
- `side: "middle"` labels get a white background that masks the line. That background is what makes them readable on busy
  diagrams.
- Several edges from the same side at the same `position` overlap exactly and read as one trunk that forks. The engine
  uses this deliberately for fan-outs of 3 or more same-type edges.

## Preflight

`lucid_create_diagram_from_specification` always runs a geometry preflight. It only blocks structural errors (a missing
field, a bad enum, a duplicate id, an unknown endpoint, a bad colour). Expect these warnings with this skill, and ignore
them:

| rule | why it's expected |
|---|---|
| `text-fit` on `namedShape` icons | labels intentionally render under the icon |
| `shape-clearance` on `*__title` and its first child | container titles sit in the reserved 60 px band |
| `container-padding` (wants 80 px) | this skill's spec uses 45 px sides and bottom, 60 px top, plus auto-padding where connectors need it |
| `connector-geometry-preflight-skipped` | the engine models elbow paths itself (lint rules 5 and 6) |

The findings list is truncated at 50. The legend is therefore built from **labelled line samples** rather than swatch
and text shapes: Lucid does not run shape-clearance on lines, which removed about 40 findings (about 8k tokens) per create
response and stopped real findings from being truncated away. Rows are 46 px apart, which keeps labels 20 px or more apart.
Run `python scripts/layout_to_lucid.py --check` for the engine's own complete lint.

## Shape-library gaps

- There is no dedicated "Microsoft Entra ID" glyph in `azure-2024`. `EntraDomainServicesAzure2024` is the Entra pyramid
  and reads correctly.
- AI Foundry hubs and projects use `AIStudioAzure2024`. Azure AI Search is `CognitiveSearchAzure2024`, in the `app-services`
  category. Log Analytics is in `analytics`, and Private Endpoints are in `other`. Storage Queue, Block Blob and Page Blob are
  in `general`.
