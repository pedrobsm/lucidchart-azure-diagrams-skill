"""Stdlib-only tests: python -m unittest discover -s tests -v"""
import copy
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import layout_to_lucid as L  # noqa: E402
import tf_inventory as T  # noqa: E402

EXAMPLES = ["hub-spoke-landing-zone", "terraform-ai-landing-zone", "aks-private-endpoints"]


def load(name):
    with open(os.path.join(ROOT, "examples", name, "topology.json"), encoding="utf-8") as fh:
        return json.load(fh)


def minimal():
    return {"children": [{"id": "vnet", "kind": "vnet", "cidr": "10.0.0.0/16", "children": [
        {"id": "snet", "kind": "subnet", "cidr": "10.0.1.0/24", "children": [
            {"id": "a", "service": "app_service"}, {"id": "b", "service": "sql_database"}]}]}],
        "edges": [{"from": "a", "to": "b", "protocol": "TDS", "port": "1433"}]}


class ValidationTests(unittest.TestCase):
    def errors(self, topo):
        _doc, errors, _w, _le, _lw, _s = L.build(topo)
        return errors

    def test_minimal_ok(self):
        doc, errors, _w, lerr, _lw, stats = L.build(minimal())
        self.assertEqual(errors, [])
        self.assertEqual(lerr, [])
        self.assertEqual(stats["nodes"], 2)

    def test_duplicate_id(self):
        t = minimal()
        t["children"][0]["children"][0]["children"][1]["id"] = "a"
        self.assertTrue(any("duplicate id" in e for e in self.errors(t)))

    def test_missing_id(self):
        t = minimal()
        del t["children"][0]["children"][0]["children"][0]["id"]
        self.assertTrue(any("missing required 'id'" in e for e in self.errors(t)))

    def test_unknown_edge_endpoint(self):
        t = minimal()
        t["edges"].append({"from": "a", "to": "nope"})
        self.assertTrue(any("unknown id 'nope'" in e for e in self.errors(t)))

    def test_unknown_service_suggests(self):
        t = minimal()
        t["children"][0]["children"][0]["children"][0]["service"] = "app_servce"
        errs = self.errors(t)
        self.assertTrue(any("did you mean" in e and "app_service" in e for e in errs), errs)

    def test_cycle_in_flat_form(self):
        t = {"containers": [{"id": "x", "kind": "group", "parent": "y"}, {"id": "y", "kind": "group", "parent": "x"}],
             "nodes": [{"id": "n", "service": "vm", "parent": "x"}]}
        self.assertTrue(any("cycle" in e for e in self.errors(t)))

    def test_subnet_outside_vnet_cidr(self):
        t = minimal()
        t["children"][0]["children"][0]["cidr"] = "10.9.0.0/24"
        self.assertTrue(any("outside VNet" in e for e in self.errors(t)))

    def test_overlapping_subnets(self):
        t = minimal()
        t["children"][0]["children"].append({"id": "snet2", "kind": "subnet", "cidr": "10.0.1.128/25"})
        self.assertTrue(any("overlap" in e for e in self.errors(t)))

    def test_subnet_must_be_in_vnet(self):
        t = {"children": [{"id": "rg", "kind": "rg", "children": [{"id": "s", "kind": "subnet", "cidr": "10.0.0.0/24"}]}]}
        self.assertTrue(any("direct child of a 'vnet'" in e for e in self.errors(t)))

    def test_bad_edge_type(self):
        t = minimal()
        t["edges"][0]["type"] = "telepathy"
        self.assertTrue(any("unknown edge type" in e for e in self.errors(t)))


class GeometryTests(unittest.TestCase):
    def layout(self, topo):
        topo = json.loads(json.dumps(topo))
        roots, items, errors, warnings, edges = L.parse_topology(topo)
        self.assertEqual(errors, [])
        lay = L.Layout(roots, items, edges, topo)
        lay.run()
        return lay, items

    def test_examples_build_clean(self):
        for name in EXAMPLES:
            with self.subTest(example=name):
                doc, errors, _w, lerr, lwarn, stats = L.build(load(name))
                self.assertEqual(errors, [], name)
                self.assertEqual(lerr, [], name)
                real = [w for w in lwarn if not w.startswith("auto-padding")]
                self.assertEqual(real, [], "%s: %s" % (name, real))
                self.assertLess(len(json.dumps(doc)), 2 * 1024 * 1024)

    def test_spacing_and_header_clearance(self):
        lay, items = self.layout(load("hub-spoke-landing-zone"))
        S = lay.S
        nodes = [i for i in items.values() if not i.is_container]
        for i, a in enumerate(nodes):
            for b in nodes[i + 1:]:
                gx, gy = L._overlap_gap(a.footprint(), b.footprint())
                self.assertTrue(gx >= S["min_clearance"] - 0.5 or gy >= S["min_clearance"] - 0.5, (a.id, b.id))
            for b in nodes:
                if a is b:
                    continue
                ax, ay, _, _ = a.shape_box()
                bx, by, _, _ = b.shape_box()
                if abs(ay - by) < 1 and a.parent is b.parent:
                    self.assertGreaterEqual(abs(ax - bx) - a.icon_w, S["node_gap_x"] - 1, (a.id, b.id))
        for it in items.values():
            if it.parent is not None:
                self.assertGreaterEqual(it.ay, it.parent.ay + S["pad_top"] - 0.5, it.id)
                self.assertGreaterEqual(it.ax, it.parent.ax + S["pad_side"] - 0.5, it.id)

    def test_deterministic(self):
        a = json.dumps(L.build(load("terraform-ai-landing-zone"))[0], sort_keys=True)
        b = json.dumps(L.build(load("terraform-ai-landing-zone"))[0], sort_keys=True)
        self.assertEqual(a, b)

    def test_input_not_mutated(self):
        t = load("hub-spoke-landing-zone")
        before = copy.deepcopy(t)
        L.build(t)
        self.assertEqual(t, before)

    def test_model_path_midpoint_elbow(self):
        p = L.model_path((0, 0), "right", (200, 100), "left")
        self.assertEqual(p, [(0, 0), (100.0, 0), (100.0, 100), (200, 100)])
        self.assertIsNone(L.model_path((0, 0), "right", (-50, 0), "left"))

    def test_multiline_label_uses_one_paragraph_per_line(self):
        html = L.edge_label({"label": "S2S", "protocol": "UDP", "port": "500"})
        self.assertEqual(html.count("<p "), 2)
        self.assertNotIn("<br>", html)


