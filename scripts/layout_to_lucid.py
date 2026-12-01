#!/usr/bin/env python3
"""Deterministic layout engine: topology.json -> Lucid Standard Import JSON.

The LLM describes *what* is in the architecture (containment, services, edges);
this script decides *where* everything goes. Coordinates are never guessed.

Usage:
    python layout_to_lucid.py topology.json -o diagram.lucid.json
    python layout_to_lucid.py topology.json --check        # validate + lint only
    python layout_to_lucid.py topology.json -o out.json --pretty --report report.json

Then pass the output file's contents as ``standard_import_json`` to the Lucid MCP
tool ``lucid_create_diagram_from_specification`` with ``use_assisted_layout=false``.

Exit codes: 0 ok, 1 geometry lint errors, 2 topology validation errors, 3 I/O.
Python 3.8+ standard library only.
"""

import argparse
import difflib
import html
import ipaddress
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from azure_catalog import (  # noqa: E402
    ACCENTS, CONTAINER_ALIASES, CONTAINERS, EDGE_ALIASES, EDGES, SERVICES,
    SUBNET_NSG_CLS, resolve_service,
)

ENGINE_VERSION = "1.1.0"
ACCENT_PAD = 14  # px between an accent frame and its icon/label

# --------------------------------------------------------------------------
# Layout constants (all overridable through topology "settings")
# --------------------------------------------------------------------------
DEFAULTS = {
    "icon_size": 64,          # square slot for every service icon
    "node_width": 200,        # footprint width reserved for icon + label column
    "label_gap": 8,           # icon bottom -> first label line
    "label_line_height": 16,
    "label_chars": 26,        # wrap width (characters) for node labels
    "node_gap_x": 180,        # minimum icon-edge to icon-edge horizontal spacing
    "node_gap_y": 130,        # minimum icon-edge to icon-edge vertical spacing
    "min_clearance": 60,      # minimum gap between any two footprints
    "pad_side": 45,           # container inner padding, left/right
    "pad_bottom": 45,         # container inner padding, bottom
    "pad_top": 60,            # container header band (title + CIDR)
    "container_gap": 80,      # gap between sibling containers (edge corridor)
    "root_gap": 140,          # gap between top-level blocks
    "min_container_w": 280,
    "min_container_h": 150,
    "max_row_nodes": 4,       # auto-grid wraps node-only containers after this
    "margin": 40,
    "title_height": 70,
    "legend": True,
    "legend_width": 340,
    "stretch": True,          # equalise sibling container sizes in rows/columns
    "uniform_node_height": False,  # give every node the tallest label block (aligns rows across containers)
}

ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,63}$")
SIDES = {"left": (0.0, None), "right": (1.0, None), "top": (None, 0.0), "bottom": (None, 1.0)}


class TopologyError(Exception):
    pass


# --------------------------------------------------------------------------
# Model
# --------------------------------------------------------------------------
class Item:
    def __init__(self, raw, parent_id=None):
        self.raw = raw
        self.id = raw.get("id")
        self.parent_id = raw.get("parent", parent_id)
        self.parent = None
        self.children = []
        self.is_container = False
        self.kind = None
        self.depth = 0
        self.w = self.h = 0.0
        self.rx = self.ry = 0.0   # position relative to parent's top-left
        self.ax = self.ay = 0.0   # absolute
        # node only
        self.service = None
        self.entry = None
        self.icon_w = self.icon_h = 0.0
        self.icon_dx = self.icon_dy = 0.0
        self.label_lines = []
        self.accent = None
        self.generic = False

    # absolute bounding box of the shape Lucid will receive (icon for nodes)
    def shape_box(self):
        if self.is_container or self.generic:
            return (self.ax, self.ay, self.w, self.h)
        return (self.ax + self.icon_dx, self.ay + self.icon_dy, self.icon_w, self.icon_h)

    def footprint(self):
        return (self.ax, self.ay, self.w, self.h)

    def body_boxes(self):
        """Boxes that connectors must not cross: icon + label (or frame/card)."""
        if self.is_container or self.generic:
            return [self.footprint()]
        if self.accent:
            return [self.attach_box()]
        ix, iy, iw, ih = self.shape_box()
        lw = getattr(self, "label_w", iw)
        lx = self.ax + (self.w - lw) / 2.0
        return [(ix, iy, iw, ih), (lx, iy + ih, lw, self.ay + self.h - (iy + ih))]

    # shape that connectors attach to: accent frame when present, else the icon
    def attach_id(self):
        return self.id + "__accent" if self.accent else self.id

    def attach_box(self):
        if self.accent:
            return (self.ax + self.frame_dx, self.ay, self.frame_w, self.h)
        return self.shape_box()

    def __repr__(self):
        return "<%s %s>" % ("C" if self.is_container else "N", self.id)


# --------------------------------------------------------------------------
# Parsing and validation
# --------------------------------------------------------------------------
def _norm(s):
    return str(s).strip().lower().replace("-", "_").replace(" ", "_")


def parse_topology(topo):
    errors, warnings = [], []
    if not isinstance(topo, dict):
        raise TopologyError("topology root must be a JSON object")

    items = {}
    order = []

    def add(raw, parent_id, path):
        if not isinstance(raw, dict):
            errors.append("%s: every item must be an object" % path)
            return
        iid = raw.get("id")
        if not iid:
            errors.append("%s: missing required 'id'" % path)
            return
        if not ID_RE.match(str(iid)):
            errors.append("%s: id '%s' must start with a letter and use only letters, digits, '_', '-', '.' (max 64)" % (path, iid))
        if iid in items:
            errors.append("%s: duplicate id '%s'" % (path, iid))
            return
        it = Item(raw, parent_id)
        items[iid] = it
        order.append(it)
        for i, ch in enumerate(raw.get("children", []) or []):
            add(ch, iid, "%s.children[%d]" % (iid, i))

    for i, raw in enumerate(topo.get("children", []) or []):
        add(raw, None, "children[%d]" % i)
    # flat forms: "containers" and "nodes" with explicit "parent"
    for key in ("containers", "nodes"):
        for i, raw in enumerate(topo.get(key, []) or []):
            add(raw, None, "%s[%d]" % (key, i))

    if not order:
        errors.append("topology has no items: provide 'children' (nested) or 'containers'/'nodes' (flat with 'parent')")

    # classify
    for it in order:
        raw = it.raw
        kind = raw.get("kind")
        if kind is not None:
            kind = _norm(kind)
            kind = CONTAINER_ALIASES.get(kind, kind)
        if kind in CONTAINERS or (raw.get("children") and kind is None):
            it.is_container = True
            it.kind = kind or "group"
            if "service" in raw:
                warnings.append("%s: containers ignore 'service'" % it.id)
        elif kind not in (None, "node", "resource"):
            errors.append("%s: unknown kind '%s'. Containers: %s. Nodes use 'service' (kind may be omitted)." % (
                it.id, raw.get("kind"), ", ".join(sorted(CONTAINERS))))
        else:
            svc = raw.get("service")
            if raw.get("lucid_class"):
                it.service = _norm(svc or "custom")
                it.entry = {"cls": raw["lucid_class"], "label": raw.get("label", it.id),
                            "category": raw.get("category", "custom"), "aspect": (120, 120)}
                warnings.append("%s: uses lucid_class override '%s' (not in the verified catalog; render-check it)" % (it.id, raw["lucid_class"]))
            elif svc and _norm(svc) == "generic":
                it.service, it.generic = "generic", True
                it.entry = {"cls": None, "label": raw.get("label", it.id), "category": "generic"}
            else:
                key, entry = resolve_service(svc)
                if not svc:
                    errors.append("%s: node needs 'service' (or kind for a container)" % it.id)
                elif not entry:
                    sugg = difflib.get_close_matches(_norm(svc), list(SERVICES), n=3, cutoff=0.5)
                    errors.append("%s: unknown service '%s'%s. See references/service-catalog.md or use \"lucid_class\"." % (
                        it.id, svc, (" (did you mean: %s?)" % ", ".join(sugg)) if sugg else ""))
                it.service, it.entry = key, entry
            if raw.get("children"):
                errors.append("%s: a node cannot have children; give it a container 'kind'" % it.id)
            acc = raw.get("accent", (it.entry or {}).get("accent"))
            if acc not in (None, "none", False):
                if acc not in ACCENTS:
                    errors.append("%s: accent must be one of %s or 'none'" % (it.id, ", ".join(ACCENTS)))
                else:
                    it.accent = acc

    # parents, cycles
    for it in order:
        if it.parent_id is not None:
            p = items.get(it.parent_id)
            if p is None:
                errors.append("%s: parent '%s' does not exist" % (it.id, it.parent_id))
                continue
            if not p.is_container and p.id in items:
                errors.append("%s: parent '%s' is a node, not a container" % (it.id, p.id))
                continue
            it.parent = p
    for it in order:
        seen, cur = set(), it
        while cur is not None:
            if cur.id in seen:
                errors.append("containment cycle detected through '%s'" % it.id)
                break
            seen.add(cur.id)
            cur = cur.parent
    if errors:
        return None, items, errors, warnings

    roots = []
    for it in order:
        if it.parent:
            it.parent.children.append(it)
        else:
            roots.append(it)
    # nested children keep author order; flat parents append in file order
    def set_depth(it, d):
        it.depth = d
        for c in it.children:
            set_depth(c, d + 1)
    for r in roots:
        set_depth(r, 0)

    _validate_semantics(order, errors, warnings)
    edges = _parse_edges(topo.get("edges", []) or [], items, errors, warnings)
    return roots, items, errors, warnings, edges


