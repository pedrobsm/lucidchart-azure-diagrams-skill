"""Deterministic grader for the lucidchart-azure-diagrams evals.
Usage: python grade.py <iteration-dir>   (writes grading.json into every run dir that has outputs/)
"""
import glob, html, json, os, re, sys

CONTAINER_HINT = ("Container", "swimLanes")


def strip(t):
    return html.unescape(re.sub(r"<[^>]+>", " ", t or "")).replace("\xa0", " ")


def text_of(s):
    t = s.get("text") or ""
    if isinstance(s.get("containerTitle"), dict):
        t += " " + (s["containerTitle"].get("text") or "")
    return strip(t)


def is_container(s):
    return any(h in s.get("type", "") for h in CONTAINER_HINT) or s.get("type") == "namedContainer"


def box(s):
    b = s["boundingBox"]
    return [b["x"], b["y"], b["w"], b["h"]]


def label_box(s):
    """namedShape labels render below the icon: extend the box accordingly."""
    x, y, w, h = box(s)
    if s.get("type") != "namedShape" or not s.get("text"):
        return [x, y, w, h]
    raw = s["text"]
    lines = max(1, len(re.findall(r"<br\s*/?>|</p>\s*<p", raw)) + 1)
    longest = max((len(l.strip()) for l in re.split(r"<br\s*/?>|</p>", raw) for l in [strip(l)]), default=0)
    lw = max(w, longest * 6.5)
    return [x + w / 2 - lw / 2, y, lw, h + 6 + 16 * lines]


def inter(a, b, tol=1.0):
    return (min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]) > tol and
            min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]) > tol)


def inside(a, b, tol=1.0):
    return a[0] >= b[0] - tol and a[1] >= b[1] - tol and a[0] + a[2] <= b[0] + b[2] + tol and a[1] + a[3] <= b[1] + b[3] + tol


def load(run):
    p = os.path.join(run, "outputs", "diagram.lucid.json")
    if not os.path.exists(p):
        return None, "diagram.lucid.json not found"
    try:
        return json.load(open(p, encoding="utf-8")), None
    except ValueError as e:
        return None, "invalid JSON: %s" % e


class D:
    def __init__(self, doc):
        pg = doc["pages"][0]
        self.shapes = pg.get("shapes", [])
        self.lines = pg.get("lines", [])
        self.byid = {s["id"]: s for s in self.shapes}
        self.cont = [s for s in self.shapes if is_container(s)]
        self.leaf = [s for s in self.shapes if not is_container(s)]
        self.icons = [s for s in self.leaf if s.get("type") != "text"]
        self.alltext = " ".join(text_of(s) for s in self.shapes) + " " + " ".join(
            strip(t.get("text")) for l in self.lines for t in (l.get("text") or []))

    def label(self, c):
        t = text_of(c)
        cb = box(c)
        for s in self.leaf:
            if s.get("type") == "text":
                b = box(s)
                if inside(b, cb) and b[1] < cb[1] + 60:
                    t += " " + text_of(s)
        return t.lower()

    def cls(self, s):
        return s.get("className", "")

    def find(self, cls_kw=(), text_kw=()):
        out = []
        for s in self.icons:
            c, t = self.cls(s), text_of(s).lower()
            if any(k in c for k in cls_kw) or any(k in t for k in text_kw):
                out.append(s)
        return out

    def containers_like(self, cls_kw, label_kw, exclude=()):
        out = []
        for c in self.cont:
            lab = self.label(c)
            if any(k in self.cls(c) for k in cls_kw) or (any(k in lab for k in label_kw) and not any(k in lab for k in exclude)):
                out.append(c)
        return out


def g_valid(doc):
    try:
        pg = doc["pages"][0]
        assert doc.get("version") == 1 and pg.get("id") and pg.get("title")
        ids = set()
        for s in pg["shapes"]:
            assert s.get("id") and s.get("type") and all(k in s["boundingBox"] for k in "xywh"), s.get("id")
            ids.add(s["id"])
        for l in pg.get("lines", []):
            for e in ("endpoint1", "endpoint2"):
                ep = l[e]
                if ep["type"] == "shapeEndpoint":
                    assert ep["shapeId"] in ids, "line %s -> unknown %s" % (l.get("id"), ep["shapeId"])
        return True, "%d shapes, %d lines, all endpoints resolve" % (len(pg["shapes"]), len(pg.get("lines", [])))
    except Exception as e:  # noqa
        return False, "invalid: %r" % e


def g_no_overlap(d):
    bad = []
    for i, a in enumerate(d.icons):
        for b in d.icons[i + 1:]:
            if inter(label_box(a), label_box(b), tol=2):
                bad.append("%s/%s" % (a["id"], b["id"]))
    return (not bad), ("no overlaps among %d shapes" % len(d.icons)) if not bad else "overlaps: " + ", ".join(bad[:8])