class LegendAndLintTests(unittest.TestCase):
    def test_legend_is_lines_not_shapes(self):
        doc = L.build(load("hub-spoke-landing-zone"))[0]
        pg = doc["pages"][0]
        legend_shapes = [s["id"] for s in pg["shapes"] if s["id"].startswith("legend__")]
        self.assertEqual(sorted(legend_shapes), ["legend__frame", "legend__title"])
        rows = [l for l in pg["lines"] if l["id"].startswith("legend__")]
        self.assertGreaterEqual(len(rows), 5)
        ys = sorted(l["endpoint1"]["position"]["y"] for l in rows)
        self.assertTrue(all(b - a >= 44 for a, b in zip(ys, ys[1:])))  # labels keep 20px clearance

    def test_assumed_container_marked(self):
        t = minimal()
        t["children"][0]["assumed"] = True
        doc = L.build(t)[0]
        vnet = [s for s in doc["pages"][0]["shapes"] if s["id"] == "vnet"][0]
        self.assertIn("(?)", vnet["text"])
        self.assertTrue(any("assumption" in (l.get("text") or [{}])[0].get("text", "") for l in doc["pages"][0]["lines"]))

    def test_title_crossing_is_reported(self):
        t = {"children": [{"id": "vnet", "kind": "vnet", "cidr": "10.0.0.0/16", "arrange": "row", "children": [
            {"id": "s1", "kind": "subnet", "label": "snet-a", "cidr": "10.0.1.0/24", "children": [{"id": "app", "service": "app_service"}]},
            {"id": "s2", "kind": "subnet", "label": "snet-b", "cidr": "10.0.2.0/24", "children": [{"id": "pe", "service": "private_endpoint"}]}]},
            {"id": "law", "service": "log_analytics"}],
            "edges": [{"from": "app", "to": "law", "type": "control_plane", "label": "logs", "from_side": "top", "to_side": "top"}]}
        _d, errors, _w, _le, lwarn, _s = L.build(t)
        self.assertEqual(errors, [])
        self.assertTrue(any("crosses the title" in w for w in lwarn), lwarn)

    def test_align_with_never_overlaps(self):
        t = {"arrange": "tiers", "children": [
            {"id": "ext", "kind": "external", "align_with": "app", "children": [{"id": "u", "service": "users"}]},
            {"id": "rg", "kind": "rg", "children": [{"id": "app", "service": "app_service"}, {"id": "db", "service": "sql_database"}]}],
            "edges": [{"from": "u", "to": "app", "protocol": "HTTPS", "port": "443"}]}
        for tiers in (None, (0, 0)):
            tt = json.loads(json.dumps(t))
            if tiers:
                for c, tier in zip(tt["children"], tiers):
                    c["tier"] = tier
            _d, errors, _w, lerr, _lw, _s = L.build(tt)
            self.assertEqual((errors, lerr), ([], []), tiers)

    def test_find_services(self):
        self.assertIn("front_door", L.find_services("front door"))
        self.assertIn("closest", L.find_services("zzzz-not-a-service"))


class TerraformTests(unittest.TestCase):
    def test_inventory_and_draft(self):
        inv = T.load(os.path.join(ROOT, "examples", "terraform-ai-landing-zone"))
        types = {r["type"] for r in inv["resources"]}
        self.assertIn("azurerm_ai_foundry", types)
        self.assertEqual(len(inv["resources"]), 34)
        draft = T.draft_topology(inv)
        doc, errors, _w, lerr, _lw, stats = L.build(draft)
        self.assertEqual(errors, [])
        self.assertEqual(lerr, [])
        pl = [e for e in draft["edges"] if e["type"] == "private_link"]
        self.assertEqual(len(pl), 6)
        rbac_sources = {e["from"] for e in draft["edges"] if e["label"].startswith("RBAC")}
        self.assertIn("search_service_ai", rbac_sources)  # search identity, not the app

    def test_variable_interpolation(self):
        inv = T.load(os.path.join(ROOT, "examples", "terraform-ai-landing-zone"))
        names = {r["address"]: r["attributes"].get("name") for r in inv["resources"]}
        self.assertEqual(names["azurerm_resource_group.ai"], "rg-ragchat-prod")
        self.assertEqual(names["azurerm_virtual_network.ai"], "vnet-ragchat-prod")


if __name__ == "__main__":
    unittest.main()