def _cidrs(value, owner, errors):
    if value is None:
        return []
    vals = value if isinstance(value, list) else [value]
    nets = []
    for v in vals:
        try:
            nets.append(ipaddress.ip_network(str(v), strict=True))
        except ValueError as exc:
            errors.append("%s: invalid CIDR '%s' (%s)" % (owner, v, exc))
    return nets


def _validate_semantics(order, errors, warnings):
    for it in order:
        if not it.is_container:
            par = it.parent
            if par is not None and par.kind == "vnet":
                warnings.append("%s: node sits directly in VNet '%s'; place it in a subnet (or outside the VNet if it is PaaS)" % (it.id, par.id))
            if it.service in ("log_analytics", "monitor", "sentinel", "app_insights"):
                anc = par
                while anc is not None:
                    if anc.kind in ("vnet", "subnet"):
                        warnings.append("%s: monitoring services belong outside the network boundary, not in '%s'" % (it.id, anc.id))
                        break
                    anc = anc.parent
            continue
        k = it.kind
        it.nets = _cidrs(it.raw.get("cidr"), it.id, errors)
        if k == "subnet" and (it.parent is None or it.parent.kind != "vnet"):
            errors.append("%s: a subnet must be a direct child of a 'vnet' container" % it.id)
        if k == "vnet" and it.parent is not None and it.parent.kind in ("vnet", "subnet"):
            errors.append("%s: a VNet cannot be nested inside '%s'" % (it.id, it.parent.id))
        order_k = CONTAINERS[k]["order"]
        if order_k >= 0 and it.parent is not None:
            po = CONTAINERS[it.parent.kind]["order"]
            if po >= 0 and po > order_k:
                warnings.append("%s (%s) is nested inside %s (%s); expected the reverse hierarchy" % (it.id, k, it.parent.id, it.parent.kind))
        if k in ("vnet", "subnet") and not it.nets:
            warnings.append("%s: %s without 'cidr' (reviewers expect address space on every VNet/subnet)" % (it.id, k))
    # subnet CIDRs inside VNet CIDRs and non-overlapping
    for it in order:
        if not it.is_container or it.kind != "vnet" or not getattr(it, "nets", None):
            continue
        subs = [c for c in it.children if c.is_container and c.kind == "subnet" and getattr(c, "nets", None)]
        for s in subs:
            for n in s.nets:
                if not any(n.version == v.version and n.subnet_of(v) for v in it.nets):
                    errors.append("%s: subnet CIDR %s is outside VNet '%s' address space %s" % (
                        s.id, n, it.id, ", ".join(map(str, it.nets))))
        for i, a in enumerate(subs):
            for b in subs[i + 1:]:
                for na in a.nets:
                    for nb in b.nets:
                        if na.version == nb.version and na.overlaps(nb):
                            errors.append("subnets '%s' (%s) and '%s' (%s) overlap" % (a.id, na, b.id, nb))
    vnets = [it for it in order if it.is_container and it.kind == "vnet" and getattr(it, "nets", None)]
    for i, a in enumerate(vnets):
        for b in vnets[i + 1:]:
            if any(x.version == y.version and x.overlaps(y) for x in a.nets for y in b.nets):
                warnings.append("VNets '%s' and '%s' have overlapping address space (peering would fail)" % (a.id, b.id))


def _parse_edges(raw_edges, items, errors, warnings):
    edges, seen = [], {}
    for i, e in enumerate(raw_edges):
        tag = "edges[%d]" % i
        if not isinstance(e, dict):
            errors.append("%s: must be an object" % tag)
            continue
        src, dst = e.get("from"), e.get("to")
        if src not in items:
            errors.append("%s: 'from' references unknown id '%s'" % (tag, src))
        if dst not in items:
            errors.append("%s: 'to' references unknown id '%s'" % (tag, dst))
        if src == dst and src is not None:
            errors.append("%s: self-loop on '%s'" % (tag, src))
        t = _norm(e.get("type", "data_flow"))
        t = EDGE_ALIASES.get(t, t)
        if t not in EDGES:
            errors.append("%s: unknown edge type '%s' (use %s)" % (tag, e.get("type"), ", ".join(EDGES)))
        eid = e.get("id") or "e%d_%s_%s" % (i + 1, src, dst)
        if not ID_RE.match(str(eid)):
            eid = "e%d" % (i + 1)
        for side_key in ("from_side", "to_side"):
            if e.get(side_key) and e[side_key] not in SIDES:
                errors.append("%s: %s must be one of %s" % (tag, side_key, ", ".join(SIDES)))
        key = (src, dst, t)
        if key in seen:
            warnings.append("%s: duplicate %s edge %s -> %s (merge them into one labelled edge)" % (tag, t, src, dst))
        seen[key] = True
        if t == "data_flow" and not (e.get("protocol") or e.get("port") or e.get("label")):
            warnings.append("%s: data_flow %s -> %s has no label/protocol/port" % (tag, src, dst))
        if t == "peering":
            for end in (src, dst):
                if end in items and items[end].kind != "vnet":
                    warnings.append("%s: peering endpoint '%s' is not a VNet container" % (tag, end))
        edges.append({"id": eid, "src": src, "dst": dst, "type": t, "raw": e})
    return edges


# --------------------------------------------------------------------------
# Measurement helpers
# --------------------------------------------------------------------------
def wrap(text, width):
    """Greedy word wrap; long tokens are hard-split."""
    out = []
    for para in str(text).split("\n"):
        words, line = para.split(), ""
        for w in words:
            while len(w) > width:
                if line:
                    out.append(line)
                    line = ""
                out.append(w[:width - 1] + "-")
                w = w[width - 1:]
            if not line:
                line = w
            elif len(line) + 1 + len(w) <= width:
                line += " " + w
            else:
                out.append(line)
                line = w
        if line or not words:
            out.append(line)
    return [l for l in out if l != ""] or [""]


def text_width(chars, font_px, bold=False):
    return chars * font_px * (0.62 if bold else 0.56)


def esc(s):
    return html.escape(str(s), quote=False)


def node_label(it, S):
    raw = it.raw
    label = raw.get("label") or (it.entry or {}).get("label") or it.id
    if raw.get("assumed"):
        label += " (?)"
    title = wrap(label, S["label_chars"])
    sub = []
    if raw.get("sku"):
        sub += wrap(raw["sku"], S["label_chars"] + 2)
    det = raw.get("details")
    if det:
        for d in (det if isinstance(det, list) else [det]):
            sub += wrap(d, S["label_chars"] + 2)
    return title, sub