def g_no_straddle(d):
    bad = []
    for s in d.leaf + d.cont:
        sb = label_box(s)
        for c in d.cont:
            if c is s:
                continue
            cb = box(c)
            if inter(sb, cb) and not inside(sb, cb) and not inside(cb, sb):
                bad.append("%s x %s" % (s["id"], c["id"]))
    return (not bad), "no straddling" if not bad else "straddles: " + ", ".join(bad[:8])


def g_title_band(d):
    bad = []
    for s in d.icons + d.cont:
        sb = box(s)
        for c in d.cont:
            if c is s or not d.label(c).strip():
                continue  # untitled frames (e.g. security accents) have no title band
            cb = box(c)
            if inside(sb, cb) and not inside(cb, sb) and sb[1] < cb[1] + 40:
                bad.append("%s in %s (dy=%d)" % (s["id"], c["id"], sb[1] - cb[1]))
    return (not bad), "title bands clear" if not bad else "intrusions: " + ", ".join(bad[:8])


def g_text(d, items):
    miss = [t for t in items if t.lower() not in d.alltext.lower()]
    return (not miss), "all present" if not miss else "missing: " + ", ".join(miss)


def g_services(d, req):
    miss = []
    for name, kws, n in req:
        got = [s for s in d.icons if any(k in d.cls(s) for k in kws)]
        if len(got) < n:
            miss.append("%s (%d/%d)" % (name, len(got), n))
    return (not miss), "all service icons present" if not miss else "missing: " + ", ".join(miss)


def g_peering(d):
    vnets = {c["id"] for c in d.containers_like(("VirtualNetworkContainer",), ("vnet",), exclude=("snet", "subnet"))}
    n = 0
    for l in d.lines:
        lab = " ".join(strip(t.get("text")) for t in (l.get("text") or [])).lower()
        ends = [l[e].get("shapeId") for e in ("endpoint1", "endpoint2")]
        if "peer" in lab or all(e in vnets for e in ends):
            n += 1
    return n >= 2, "%d peering connectors" % n


def g_pe_links(d):
    pes = [s for s in d.icons if "PrivateEndpoints" in d.cls(s)]
    targets = ("CognitiveServices", "AzureOpenAI", "AIStudio", "CognitiveSearch", "KeyVaults", "StorageAccounts",
               "ContainerRegistries", "MachineLearning", "BlobBlock")
    tid = {s["id"] for s in d.icons if any(k in d.cls(s) for k in targets)}
    linked = set()
    for l in d.lines:
        a, b = l["endpoint1"].get("shapeId"), l["endpoint2"].get("shapeId")
        for p, q in ((a, b), (b, a)):
            if p in {x["id"] for x in pes} and q in tid:
                linked.add(p)
    ok = len(pes) >= 6 and len(linked) >= 6
    return ok, "%d PE shapes, %d linked to a PaaS target" % (len(pes), len(linked))


def g_not_inside(d, what_cls, what_txt, cont_cls, cont_kw, exclude=()):
    things = d.find(what_cls, ()) or d.find((), what_txt)  # icon class first; text only as a fallback
    conts = d.containers_like(cont_cls, cont_kw, exclude)
    bad = ["%s in %s" % (s["id"], c["id"]) for s in things for c in conts if inside(box(s), box(c))]
    if not things:
        return False, "target shapes not found"
    return (not bad), ("%d shapes checked against %d containers" % (len(things), len(conts))) if not bad else "; ".join(bad[:6])


def _side(pos):
    x, y = pos["x"], pos["y"]
    return "left" if x == 0 else "right" if x == 1 else "top" if y == 0 else "bottom"


def g_titles_clear(d):
    """Model each connector (Lucid elbow geometry, measured) and test it against
    every titled container's top 40 px band."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
    from layout_to_lucid import model_path, _path_hits_box
    bands = []
    for c in d.cont:
        lab = d.label(c).strip()
        if lab:
            x, y, w, h = box(c)
            tw = min(w - 16, 60 + len(lab) * 7.5)  # icon gutter + estimated title text width
            bands.append((c["id"], (x + 8, y + 8, tw, 32)))
    bad = []
    for l in d.lines:
        e1, e2 = l["endpoint1"], l["endpoint2"]
        if e1.get("type") != "shapeEndpoint" or e2.get("type") != "shapeEndpoint":
            continue
        a, b = d.byid.get(e1["shapeId"]), d.byid.get(e2["shapeId"])
        if not a or not b:
            continue
        ab, bb = box(a), box(b)
        if e1.get("position") and e2.get("position"):
            pa = (ab[0] + ab[2] * e1["position"]["x"], ab[1] + ab[3] * e1["position"]["y"])
            pb = (bb[0] + bb[2] * e2["position"]["x"], bb[1] + bb[3] * e2["position"]["y"])
            path = model_path(pa, _side(e1["position"]), pb, _side(e2["position"]), min_run=0) if l.get("lineType") == "elbow" else [pa, pb]
            path = path or [pa, pb]
        else:
            path = [(ab[0] + ab[2] / 2, ab[1] + ab[3] / 2), (bb[0] + bb[2] / 2, bb[1] + bb[3] / 2)]
        for cid, band in bands:
            if cid in (a["id"], b["id"]):
                continue
            if _path_hits_box(path, band, inset=0, skip_ends=4):
                bad.append("%s x %s" % (l.get("id"), cid))
    return (not bad), "no connector crosses a container title" if not bad else "crossings: " + ", ".join(bad[:8])


def g_port_label(d):
    labs = [strip(t.get("text")) for l in d.lines for t in (l.get("text") or [])]
    hit = [x for x in labs if re.search(r"HTTPS|HTTP|TDS|TCP|443|1433", x, re.I)]
    return bool(hit), "%d protocol/port labels" % len(hit)


CASES = {
    "hub-two-spokes-expressroute": [
        lambda d: g_text(d, "10.100.0.0/16 10.100.0.0/26 10.100.1.0/27 10.100.2.0/26 10.101.0.0/16 10.101.0.0/24 10.101.4.0/22 10.102.0.0/16 10.102.1.0/24".split()),
        lambda d: g_services(d, [("firewall", ("Firewalls",), 1), ("gateway", ("VirtualNetworkGateways", "ExpressRoute"), 1),
                                 ("bastion", ("Bastions",), 1), ("appgw", ("ApplicationGateways",), 1), ("aks", ("KubernetesServices",), 1),
                                 ("cosmos", ("CosmosDB",), 1), ("keyvault", ("KeyVaults",), 1), ("pe", ("PrivateEndpoints",), 2)]),
        g_peering,
    ],
    "terraform-ai-to-lucid": [
        lambda d: g_text(d, ["10.20.0.0/16", "10.20.0.0/23", "10.20.2.0/24", "rg-ragchat-prod", "vnet-ragchat-prod"]),
        g_pe_links,
        lambda d: g_not_inside(d, ("CognitiveSearch", "KeyVaults", "StorageAccounts", "CognitiveServices", "AzureOpenAI"), (),
                               ("SubnetContainer",), ("snet", "subnet")),
    ],
    "webapp-frontdoor-private-sql": [
        lambda d: g_text(d, ["10.40.0.0/16", "10.40.1.0/24", "10.40.2.0/24"]),
        g_port_label,
        lambda d: g_not_inside(d, ("LogAnalytics",), ("log analytics",), ("VirtualNetworkContainer",), ("vnet",), exclude=("snet", "subnet")),
    ],
}


def grade(run, case, assertions):
    doc, err = load(run)
    results = []
    if doc is None:
        results = [{"text": a, "passed": False, "evidence": err} for a in assertions]
    else:
        ok, ev = g_valid(doc)
        results.append({"text": assertions[0], "passed": ok, "evidence": ev})
        try:
            d = D(doc)
            checks = [g_no_overlap, g_no_straddle, g_title_band] + CASES[case] + [g_titles_clear]
            for a, fn in zip(assertions[1:], checks):
                ok, ev = fn(d)
                results.append({"text": a, "passed": bool(ok), "evidence": ev})
        except Exception as e:  # noqa
            for a in assertions[len(results):]:
                results.append({"text": a, "passed": False, "evidence": "grader error: %r" % e})
    n = sum(r["passed"] for r in results)
    g = {"expectations": results,
         "summary": {"passed": n, "failed": len(results) - n, "total": len(results), "pass_rate": round(n / len(results), 3)}}
    json.dump(g, open(os.path.join(run, "grading.json"), "w"), indent=2)
    return g


if __name__ == "__main__":
    it = sys.argv[1]
    for meta in sorted(glob.glob(os.path.join(it, "*", "eval_metadata.json"))):
        m = json.load(open(meta, encoding="utf-8"))
        cdir = os.path.dirname(meta)
        for cfg in sorted(os.listdir(cdir)):
            run = os.path.join(cdir, cfg)
            if os.path.isdir(os.path.join(run, "outputs")):
                g = grade(run, m["eval_name"], m["assertions"])
                print("%-32s %-14s %d/%d  %s" % (m["eval_name"], cfg, g["summary"]["passed"], g["summary"]["total"],
                      " | ".join(r["evidence"][:60] for r in g["expectations"] if not r["passed"])))