# --------------------------------------------------------------------------
# Layout
# --------------------------------------------------------------------------
class Layout:
    def __init__(self, roots, items, edges, topo):
        self.roots, self.items, self.edges, self.topo = roots, items, edges, topo
        self.S = dict(DEFAULTS)
        self.S.update(topo.get("settings", {}) or {})
        self.notes = []

    # ---- nodes ------------------------------------------------------------
    def measure_node(self, it):
        S = self.S
        title, sub = node_label(it, S)
        it.label_lines = (title, sub)
        n_lines = len(title) + len(sub)
        if it.generic:
            longest = max(len(l) for l in title + sub)
            it.w = max(S["node_width"] - 40, min(S["node_width"], text_width(longest, 12, True) + 32))
            it.h = max(S["icon_size"], 24 + S["label_line_height"] * n_lines)
            return
        aw, ah = it.entry.get("aspect", (120, 120))
        scale = S["icon_size"] / float(max(aw, ah))
        it.icon_w, it.icon_h = round(aw * scale), round(ah * scale)
        it.w = float(S["node_width"])
        it.h = max(S["icon_size"] + S["label_gap"] + S["label_line_height"] * n_lines, it.raw.get("_min_h", 0))
        it.icon_dx = round((it.w - it.icon_w) / 2.0)
        longest = max(len(l) for l in title + sub)
        it.label_w = min(it.w, max(it.icon_w, text_width(longest, 12, True)) + 8)
        it.icon_dy = S["icon_size"] - it.icon_h  # bottom-align so labels line up
        if it.accent:  # reserve the accent frame inside the footprint
            it.h += 2 * ACCENT_PAD
            it.icon_dy += ACCENT_PAD
            longest = max(len(l) for l in title + sub)
            it.frame_w = round(min(it.w - 12, max(it.icon_w, text_width(longest, 12, True)) + 36))
            it.frame_dx = round((it.w - it.frame_w) / 2.0)

    # ---- containers --------------------------------------------------------
    def header_text(self, it):
        raw = it.raw
        parts = []
        if raw.get("cidr"):
            c = raw["cidr"]
            parts.append(", ".join(c) if isinstance(c, list) else str(c))
        if raw.get("details"):
            parts.append(str(raw["details"]))
        label = raw.get("label") or it.id
        if raw.get("assumed"):
            label += " (?)"
        return label, "  ·  ".join(parts)

    def header_min_width(self, it):
        label, sub = self.header_text(it)
        font = CONTAINERS[it.kind]["font"]
        w = text_width(len(label), font, True) + (text_width(len(sub) + 2, font - 1) if sub else 0)
        return w + 70 + 30  # icon gutter + right breathing room

    def gap_h(self, a_list, b_list):
        S = self.S
        if all(not x.is_container for x in a_list + b_list):
            return max(S["min_clearance"], S["node_gap_x"] - (S["node_width"] - S["icon_size"]))
        return S["container_gap"]

    def gap_v(self, upper, lower):
        S = self.S
        if all(not x.is_container for x in upper + lower):
            label_area = max(x.h for x in upper) - S["icon_size"]
            return max(S["min_clearance"], S["node_gap_y"] - label_area)
        return S["container_gap"]

    def arrange(self, it, kids):
        """Return list of columns; each column is a list of items (top to bottom),
        plus a flag telling whether rows are aligned as a grid."""
        raw = it.raw if it is not None else self.topo
        mode = raw.get("arrange")
        if mode is None and any("tier" in k.raw for k in kids):
            mode = "tiers"
        if mode == "tiers" and not any("tier" in k.raw for k in kids):
            mode = "row"  # tiers requested but none assigned: one column per child, in order
        if mode == "tiers":
            order = raw.get("tiers")
            keys = []
            for k in kids:
                t = k.raw.get("tier", 0)
                if t not in keys:
                    keys.append(t)
            if order:
                keys = [t for t in order if t in keys] + [t for t in keys if t not in order]
            elif all(isinstance(t, (int, float)) for t in keys):
                keys.sort()
            cols = [[k for k in kids if k.raw.get("tier", 0) == t] for t in keys]
            return cols, False
        if mode == "column":
            return [kids], False
        if mode == "grid" or (mode is None and kids and all(not k.is_container for k in kids)
                             and len(kids) > self.S["max_row_nodes"]):
            n = len(kids)
            cols_n = raw.get("columns") or int(math.ceil(n / math.ceil(n / float(self.S["max_row_nodes"]))))
            cols_n = max(1, min(int(cols_n), n))
            rows = [kids[i:i + cols_n] for i in range(0, n, cols_n)]
            cols = [[r[c] for r in rows if c < len(r)] for c in range(cols_n)]
            return cols, True
        # default: one row
        return [[k] for k in kids], True

    @staticmethod
    def margin(k, side):
        """Extra space before a child (topology "margin_top"/"margin_left" plus
        any added by the border-clearance pass)."""
        return float(k.raw.get("margin_" + side, 0) or 0) + k.raw.get("_margin", {}).get(side, 0)

    def place_children(self, it, kids, origin_x, origin_y):
        """Position kids relative to the container; return (content_w, content_h)."""
        if not kids:
            return 0.0, 0.0
        cols, grid = self.arrange(it, kids)
        stretch = (it.raw if it else self.topo).get("stretch", self.S["stretch"])
        col_w = [max(x.w for x in col) for col in cols]
        if grid:
            n_rows = max(len(c) for c in cols)
            rows = [[c[r] for c in cols if r < len(c)] for r in range(n_rows)]
            row_h = [max(x.h for x in row) for row in rows]
            if stretch:
                for c, col in enumerate(cols):
                    for r, x in enumerate(col):
                        if x.is_container:
                            self.resize(x, col_w[c], row_h[r])
            xs, x = [], 0.0
            for c in range(len(cols)):
                xs.append(x)
                if c + 1 < len(cols):
                    x += col_w[c] + self.gap_h(cols[c], cols[c + 1])
            col_ml = [max(self.margin(k, "left") for k in col) for col in cols]
            acc = 0.0
            for c in range(len(cols)):
                acc += col_ml[c]
                xs[c] += acc
            ys, y = [], 0.0
            for r in range(n_rows):
                y += max(self.margin(k, "top") for k in rows[r])
                ys.append(y)
                if r + 1 < n_rows:
                    y += row_h[r] + self.gap_v(rows[r], rows[r + 1])
            for c, col in enumerate(cols):
                for r, k in enumerate(col):
                    k.rx = origin_x + xs[c] + (col_w[c] - k.w) / 2.0
                    k.ry = origin_y + ys[r]
            content_w = xs[-1] + col_w[-1]
            content_h = ys[-1] + row_h[-1]
            return content_w, content_h
        # columns of stacks (tiers / column)
        if stretch:
            for c, col in enumerate(cols):
                for k in col:
                    if k.is_container:
                        self.resize(k, col_w[c], k.h)
        x, content_h = 0.0, 0.0
        for c, col in enumerate(cols):
            y = 0.0
            x += max(self.margin(k, "left") for k in col)
            for j, k in enumerate(col):
                y += self.margin(k, "top")
                k.rx = origin_x + x + (col_w[c] - k.w) / 2.0
                k.ry = origin_y + y
                y += k.h
                if j + 1 < len(col):
                    y += self.gap_v([k], [col[j + 1]])
            content_h = max(content_h, y)
            if c + 1 < len(cols):
                x += col_w[c] + self.gap_h(col, cols[c + 1])
        return x + col_w[-1], content_h

    def resize(self, it, w, h):
        """Grow a laid-out container, keeping its content aligned (centre by default)."""
        align = it.raw.get("align", "center")
        dx = {"left": 0.0, "right": w - it.w}.get(align, (w - it.w) / 2.0)
        if dx > 0.5:
            for ch in it.children:
                ch.rx += dx
        it.w, it.h = max(it.w, w), max(it.h, h)

    def measure(self, it):
        if not it.is_container:
            self.measure_node(it)
            return
        for ch in it.children:
            self.measure(ch)
        S = self.S
        cw, chh = self.place_children(it, it.children, 0.0, 0.0)
        pad = it.raw.get("_pad", {})  # extra padding added by the border-clearance pass
        pl, pr = S["pad_side"] + pad.get("left", 0), S["pad_side"] + pad.get("right", 0)
        pt = S["pad_top"] + float(it.raw.get("offset_top", 0) or 0) + pad.get("top", 0)
        pb = S["pad_bottom"] + pad.get("bottom", 0)
        w = max(cw + pl + pr, self.header_min_width(it), S["min_container_w"])
        h = max(pt + chh + pb, S["min_container_h"])
        align = it.raw.get("align", "center")  # nudge content to keep corridors off borders
        ox = {"left": pl, "right": w - cw - pr}.get(align, pl + (w - cw - pl - pr) / 2.0)
        for ch in it.children:
            ch.rx += ox
            ch.ry += pt
        it.w, it.h = w, h

    def absolute(self, it, px, py):
        it.ax, it.ay = px + it.rx, py + it.ry
        for ch in it.children:
            self.absolute(ch, it.ax, it.ay)

    def run(self):
        S = self.S
        if S["uniform_node_height"]:
            nodes = [it for it in self.items.values() if not it.is_container]
            for it in nodes:
                self.measure_node(it)
            tallest = max([it.h - (2 * ACCENT_PAD if it.accent else 0) for it in nodes if not it.generic] or [0])
            for it in nodes:
                if not it.generic:
                    it.raw.setdefault("_min_h", tallest)
        for r in self.roots:
            self.measure(r)
        saved = S["container_gap"]
        S["container_gap"] = S["root_gap"]
        cw, ch = self.place_children(None, self.roots, 0.0, 0.0)
        S["container_gap"] = saved
        top = S["margin"] + (S["title_height"] if self.topo.get("title") else 0)
        for r in self.roots:
            self.absolute(r, S["margin"], top)
        self.align_roots(top)
        ys = [r.ay for r in self.roots]
        ye = [r.ay + r.h for r in self.roots]
        self.content_box = (S["margin"], min(ys), cw, max(ye) - min(ys))

    def shift(self, it, dy):
        it.ay += dy
        for ch in it.children:
            self.shift(ch, dy)

    def align_roots(self, top):
        """Top-level blocks may set "align_with": <node id> to slide vertically so
        their first node lines up with that node (straight connector)."""
        for r in self.roots:
            target = r.raw.get("align_with")
            if not target:
                continue
            t = self.items.get(target)
            mine = self.first_node(r)
            if t is None or t.is_container or mine is None:
                self.notes.append("align_with on %s ignored (target must be a node and the block must contain one)" % r.id)
                continue
            ty = t.attach_box()[1] + t.attach_box()[3] / 2.0
            my = mine.attach_box()[1] + mine.attach_box()[3] / 2.0
            dy = max(top - r.ay, ty - my)
            self.shift(r, dy)
            clash = [o.id for o in self.roots if o is not r and
                     _gap(r.footprint(), o.footprint())[0] < 0 and _gap(r.footprint(), o.footprint())[1] < 0]
            if clash:  # aligning would stack this block on a sibling: undo and say so
                self.shift(r, -dy)
                self.notes.append("align_with on %s ignored: it would overlap %s (give the blocks different tiers)" % (
                    r.id, ", ".join(clash)))

    def first_node(self, it):
        for ch in it.children:
            if not ch.is_container:
                return ch
            n = self.first_node(ch)
            if n:
                return n
        return None


# --------------------------------------------------------------------------
# Edge routing
#
# Lucid draws an "elbow" connector between two pinned side points as an
# orthogonal path that jogs at the midpoint between them (verified against
# rendered PNGs). We model those paths, score every allowed side combination
# for each edge, and keep the cheapest: crossing an unrelated icon or a
# container title is expensive, sharing a corridor with an already-routed
# edge is penalised, and length breaks ties. Labels are then placed at the
# first position along the modelled path that clears icons, titles and other
# labels.
# --------------------------------------------------------------------------
H_SIDES = ("left", "right")
V_SIDES = ("top", "bottom")
STUB = 40            # how far Lucid runs out before turning on same-side links (measured)
EDGE_PRIORITY = {"peering": 0, "data_flow": 1, "route": 2, "private_link": 3, "control_plane": 4}


def _center(box):
    x, y, w, h = box
    return x + w / 2.0, y + h / 2.0


def _attach(box, side, t):
    x, y, w, h = box
    if side == "left":
        return (x, y + h * t)
    if side == "right":
        return (x + w, y + h * t)
    if side == "top":
        return (x + w * t, y)
    return (x + w * t, y + h)


def model_path(a, ss, b, ds, min_run=20):
    """Return the polyline Lucid will draw for an elbow between two pinned
    points, or None when the side combination would fold back on itself."""
    ax, ay = a
    bx, by = b
    if ss in H_SIDES and ds in H_SIDES:
        if ss == "right" and ds == "left":
            if bx < ax + min_run:
                return None
        elif ss == "left" and ds == "right":
            if bx > ax - min_run:
                return None
        else:  # same side: C-shape around the outside
            x = (max(ax, bx) + STUB) if ss == "right" else (min(ax, bx) - STUB)
            return [a, (x, ay), (x, by), b]
        if abs(ay - by) < 1.0:
            return [a, b]
        mx = (ax + bx) / 2.0
        return [a, (mx, ay), (mx, by), b]
    if ss in V_SIDES and ds in V_SIDES:
        if ss == "bottom" and ds == "top":
            if by < ay + min_run:
                return None
        elif ss == "top" and ds == "bottom":
            if by > ay - min_run:
                return None
        else:
            y = (max(ay, by) + STUB) if ss == "bottom" else (min(ay, by) - STUB)
            return [a, (ax, y), (bx, y), b]
        if abs(ax - bx) < 1.0:
            return [a, b]
        my = (ay + by) / 2.0
        return [a, (ax, my), (bx, my), b]
    if ss in H_SIDES:  # horizontal out, vertical in: L-shape
        if (ss == "right" and bx < ax + min_run) or (ss == "left" and bx > ax - min_run):
            return None
        if (ds == "top" and ay > by - min_run) or (ds == "bottom" and ay < by + min_run):
            return None
        return [a, (bx, ay), b]
    # vertical out, horizontal in
    if (ss == "bottom" and by < ay + min_run) or (ss == "top" and by > ay - min_run):
        return None
    if (ds == "left" and ax > bx - min_run) or (ds == "right" and ax < bx + min_run):
        return None
    return [a, (ax, by), b]


def _segments(path):
    return list(zip(path[:-1], path[1:]))


def _path_len(path):
    return sum(abs(p[0] - q[0]) + abs(p[1] - q[1]) for p, q in _segments(path))


def _seg_hits_box(x1, y1, x2, y2, box, inset=4):
    bx, by, bw, bh = box
    bx += inset; by += inset; bw -= 2 * inset; bh -= 2 * inset
    if bw <= 0 or bh <= 0:
        return False
    dx, dy = x2 - x1, y2 - y1
    u1, u2 = 0.0, 1.0
    for pi, qi in ((-dx, x1 - bx), (dx, bx + bw - x1), (-dy, y1 - by), (dy, by + bh - y1)):
        if pi == 0:
            if qi < 0:
                return False
        else:
            t = qi / float(pi)
            if pi < 0:
                u1 = max(u1, t)
            else:
                u2 = min(u2, t)
    return u1 < u2


def _path_hits_box(path, box, inset=4, skip_ends=0.0):
    segs = _segments(path)
    for i, (p, q) in enumerate(segs):
        (x1, y1), (x2, y2) = p, q
        if skip_ends:
            L = math.hypot(x2 - x1, y2 - y1) or 1.0
            ux, uy = (x2 - x1) / L, (y2 - y1) / L
            if i == 0:
                x1, y1 = x1 + ux * skip_ends, y1 + uy * skip_ends
            if i == len(segs) - 1:
                x2, y2 = x2 - ux * skip_ends, y2 - uy * skip_ends
        if _seg_hits_box(x1, y1, x2, y2, box, inset):
            return True
    return False


def _collinear_overlap(s1, s2, tol=8.0):
    (a1, a2), (b1, b2) = s1, s2
    if abs(a1[1] - a2[1]) < 0.5 and abs(b1[1] - b2[1]) < 0.5 and abs(a1[1] - b1[1]) < tol:
        lo = max(min(a1[0], a2[0]), min(b1[0], b2[0]))
        hi = min(max(a1[0], a2[0]), max(b1[0], b2[0]))
        return max(0.0, hi - lo)
    if abs(a1[0] - a2[0]) < 0.5 and abs(b1[0] - b2[0]) < 0.5 and abs(a1[0] - b1[0]) < tol:
        lo = max(min(a1[1], a2[1]), min(b1[1], b2[1]))
        hi = min(max(a1[1], a2[1]), max(b1[1], b2[1]))
        return max(0.0, hi - lo)
    return 0.0


def _crosses(s1, s2):
    (a1, a2), (b1, b2) = s1, s2
    h1 = abs(a1[1] - a2[1]) < 0.5
    h2 = abs(b1[1] - b2[1]) < 0.5
    if h1 == h2:
        return False
    hs, vs = (s1, s2) if h1 else (s2, s1)
    y, x = hs[0][1], vs[0][0]
    return (min(hs[0][0], hs[1][0]) < x < max(hs[0][0], hs[1][0]) and
            min(vs[0][1], vs[1][1]) < y < max(vs[0][1], vs[1][1]))


def header_band(layout, it):
    """Rectangle occupied by a container's title text."""
    S = layout.S
    w = min(it.w - 16, layout.header_min_width(it) - 20)
    return (it.ax + 8, it.ay + 8, w, S["pad_top"] - 18)


class Router:
    def __init__(self, layout):
        self.L = layout
        self.items = layout.items
        self.nodes = [it for it in self.items.values() if not it.is_container]
        self.containers = [it for it in self.items.values() if it.is_container]
        self.headers = [(c, header_band(layout, c)) for c in self.containers]
        self.borders = []     # container edges as segments (lines hugging them read as borders)
        for c in self.containers:
            x, y, w, h = c.footprint()
            self.borders += [((x, y), (x + w, y)), ((x, y + h), (x + w, y + h)),
                             ((x, y), (x, y + h)), ((x + w, y), (x + w, y + h))]
        self.routed = []      # segments of already-routed edges
        self.used = {}        # (shape id, side) -> attachments already assigned
        self.label_rects = []

    @staticmethod
    def allowed(it):
        if it.is_container or it.generic or it.accent:
            return ("left", "right", "top", "bottom")
        return ("left", "right", "top")  # icon labels sit under the icon

    def ancestors(self, it):
        out, p = set(), it.parent
        while p is not None:
            out.add(p.id)
            p = p.parent
        return out

    SEQ = (0.5, 0.35, 0.65, 0.25, 0.75, 0.2, 0.8)

    def provisional(self, src, ss, sb, db, ds, dst):
        """Attachment fractions to score with: unused facing sides that overlap
        get a straight line; otherwise the next free slot on each side."""
        us, ud = self.used.get((src.id, ss), 0), self.used.get((dst.id, ds), 0)
        if us == 0 and ud == 0 and ss in H_SIDES and ds in H_SIDES and ss != ds:
            lo, hi = max(sb[1], db[1]), min(sb[1] + sb[3], db[1] + db[3])
            if hi - lo > 12:
                y = (lo + hi) / 2.0
                return ((y - sb[1]) / sb[3], (y - db[1]) / db[3])
        return (self.SEQ[min(us, len(self.SEQ) - 1)], self.SEQ[min(ud, len(self.SEQ) - 1)])

    def cost(self, path, src, dst, ss, ds):
        c = _path_len(path)
        for n in self.nodes:
            if n is src or n is dst:
                continue
            if any(_path_hits_box(path, b, inset=-8) for b in n.body_boxes()):
                c += 5000
        for end in (src, dst):
            if not end.is_container and any(_path_hits_box(path, b, inset=2, skip_ends=6) for b in end.body_boxes()):
                c += 4000
        anc = self.ancestors(src) | self.ancestors(dst)
        for cont, band in self.headers:
            if _path_hits_box(path, band, inset=0):
                c += 1500 if cont.id not in anc else 2500
        segs = _segments(path)
        mine = {(src.id, ss), (dst.id, ds)}
        for s in segs:
            for r, keys in self.routed:
                if mine & keys:
                    continue  # fan-out/fan-in bundle from the same side is intentional
                ov = _collinear_overlap(s, r)
                if ov > 20:
                    c += 600 + ov * 2
                elif _crosses(s, r):
                    c += 120
        for s in segs:
            for b in self.borders:
                if _collinear_overlap(s, b, tol=10) > 30:
                    c += 400
        c += 60 * (len(segs) - 1)  # prefer fewer bends
        return c

    def route(self, edges):
        plans = []
        order = sorted(range(len(edges)), key=lambda i: (EDGE_PRIORITY.get(edges[i]["type"], 9), i))
        for i in order:
            e = edges[i]
            raw = e["raw"]
            src, dst = self.items[e["src"]], self.items[e["dst"]]
            sb, db = src.attach_box(), dst.attach_box()
            s_opts = [raw["from_side"]] if raw.get("from_side") else self.allowed(src)
            d_opts = [raw["to_side"]] if raw.get("to_side") else self.allowed(dst)
            best = None
            for ss in s_opts:
                for ds in d_opts:
                    ts = self.provisional(src, ss, sb, db, ds, dst)
                    a, b = _attach(sb, ss, ts[0]), _attach(db, ds, ts[1])
                    path = model_path(a, ss, b, ds)
                    if path is None:
                        continue
                    c = self.cost(path, src, dst, ss, ds)
                    if best is None or c < best[0]:
                        best = (c, ss, ds, path)
            if best is None:  # every combination folds back; fall back to facing sides
                (sx, sy), (tx, ty) = _center(sb), _center(db)
                ss, ds = ("right", "left") if tx >= sx else ("left", "right")
                a, b = _attach(sb, ss, 0.5), _attach(db, ds, 0.5)
                best = (1e9, ss, ds, [a, (a[0], b[1]), b])
            plans.append({"e": e, "src": src, "dst": dst, "ss": best[1], "ds": best[2],
                          "cost": best[0], "idx": i})
            self.used[(src.id, best[1])] = self.used.get((src.id, best[1]), 0) + 1
            self.used[(dst.id, best[2])] = self.used.get((dst.id, best[2]), 0) + 1
            keys = {(src.id, best[1]), (dst.id, best[2])}
            self.routed.extend((seg, keys) for seg in _segments(best[3]))
        plans.sort(key=lambda p: p["idx"])
        self.spread_attachments(plans)
        for p in plans:
            sb, db = p["src"].attach_box(), p["dst"].attach_box()
            a, b = _attach(sb, p["ss"], p["t_s"]), _attach(db, p["ds"], p["t_d"])
            p["path"] = model_path(a, p["ss"], b, p["ds"], min_run=0) or [a, b]
            p["straight"] = len(p["path"]) == 2
        return plans

    @staticmethod
    def spread_attachments(plans):
        groups = {}
        for p in plans:
            groups.setdefault((p["src"].id, p["ss"]), []).append((p, "s"))
            groups.setdefault((p["dst"].id, p["ds"]), []).append((p, "d"))
        for (sid, side), members in groups.items():
            def far(m):
                p, end = m
                other = p["dst"] if end == "s" else p["src"]
                cx, cy = _center(other.attach_box())
                return cy if side in H_SIDES else cx
            members.sort(key=far)
            types = {p["e"]["type"] for p, _ in members}
            if len(members) >= 3 and len(types) == 1:
                ts = [0.5] * len(members)  # bundle: one shared stub, branches fork at the trunk
            else:
                ts = spread(len(members))
            for (p, end), t in zip(members, ts):
                p["t_" + end] = t
        # a lone link between two facing sides keeps a straight line when the
        # shapes overlap on that axis
        for p in plans:
            if p["ss"] in H_SIDES and p["ds"] in H_SIDES and p["t_s"] == 0.5 and p["t_d"] == 0.5:
                sb, db = p["src"].attach_box(), p["dst"].attach_box()
                lo, hi = max(sb[1], db[1]), min(sb[1] + sb[3], db[1] + db[3])
                if hi - lo > 12 and len(groups[(p["src"].id, p["ss"])]) == 1 and len(groups[(p["dst"].id, p["ds"])]) == 1:
                    y = (lo + hi) / 2.0
                    p["t_s"] = (y - sb[1]) / sb[3]
                    p["t_d"] = (y - db[1]) / db[3]

    # ---- labels ------------------------------------------------------------
    def place_label(self, p, text_lines, preferred=None, others=()):
        path = p["path"]
        segs = _segments(path)
        total = sum(math.hypot(q[0] - r[0], q[1] - r[1]) for q, r in segs) or 1.0
        w = 6.4 * max(len(t) for t in text_lines) + 14
        h = 15 * len(text_lines) + 6
        cands = [preferred] if preferred is not None else []
        cands += [0.5, 0.38, 0.62, 0.28, 0.72, 0.2, 0.8, 0.12, 0.88]
        best = None
        for t in cands:
            d, x, y = t * total, path[0][0], path[0][1]
            for q, r in segs:
                L = math.hypot(r[0] - q[0], r[1] - q[1])
                if d <= L:
                    f = d / L if L else 0
                    x, y = q[0] + (r[0] - q[0]) * f, q[1] + (r[1] - q[1]) * f
                    break
                d -= L
            rect = (x - w / 2, y - h / 2, w, h)
            c = 0
            for n in self.nodes:
                for bb in n.body_boxes():
                    gx, gy = _gap(rect, bb)
                    if gx < 14 and gy < 14:
                        c += 1000
            for cont, band in self.headers:
                gx, gy = _gap(rect, band)
                if gx < 4 and gy < 4:
                    c += 700
            for other in self.label_rects:
                gx, gy = _gap(rect, other)
                if gx < 10 and gy < 10:
                    c += 900
            for cont in self.containers:  # sitting on a container border reads poorly
                cx, cy, cw, ch = cont.footprint()
                for border in ((cx, cy, cw, 0), (cx, cy + ch, cw, 0), (cx, cy, 0, ch), (cx + cw, cy, 0, ch)):
                    gx, gy = _gap(rect, border)
                    if gx < 2 and gy < 2:
                        c += 150
            for q in others:  # a label sitting on someone else's line is ambiguous
                if q is p:
                    continue
                if _path_hits_box(q["path"], rect, inset=0):
                    c += 350
            c += abs(t - 0.5) * 40  # mild preference for the middle
            if t == preferred:
                c -= 10000
            if best is None or c < best[0]:
                best = (c, t, rect)
        self.label_rects.append(best[2])
        return round(best[1], 3), best[0]


def _gap(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return max(bx - (ax + aw), ax - (bx + bw)), max(by - (ay + ah), ay - (by + bh))


def spread(n):
    if n == 1:
        return [0.5]
    if n == 2:
        return [0.35, 0.65]
    lo, hi = 0.2, 0.8
    return [round(lo + (hi - lo) * i / (n - 1), 3) for i in range(n)]


def edge_label_lines(raw):
    proto, port = raw.get("protocol"), raw.get("port")
    pp = " ".join(str(x) for x in (proto, port) if x not in (None, ""))
    return [x for x in (raw.get("label"), pp) if x]


def edge_label(raw):
    lines = edge_label_lines(raw)
    if not lines:
        return None
    # Lucid auto-scales a line label whose styled element contains <br>; one
    # styled paragraph per line keeps the size fixed (verified by render).
    return "".join('<p style="font-size:11px;text-align:center">%s</p>' % esc(l) for l in lines)


def build_lines(layout):
    router = Router(layout)
    plans = router.route(layout.edges)
    lines = []
    for p in plans:
        e, raw = p["e"], p["e"]["raw"]
        st = EDGES[e["type"]]

        def pos(side, t):
            fx, fy = SIDES[side]
            return {"x": round(fx if fx is not None else t, 4), "y": round(fy if fy is not None else t, 4)}
        line_type = raw.get("line_type") or ("straight" if p["straight"] else "elbow")
        bidir = raw.get("bidirectional", st["start"] == "arrow")
        line = {
            "id": e["id"],
            "lineType": line_type,
            "endpoint1": {"type": "shapeEndpoint", "style": "arrow" if bidir else "none",
                          "shapeId": p["src"].attach_id(), "position": pos(p["ss"], p["t_s"])},
            "endpoint2": {"type": "shapeEndpoint", "style": st["end"],
                          "shapeId": p["dst"].attach_id(), "position": pos(p["ds"], p["t_d"])},
            "stroke": {"color": raw.get("color", st["color"]), "width": st["width"], "style": st["style"]},
        }
        text_lines = edge_label_lines(raw)
        if text_lines:
            lp, lcost = router.place_label(p, text_lines, raw.get("label_position"), plans)
            p["label_cost"] = lcost
            line["text"] = [{"text": edge_label(raw), "position": lp, "side": "middle"}]
        lines.append(line)
    return lines, plans


# --------------------------------------------------------------------------
# Emit Lucid Standard Import JSON
# --------------------------------------------------------------------------
def container_shapes(it, S):
    spec = CONTAINERS[it.kind]
    style = dict(spec)
    style.update(it.raw.get("style", {}) or {})
    label, sub = Layout.header_text(None, it)
    font = spec["font"]
    text = '<p style="font-size:%dpx;text-align:left"><b>%s</b>%s</p>' % (
        font, esc(label), ('&nbsp;&nbsp;<span style="color:#605E5C;font-size:%dpx">%s</span>' % (font - 1, esc(sub))) if sub else "")
    stroke = {"color": style["stroke"], "width": style["width"], "style": style["style"]}
    fill = {"type": "color", "color": style["fill"]}
    box = {"x": round(it.ax), "y": round(it.ay), "w": round(it.w), "h": round(it.h)}
    cls = spec["cls"]
    if it.kind == "subnet" and it.raw.get("nsg"):
        cls = SUBNET_NSG_CLS
    out = []
    if cls:
        out.append({"id": it.id, "type": "namedContainer", "className": cls, "boundingBox": box,
                    "text": text, "style": {"stroke": stroke, "fill": fill}})
    else:
        out.append({"id": it.id, "type": "rectangleContainer", "boundingBox": box,
                    "style": {"stroke": stroke, "fill": fill}})
        out.append({"id": it.id + "__title", "type": "text",
                    "boundingBox": {"x": box["x"] + 16, "y": box["y"] + 12, "w": box["w"] - 32, "h": 34},
                    "text": text})
    return out


def node_shapes(it, S):
    title, sub = it.label_lines
    body = "<br>".join("<b>%s</b>" % esc(t) for t in title)
    if sub:
        body += "<br>" + "<br>".join('<span style="color:#605E5C;font-size:11px">%s</span>' % esc(s) for s in sub)
    text = '<p style="font-size:12px;text-align:center">%s</p>' % body
    cd = [{"key": "service", "value": str(it.service)}]
    for k in ("sku", "source"):
        if it.raw.get(k):
            cd.append({"key": k, "value": str(it.raw[k])})
    out = []
    if it.accent:
        a = ACCENTS[it.accent]
        out.append({"id": it.id + "__accent", "type": "rectangleContainer",
                    "boundingBox": {"x": round(it.ax + it.frame_dx), "y": round(it.ay),
                                    "w": it.frame_w, "h": round(it.h)},
                    "style": {"stroke": {"color": a["stroke"], "width": 1.5, "style": "solid"},
                              "fill": {"type": "color", "color": a["fill"]}}})
    if it.generic:
        out.append({"id": it.id, "type": "rectangle",
                    "boundingBox": {"x": round(it.ax), "y": round(it.ay), "w": round(it.w), "h": round(it.h)},
                    "text": text, "customData": cd,
                    "style": {"fill": {"type": "color", "color": "#FFFFFF"},
                              "stroke": {"color": "#8A8886", "width": 1, "style": "solid"}}})
    else:
        x, y, w, h = it.shape_box()
        shape = {"id": it.id, "type": "namedShape", "className": it.entry["cls"],
                 "boundingBox": {"x": round(x), "y": round(y), "w": round(w), "h": round(h)},
                 "text": text, "customData": cd}
        if it.raw.get("note"):
            shape["note"] = str(it.raw["note"])
        out.append(shape)
    return out


def legend_shapes(layout, plans, x, y):
    """Legend built from labelled line samples.

    Every row is a positioned line whose label sits on it ("--- Subscription ---").
    Lucid's preflight does not run shape-clearance on lines, so the legend adds no
    warnings to the create response (the old swatch+text layout added ~40 and pushed
    real findings out of the truncated report). Rows are 46 px apart so labels keep
    the 20 px label-to-label clearance Lucid checks."""
    S = layout.S
    used_edges = []
    for p in plans:
        if p["e"]["type"] not in used_edges:
            used_edges.append(p["e"]["type"])
    used_kinds, used_acc, assumed = [], [], False
    for it in layout.items.values():
        if it.is_container and it.kind not in used_kinds:
            used_kinds.append(it.kind)
        if it.accent and it.accent not in used_acc:
            used_acc.append(it.accent)
        assumed = assumed or bool(it.raw.get("assumed"))
    used_kinds.sort(key=list(CONTAINERS).index)
    names = {"tenant": "Tenant", "management_group": "Management group", "subscription": "Subscription",
             "region": "Region", "resource_group": "Resource group", "vnet": "Virtual network (CIDR)",
             "subnet": "Subnet (CIDR)", "group": "Logical zone", "external": "External / on-premises"}
    rows = []  # (label, color, width, style, start, end)
    for t in used_edges:
        st = EDGES[t]
        rows.append((st["legend"], st["color"], st["width"], st["style"], st["start"], st["end"]))
    for k in used_kinds:
        sp = CONTAINERS[k]
        rows.append((names.get(k, k) + " border", sp["stroke"], sp["width"], sp["style"], "none", "none"))
    for a in used_acc:
        ac = ACCENTS[a]
        rows.append((ac["label"], ac["stroke"], 3, "solid", "none", "none"))
    if assumed:
        rows.append(("(?) = assumption, unconfirmed", "#FFFFFF00", 1, "solid", "none", "none"))
    if not rows:
        return [], [], (0, 0)
    W, ROW, TOP = S["legend_width"], 46, 64
    H = TOP + len(rows) * ROW
    shapes = [{"id": "legend__frame", "type": "rectangleContainer",
               "boundingBox": {"x": round(x), "y": round(y), "w": W, "h": H},
               "style": {"stroke": {"color": "#C8C6C4", "width": 1, "style": "solid"},
                         "fill": {"type": "color", "color": "#FFFFFF"}}},
              {"id": "legend__title", "type": "text",
               "boundingBox": {"x": round(x) + 16, "y": round(y) + 12, "w": W - 32, "h": 30},
               "text": '<p style="font-size:14px;text-align:left"><b>Legend</b></p>'}]
    lines = []
    for i, (txt, color, width, style, start, end) in enumerate(rows):
        ly = round(y + TOP + i * ROW + ROW / 2 - 8)
        lines.append({"id": "legend__l%d" % i, "lineType": "straight",
                      "endpoint1": {"type": "positionEndpoint", "style": start, "position": {"x": round(x) + 20, "y": ly}},
                      "endpoint2": {"type": "positionEndpoint", "style": end, "position": {"x": round(x) + W - 20, "y": ly}},
                      "stroke": {"color": color, "width": width, "style": style},
                      "text": [{"text": '<p style="font-size:11px;text-align:center">%s</p>' % esc(txt),
                                "position": 0.5, "side": "middle"}]})
    return shapes, lines, (W, H)


def emit(layout):
    S, topo = layout.S, layout.topo
    shapes = []
    all_items = sorted(layout.items.values(), key=lambda it: it.depth)
    containers = [it for it in all_items if it.is_container]
    nodes = [it for it in all_items if not it.is_container]
    for it in containers:
        shapes += container_shapes(it, S)
    accents, icons = [], []
    for it in nodes:
        for s in node_shapes(it, S):
            (accents if s["id"].endswith("__accent") else icons).append(s)
    shapes += accents + icons
    lines, plans = build_lines(layout)

    cx, cy, cw, ch = layout.content_box
    if topo.get("title"):
        meta = topo.get("metadata", {}) or {}
        bits = [meta.get(k) for k in ("subtitle", "version", "author", "date", "source") if meta.get(k)]
        sub = "  ·  ".join(str(b) for b in bits)
        shapes.append({"id": "diagram__title", "type": "text",
                       "boundingBox": {"x": round(cx), "y": S["margin"] - 10, "w": round(max(cw, 600)), "h": S["title_height"] - 10},
                       "text": '<p style="font-size:22px;text-align:left"><b>%s</b></p>%s' % (
                           esc(topo["title"]),
                           ('<p style="font-size:12px;text-align:left;color:#605E5C">%s</p>' % esc(sub)) if sub else "")})
    legend_cfg = topo.get("legend", {})
    if legend_cfg is True:
        legend_cfg = {}
    legend_box = None
    if S["legend"] and legend_cfg is not False and (legend_cfg or {}).get("enabled", True):
        position = (legend_cfg or {}).get("position", "right")
        if position == "bottom":
            lx, ly = cx, cy + ch + S["root_gap"]
        else:
            lx, ly = cx + cw + S["root_gap"], cy
        lshapes, llines, (lw, lh) = legend_shapes(layout, plans, lx, ly)
        shapes += lshapes
        lines += llines
        if lw:
            legend_box = (lx, ly, lw, lh)
    doc = {"version": 1, "pages": [{"id": "page1", "title": str(topo.get("page_title") or topo.get("title") or "Azure architecture")[:60],
                                    "shapes": shapes, "lines": lines}]}
    return doc, plans, legend_box


# --------------------------------------------------------------------------
# Geometry lint (deterministic quality gate before anything reaches Lucid)
# --------------------------------------------------------------------------
def _overlap_gap(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    gx = max(bx - (ax + aw), ax - (bx + bw))
    gy = max(by - (ay + ah), ay - (by + bh))
    return gx, gy


def lint(layout, plans, legend_box):
    S = layout.S
    errors, warnings = [], []
    nodes = [it for it in layout.items.values() if not it.is_container]
    # 1. footprint clearance between nodes
    for i, a in enumerate(nodes):
        for b in nodes[i + 1:]:
            gx, gy = _overlap_gap(a.footprint(), b.footprint())
            if gx < 0 and gy < 0:
                errors.append("node footprints overlap: %s / %s" % (a.id, b.id))
            elif max(gx, gy) < S["min_clearance"] - 0.5:
                warnings.append("nodes closer than %dpx: %s / %s" % (S["min_clearance"], a.id, b.id))
    # 2. containment, header band, padding
    for it in layout.items.values():
        p = it.parent
        if p is None:
            continue
        x, y, w, h = it.footprint()
        px, py, pw, ph = p.footprint()
        if x < px + S["pad_side"] - 0.5 or x + w > px + pw - S["pad_side"] + 0.5:
            errors.append("%s breaks horizontal padding of %s" % (it.id, p.id))
        if y < py + S["pad_top"] - 0.5:
            errors.append("%s intrudes into the header band of %s" % (it.id, p.id))
        if y + h > py + ph - S["pad_bottom"] + 0.5:
            errors.append("%s breaks bottom padding of %s" % (it.id, p.id))
    # 3. sibling container collisions
    for it in layout.items.values():
        kids = [c for c in (it.children if it.is_container else []) if c.is_container]
        for i, a in enumerate(kids):
            for b in kids[i + 1:]:
                gx, gy = _overlap_gap(a.footprint(), b.footprint())
                if gx < 0 and gy < 0:
                    errors.append("sibling containers overlap: %s / %s" % (a.id, b.id))
    # 4. legend does not overlap the diagram
    if legend_box:
        for r in layout.roots:
            gx, gy = _overlap_gap(legend_box, r.footprint())
            if gx < 0 and gy < 0:
                errors.append("legend overlaps %s" % r.id)
    # 5. modelled connector paths crossing unrelated icons / labels
    for p in plans:
        for n in nodes:
            if n is p["src"] or n is p["dst"]:
                continue
            if any(_path_hits_box(p["path"], b, inset=-2) for b in n.body_boxes()):
                warnings.append("edge %s passes through node %s (add from_side/to_side or reorder)" % (p["e"]["id"], n.id))
        for c in layout.items.values():
            if c.is_container and _path_hits_box(p["path"], header_band(layout, c), inset=0):
                warnings.append("edge %s crosses the title of %s (move an endpoint, set from_side/to_side, or fold it into node details)" % (
                    p["e"]["id"], c.id))
        if p.get("label_cost", 0) >= 600:
            warnings.append("edge %s label could not find a clear spot (shorten it or set label_position)" % p["e"]["id"])
    # 6a. connector segments hugging a container border
    borders = []
    for c in layout.items.values():
        if c.is_container:
            x, y, w, h = c.footprint()
            borders += [(c.id, ((x, y), (x + w, y))), (c.id, ((x, y + h), (x + w, y + h))),
                        (c.id, ((x, y), (x, y + h))), (c.id, ((x + w, y), (x + w, y + h)))]
    for p in plans:
        hit = sorted({cid for cid, b in borders for sg in _segments(p["path"]) if _collinear_overlap(sg, b, tol=10) > 30})
        if hit:
            warnings.append("edge %s runs along the border of %s (widen a gap or move a block so the corridor is clear)" % (
                p["e"]["id"], ", ".join(hit)))
    # 6. edges sharing a corridor (collinear segments read as one line)
    for i, p in enumerate(plans):
        for q in plans[i + 1:]:
            if {(p["src"].id, p["ss"]), (p["dst"].id, p["ds"])} & {(q["src"].id, q["ss"]), (q["dst"].id, q["ds"])}:
                continue  # intentional bundle
            ov = max([_collinear_overlap(a, b) for a in _segments(p["path"]) for b in _segments(q["path"])] or [0])
            if ov > 40:
                warnings.append("edges %s and %s share a corridor for ~%dpx (set from_side/to_side, move a block, or drop one)" % (
                    p["e"]["id"], q["e"]["id"], ov))
    # 7. duplicate labels on edges sharing an endpoint
    seen = {}
    for p in plans:
        lab = edge_label(p["e"]["raw"])
        if not lab:
            continue
        for end in (p["src"].id, p["dst"].id):
            k = (end, lab)
            if k in seen and seen[k] != p["e"]["id"]:
                warnings.append("edges %s and %s share endpoint %s and the same label" % (seen[k], p["e"]["id"], end))
            seen[k] = p["e"]["id"]
    # 8. density hint
    if len(nodes) > 30:
        warnings.append("%d nodes on one page; consider splitting into overview + detail pages" % len(nodes))
    return errors, warnings


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def border_hugs(layout, plans, tol=10, min_len=30):
    """Return {(container id to grow, side)} for connector segments that run
    along a container border.

    If the hugged container encloses one of the edge's endpoints, growing its
    padding on that side pushes the border away from the line. Otherwise the
    line itself must move, so the source endpoint's own container grows on that
    side instead (this shifts a same-side loop or a mid-point jog)."""
    def ancestors(it):
        out, q = set(), it
        while q is not None:
            out.add(q.id)
            q = q.parent
        return out
    fixes = set()
    for c in layout.items.values():
        if not c.is_container:
            continue
        x, y, w, h = c.footprint()
        sides = {"top": ((x, y), (x + w, y)), "bottom": ((x, y + h), (x + w, y + h)),
                 "left": ((x, y), (x, y + h)), "right": ((x + w, y), (x + w, y + h))}
        for p in plans:
            for sg in _segments(p["path"]):
                for side, b in sides.items():
                    if _collinear_overlap(sg, b, tol=tol) <= min_len:
                        continue
                    if c.id in ancestors(p["src"]) | ancestors(p["dst"]):
                        fixes.add((c.id, side))
                    elif side in ("top", "left") and c.parent is not None:
                        fixes.add((c.id, "margin_" + side))  # slide the foreign block away
                    else:
                        mover = p["src"] if p["src"].is_container else p["src"].parent
                        if mover is not None:
                            # grow the mover on the side the segment lies on, pushing the line outward
                            mx, my = _center(mover.footprint())
                            if abs(sg[0][1] - sg[1][1]) < 0.5:   # horizontal segment
                                fixes.add((mover.id, "bottom" if sg[0][1] > my else "top"))
                            else:
                                fixes.add((mover.id, "right" if sg[0][0] > mx else "left"))
    return fixes


def build(topo, max_passes=4):
    """Validate, lay out, route and lint. Connectors that would run along a
    container border are fixed automatically by growing that container's padding
    on that side and laying out again (Lucid's elbow geometry is not adjustable)."""
    topo = json.loads(json.dumps(topo))  # never mutate the caller's document
    adjustments = []
    for attempt in range(max_passes):
        parsed = parse_topology(topo)
        if len(parsed) == 4:  # early failure
            _, _, errors, warnings = parsed
            return None, errors, warnings, [], [], None
        roots, items, errors, warnings, edges = parsed
        if errors:
            return None, errors, warnings, [], [], None
        layout = Layout(roots, items, edges, topo)
        layout.run()
        doc, plans, legend_box = emit(layout)
        hugs = border_hugs(layout, plans)
        if not hugs or attempt == max_passes - 1:
            break
        for cid, side in sorted(hugs):
            if side.startswith("margin_"):
                m = items[cid].raw.setdefault("_margin", {})
                key = side[len("margin_"):]
                m[key] = m.get(key, 0) + 32
            else:
                pad = items[cid].raw.setdefault("_pad", {})
                pad[side] = pad.get(side, 0) + 32
            adjustments.append("%s.%s" % (cid, side))
    lerr, lwarn = lint(layout, plans, legend_box)
    lwarn = list(layout.notes) + lwarn
    if adjustments:
        lwarn = ["auto-padding to keep connectors off borders: %s" % ", ".join(adjustments)] + lwarn
    stats = {"nodes": sum(1 for i in items.values() if not i.is_container),
             "containers": sum(1 for i in items.values() if i.is_container),
             "edges": len(edges), "shapes": len(doc["pages"][0]["shapes"]),
             "lines": len(doc["pages"][0]["lines"]),
             "canvas": [round(layout.content_box[2] + (legend_box[2] + layout.S["root_gap"] if legend_box else 0)),
                        round(layout.content_box[3] + layout.content_box[1])],
             "layout_passes": attempt + 1}
    return doc, errors, warnings, lerr, lwarn, stats


def find_services(term):
    """Cheap catalog lookup so agents don't have to read the whole catalog file."""
    from azure_catalog import ALIASES
    t = _norm(term)
    hits = []
    for key, e in SERVICES.items():
        aliases = [a for a, v in ALIASES.items() if v == key]
        hay = " ".join([key, _norm(e["label"])] + aliases)
        if t in hay:
            hits.append("%-28s %-32s aliases: %s" % (key, e["label"], ", ".join(aliases) or "-"))
    if not hits:
        close = difflib.get_close_matches(t, list(SERVICES) + list(ALIASES), n=5, cutoff=0.4)
        return ("no match for %r; closest: %s\nNot in the catalog? Use \"lucid_class\" with an id from "
                "lucid://shape-libraries/azure-2024/<category>." % (term, ", ".join(close) or "none"))
    return "\n".join(sorted(hits))


def catalog_markdown():
    from azure_catalog import ALIASES
    rev = {}
    for k, v in ALIASES.items():
        rev.setdefault(v, []).append(k)
    out = ["| service | default label | Lucid className | category | accent | aliases |",
           "|---|---|---|---|---|---|"]
    for key in sorted(SERVICES, key=lambda k: (SERVICES[k]["category"], k)):
        e = SERVICES[key]
        out.append("| `%s` | %s | `%s` | %s | %s | %s |" % (
            key, e["label"], e["cls"], e["category"], e.get("accent", ""), ", ".join("`%s`" % x for x in sorted(rev.get(key, [])))))
    out += ["", "| container kind | Lucid shape | border | aliases |", "|---|---|---|---|"]
    for k, c in CONTAINERS.items():
        al = ", ".join("`%s`" % a for a, v in CONTAINER_ALIASES.items() if v == k)
        out.append("| `%s` | %s | %s %s %s | %s |" % (k, ("`%s`" % c["cls"]) if c["cls"] else "rectangleContainer + title", c["stroke"], c["style"], c["width"], al))
    out += ["", "| edge type | stroke | arrows | aliases |", "|---|---|---|---|"]
    for k, e in EDGES.items():
        al = ", ".join("`%s`" % a for a, v in EDGE_ALIASES.items() if v == k)
        out.append("| `%s` | %s %s %s | %s | %s |" % (k, e["color"], e["style"], e["width"], "both" if e["start"] == "arrow" else "end", al))
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Lay out an Azure topology.json as Lucid Standard Import JSON.")
    ap.add_argument("topology", nargs="?", help="path to topology.json")
    ap.add_argument("-o", "--output", help="write Lucid Standard Import JSON here")
    ap.add_argument("--pretty", action="store_true", help="indent output (default: compact, fewer tokens)")
    ap.add_argument("--check", action="store_true", help="validate and lint only, write nothing")
    ap.add_argument("--report", help="write a JSON report (warnings, lint, stats)")
    ap.add_argument("--strict", action="store_true", help="treat warnings as errors")
    ap.add_argument("--list-services", action="store_true", help="print the verified service catalog (markdown) and exit")
    ap.add_argument("--find", metavar="TERM", help="search the catalog (service keys, aliases, labels) and exit")
    ap.add_argument("--version", action="version", version=ENGINE_VERSION)
    a = ap.parse_args(argv)
    if a.list_services:
        print(catalog_markdown())
        return 0
    if a.find:
        print(find_services(a.find))
        return 0
    if not a.topology:
        ap.error("topology path is required")
    try:
        with open(a.topology, "r", encoding="utf-8") as fh:
            topo = json.load(fh)
    except (OSError, ValueError) as exc:
        print("ERROR: cannot read %s: %s" % (a.topology, exc), file=sys.stderr)
        return 3
    try:
        doc, errors, warnings, lerr, lwarn, stats = build(topo)
    except TopologyError as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 2
    for w in warnings:
        print("WARN  topology: %s" % w, file=sys.stderr)
    for e in errors:
        print("ERROR topology: %s" % e, file=sys.stderr)
    for w in lwarn:
        tag = "INFO  layout:  " if w.startswith("auto-padding") else "WARN  layout:  "
        print("%s %s" % (tag, w), file=sys.stderr)
    for e in lerr:
        print("ERROR layout:   %s" % e, file=sys.stderr)
    if a.report:
        with open(a.report, "w", encoding="utf-8") as fh:
            json.dump({"engine": ENGINE_VERSION, "topology_errors": errors, "topology_warnings": warnings,
                       "layout_errors": lerr, "layout_warnings": lwarn, "stats": stats}, fh, indent=2)
    if errors:
        print("FAILED: %d topology error(s). Fix topology.json and re-run." % len(errors), file=sys.stderr)
        return 2
    if lerr or (a.strict and (warnings or lwarn)):
        print("FAILED: %d layout error(s)%s." % (len(lerr), " (strict)" if a.strict else ""), file=sys.stderr)
        return 1
    payload = json.dumps(doc, indent=2 if a.pretty else None, separators=None if a.pretty else (",", ":"), ensure_ascii=False)
    if a.check:
        print("OK (check only): %(nodes)d nodes, %(containers)d containers, %(edges)d edges, canvas ~%(canvas)s px" % stats)
        return 0
    if a.output:
        with open(a.output, "w", encoding="utf-8") as fh:
            fh.write(payload)
        print("OK: %d nodes, %d containers, %d edges -> %s (%.1f KB). Create with lucid_create_diagram_from_specification(use_assisted_layout=false)." % (
            stats["nodes"], stats["containers"], stats["edges"], a.output, len(payload.encode("utf-8")) / 1024.0))
    else:
        sys.stdout.write(payload + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
