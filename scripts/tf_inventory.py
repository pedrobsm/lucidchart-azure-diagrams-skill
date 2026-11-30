#!/usr/bin/env python3
"""Extract an Azure resource inventory from Terraform (*.tf) and draft a topology.

This is a *structure* extractor, not a Terraform evaluator: it reads resource
blocks, literal attributes, variable defaults and locals, and the references
between resources. It never runs Terraform and never needs credentials.

Usage:
    python tf_inventory.py examples/terraform-ai-landing-zone              # inventory JSON to stdout
    python tf_inventory.py <dir> --draft topology.draft.json               # + draft topology.json

The draft is deliberately conservative: containment comes only from explicit
references (resource_group_name, virtual_network_name, subnet_id,
infrastructure_subnet_id, container_app_environment_id) and edges only from
private endpoints, role assignments and diagnostics wiring. Data-flow edges
(protocol/port) are a design statement, so the agent adds them after reading the
code and marks anything inferred with "assumed": true.

Python 3.8+ standard library only.
"""

import argparse
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from azure_catalog import SERVICES  # noqa: E402

# azurerm resource type -> catalog service key (None = not drawn as a node)
TF_MAP = {
    "azurerm_firewall": "azure_firewall", "azurerm_firewall_policy": "firewall_policy",
    "azurerm_virtual_network_gateway": "vpn_gateway", "azurerm_local_network_gateway": "local_network_gateway",
    "azurerm_express_route_circuit": "expressroute_circuit", "azurerm_bastion_host": "bastion",
    "azurerm_private_dns_resolver": "dns_private_resolver", "azurerm_dns_zone": "dns_zone",
    "azurerm_private_endpoint": "private_endpoint", "azurerm_private_link_service": "private_link_service",
    "azurerm_application_gateway": "application_gateway", "azurerm_web_application_firewall_policy": "waf_policy",
    "azurerm_cdn_frontdoor_profile": "front_door", "azurerm_lb": "load_balancer",
    "azurerm_nat_gateway": "nat_gateway", "azurerm_public_ip": "public_ip",
    "azurerm_route_table": "route_table", "azurerm_network_ddos_protection_plan": "ddos_protection",
    "azurerm_linux_virtual_machine": "virtual_machine", "azurerm_windows_virtual_machine": "virtual_machine",
    "azurerm_linux_virtual_machine_scale_set": "vmss", "azurerm_windows_virtual_machine_scale_set": "vmss",
    "azurerm_kubernetes_cluster": "aks", "azurerm_container_app_environment": "container_apps_environment",
    "azurerm_container_app": "container_app", "azurerm_container_registry": "container_registry",
    "azurerm_container_group": "container_instances", "azurerm_linux_function_app": "function_app",
    "azurerm_windows_function_app": "function_app", "azurerm_linux_web_app": "app_service",
    "azurerm_windows_web_app": "app_service", "azurerm_service_plan": "app_service_plan",
    "azurerm_static_web_app": "static_web_app",
    "azurerm_mssql_server": "sql_server", "azurerm_mssql_database": "sql_database",
    "azurerm_mssql_managed_instance": "sql_managed_instance", "azurerm_cosmosdb_account": "cosmos_db",
    "azurerm_postgresql_flexible_server": "postgresql", "azurerm_mysql_flexible_server": "mysql",
    "azurerm_redis_cache": "redis", "azurerm_storage_account": "storage_account",
    "azurerm_data_factory": "data_factory", "azurerm_databricks_workspace": "databricks",
    "azurerm_synapse_workspace": "synapse",
    "azurerm_ai_foundry": "ai_foundry", "azurerm_ai_foundry_project": "ai_foundry_project",
    "azurerm_ai_services": "ai_services", "azurerm_cognitive_account": "ai_services",
    "azurerm_search_service": "ai_search", "azurerm_machine_learning_workspace": "machine_learning",
    "azurerm_bot_service_azure_bot": "bot_service",
    "azurerm_user_assigned_identity": "managed_identity", "azurerm_key_vault": "key_vault",
    "azurerm_log_analytics_workspace": "log_analytics", "azurerm_application_insights": "app_insights",
    "azurerm_api_management": "api_management", "azurerm_servicebus_namespace": "service_bus",
    "azurerm_eventgrid_topic": "event_grid", "azurerm_eventhub_namespace": "event_hubs",
    "azurerm_logic_app_workflow": "logic_app", "azurerm_app_configuration": "app_configuration",
    "azurerm_recovery_services_vault": "backup_vault", "azurerm_data_protection_backup_vault": "backup_vault",
    "azurerm_automation_account": "automation_account",
}
# Types that shape the drawing but are not nodes.
STRUCTURAL = {"azurerm_resource_group", "azurerm_virtual_network", "azurerm_subnet"}
FOLDED = {  # summarised on another node or as an edge, never drawn on their own
    "azurerm_private_dns_zone", "azurerm_private_dns_zone_virtual_network_link",
    "azurerm_subnet_network_security_group_association", "azurerm_subnet_route_table_association",
    "azurerm_network_security_group", "azurerm_role_assignment", "azurerm_cognitive_deployment",
    "azurerm_monitor_diagnostic_setting", "azurerm_virtual_network_peering",
}

REF_RE = re.compile(r"\b(azurerm_[a-z0-9_]+)\.([A-Za-z_][A-Za-z0-9_-]*)")
BLOCK_RE = re.compile(r'^\s*(resource|data|variable|locals|output|module|provider|terraform)\b\s*((?:"[^"]*"\s*)*)\{', re.M)


def strip_comments(src):
    out, i, n = [], 0, len(src)
    in_str = False
    while i < n:
        c = src[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(src[i + 1]); i += 2; continue
            if c == '"':
                in_str = False
            i += 1
            continue
        if c == '"':
            in_str = True; out.append(c); i += 1; continue
        if c == "#" or src.startswith("//", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
            continue
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        out.append(c); i += 1
    return "".join(out)


def match_brace(src, start):
    """Index just after the brace that closes the one at ``start``."""
    depth, i, n, in_str = 0, start, len(src), False
    while i < n:
        c = src[i]
        if in_str:
            if c == "\\":
                i += 2; continue
            if c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise ValueError("unbalanced braces")


def parse_body(body):
    """Top-level ``key = value`` attributes and nested blocks of an HCL body."""
    attrs, blocks = {}, {}
    i, n = 0, len(body)
    while i < n:
        m = re.compile(r"\s*([A-Za-z_][A-Za-z0-9_-]*)\s*(=|\{|\")").match(body, i)
        if not m:
            j = body.find("\n", i)
            i = n if j < 0 else j + 1
            continue
        key, tok = m.group(1), m.group(2)
        if tok == "=":
            j = m.end()
            depth, in_str, k = 0, False, j
            while k < n:
                c = body[k]
                if in_str:
                    if c == "\\":
                        k += 2; continue
                    if c == '"':
                        in_str = False
                elif c == '"':
                    in_str = True
                elif c in "[{(":
                    depth += 1
                elif c in "]})":
                    depth -= 1
                elif c == "\n" and depth <= 0:
                    break
                k += 1
            attrs[key] = body[j:k].strip()
            i = k + 1
        else:
            brace = body.find("{", m.start(2))
            end = match_brace(body, brace)
            sub_a, sub_b = parse_body(body[brace + 1:end - 1])
            blocks.setdefault(key, []).append({"attrs": sub_a, "blocks": sub_b})
            i = end
    return attrs, blocks


def literal(expr, env):
    """Best-effort evaluation of simple literals and ${var.x}/${local.x} interpolation."""
    e = expr.strip()
    if e.startswith('"') and e.endswith('"') and e.count('"') >= 2:
        s = e[1:-1]
        def sub(m):
            v = env.get(m.group(1))
            return v if isinstance(v, str) else m.group(0)
        return re.sub(r"\$\{((?:var|local)\.[A-Za-z0-9_]+)\}", sub, s)
    if re.fullmatch(r"-?\d+(\.\d+)?", e):
        return float(e) if "." in e else int(e)
    if e in ("true", "false"):
        return e == "true"
    if e.startswith("[") and e.endswith("]"):
        items = [x.strip() for x in e[1:-1].split(",") if x.strip()]
        return [literal(x, env) for x in items]
    if re.fullmatch(r"(var|local)\.[A-Za-z0-9_]+", e):
        return env.get(e, e)
    return e  # unresolved expression, kept verbatim


def load(directory):
    files = sorted(glob.glob(os.path.join(directory, "*.tf")))
    if not files:
        raise SystemExit("no .tf files in %s" % directory)
    raw_blocks = []
    for f in files:
        with open(f, encoding="utf-8") as fh:
            src = strip_comments(fh.read())
        for m in BLOCK_RE.finditer(src):
            labels = re.findall(r'"([^"]*)"', m.group(2))
            brace = m.end() - 1
            end = match_brace(src, brace)
            raw_blocks.append((m.group(1), labels, src[brace + 1:end - 1], os.path.basename(f)))
    env = {}
    for kind, labels, body, _ in raw_blocks:  # variables first, then locals (2 passes for chains)
        if kind == "variable" and labels:
            a, _b = parse_body(body)
            if "default" in a:
                env["var." + labels[0]] = literal(a["default"], env)
    for _ in range(2):
        for kind, labels, body, _ in raw_blocks:
            if kind == "locals":
                a, _b = parse_body(body)
                for k, v in a.items():
                    env["local." + k] = literal(v, env)
    resources = []
    for kind, labels, body, fname in raw_blocks:
        if kind != "resource" or len(labels) < 2:
            continue
        a, b = parse_body(body)
        refs = sorted(set("%s.%s" % r for r in REF_RE.findall(body)) - {"%s.%s" % (labels[0], labels[1])})
        res = {"address": "%s.%s" % (labels[0], labels[1]), "type": labels[0], "name": labels[1],
               "file": fname, "attributes": {k: literal(v, env) for k, v in a.items()},
               "blocks": sorted(b), "references": refs,
               "for_each": "for_each" in a or "count" in a}
        # common nested facts worth surfacing
        if "private_service_connection" in b:
            psc = b["private_service_connection"][0]["attrs"]
            res["private_link_target"] = _ref_of(psc.get("private_connection_resource_id", ""))
            res["subresource"] = literal(psc.get("subresource_names", "[]"), env)
        if "delegation" in b:
            sd = b["delegation"][0]["blocks"].get("service_delegation", [{}])[0].get("attrs", {})
            res["delegation"] = literal(sd.get("name", '""'), env)
        if "model" in b:
            res["model"] = {k: literal(v, env) for k, v in b["model"][0]["attrs"].items()}
        resources.append(res)
    return {"source": os.path.abspath(directory), "files": [os.path.basename(f) for f in files],
            "variables": {k: v for k, v in env.items()}, "resources": resources}


def _ref_of(expr):
    m = REF_RE.search(expr or "")
    return "%s.%s" % m.groups() if m else None


def _id(address):
    return re.sub(r"[^A-Za-z0-9_]", "_", address.replace("azurerm_", "")).strip("_")[:60]


def draft_topology(inv, title=None):
    res = {r["address"]: r for r in inv["resources"]}
    def a(r, k, default=None):
        return r["attributes"].get(k, default)
    def attr_ref(r, key):
        return _ref_of(str(r["attributes"].get(key, "")))

    nodes, containers, edges, notes = {}, {}, [], []
    # resource groups
    for r in res.values():
        if r["type"] == "azurerm_resource_group":
            containers[r["address"]] = {"id": _id(r["address"]), "kind": "resource_group",
                                        "label": a(r, "name", r["name"]), "details": a(r, "location"),
                                        "source": r["address"], "children": []}
    def rg_of(r):
        ref = attr_ref(r, "resource_group_name")
        return containers.get(ref)
    # vnets and subnets
    for r in res.values():
        if r["type"] == "azurerm_virtual_network":
            space = a(r, "address_space")
            c = {"id": _id(r["address"]), "kind": "vnet", "label": a(r, "name", r["name"]),
                 "cidr": space if isinstance(space, list) else [space], "source": r["address"], "children": []}
            containers[r["address"]] = c
            (rg_of(r) or {"children": []})["children"].append(c)
    nsg_subnets = {_ref_of(str(r["attributes"].get("subnet_id", ""))) for r in res.values()
                   if r["type"] == "azurerm_subnet_network_security_group_association"}
    for r in res.values():
        if r["type"] == "azurerm_subnet":
            pref = a(r, "address_prefixes")
            c = {"id": _id(r["address"]), "kind": "subnet", "label": a(r, "name", r["name"]),
                 "cidr": pref[0] if isinstance(pref, list) and len(pref) == 1 else pref,
                 "nsg": r["address"] in nsg_subnets, "source": r["address"], "children": []}
            if r.get("delegation"):
                c["details"] = "delegated: " + str(r["delegation"])
            containers[r["address"]] = c
            vnet = containers.get(attr_ref(r, "virtual_network_name"))
            if vnet:
                vnet["children"].append(c)
            else:
                notes.append("%s: VNet not resolvable from references; placed in its RG" % r["address"])
                (rg_of(r) or {"children": []})["children"].append(c)
    # nodes
    deployments = {}
    for r in res.values():
        if r["type"] == "azurerm_cognitive_deployment":
            acct = attr_ref(r, "cognitive_account_id")
            deployments.setdefault(acct, []).append(str((r.get("model") or {}).get("name", r["name"])))
    for r in res.values():
        svc = TF_MAP.get(r["type"])
        if svc is None:
            if r["type"] not in STRUCTURAL | FOLDED and r["type"].startswith("azurerm_"):
                notes.append("%s: type not mapped to an icon (add it to TF_MAP or draw as service 'generic')" % r["address"])
            continue
        node = {"id": _id(r["address"]), "service": svc, "label": a(r, "name", r["name"]), "source": r["address"]}
        sku = a(r, "sku_name") or a(r, "sku")
        if isinstance(sku, str) and not sku.startswith(("azurerm_", "var.", "local.")):
            node["sku"] = sku
        if r["address"] in deployments:
            node["details"] = "deployments: " + ", ".join(deployments[r["address"]])
        if r["type"] == "azurerm_private_endpoint" and r.get("subresource"):
            node["details"] = "subresource: " + ", ".join(map(str, r["subresource"]))
        nodes[r["address"]] = node
        parent = None
        for key in ("subnet_id", "infrastructure_subnet_id"):
            parent = containers.get(attr_ref(r, key)) or parent
        if parent is None and r["type"] == "azurerm_container_app":
            env = attr_ref(r, "container_app_environment_id")
            env_r = res.get(env)
            if env_r:
                parent = containers.get(attr_ref(env_r, "infrastructure_subnet_id"))
        if parent is None and r["type"] == "azurerm_ai_foundry_project":
            hub = res.get(attr_ref(r, "ai_services_hub_id"))
            parent = rg_of(hub) if hub else None
        parent = parent or rg_of(r)
        if parent is None:
            notes.append("%s: no resource group reference; placed at root" % r["address"])
        node["_parent"] = parent
    # Private DNS zones collapse into one node per RG
    zones = [r for r in res.values() if r["type"] == "azurerm_private_dns_zone"]
    if zones:
        rg = rg_of(zones[0])
        n_zones = 0
        for z in zones:
            fe = str(z["attributes"].get("for_each", ""))
            val = inv["variables"].get(fe.strip(), fe)
            n_zones += len(re.findall(r"=", str(val))) if z["for_each"] else 1
        nodes["__pdns"] = {"id": "private_dns_zones", "service": "private_dns_zone",
                           "label": "Private DNS Zones", "details": "%d privatelink zones" % max(n_zones, 1),
                           "_parent": rg}
    # edges
    for r in res.values():
        if r["type"] == "azurerm_private_endpoint" and r.get("private_link_target") in nodes:
            edges.append({"from": nodes[r["address"]]["id"], "to": nodes[r["private_link_target"]]["id"],
                          "type": "private_link", "label": "Private Link"})
        if r["type"] == "azurerm_role_assignment":
            scope = attr_ref(r, "scope")
            principal = attr_ref(r, "principal_id")
            role = a(r, "role_definition_name", "RBAC")
            if scope in nodes and principal in nodes:
                consumer = principal
                # a user-assigned identity is drawn on the compute that uses it
                for c in (res.values() if res[principal]["type"] == "azurerm_user_assigned_identity" else []):
                    if principal in c["references"] and c["type"] in ("azurerm_container_app", "azurerm_linux_web_app",
                                                                          "azurerm_linux_function_app", "azurerm_kubernetes_cluster"):
                        consumer = c["address"]
                edges.append({"from": nodes[consumer]["id"], "to": nodes[scope]["id"], "type": "control_plane",
                              "label": "RBAC: %s" % role})
        if r["type"] in ("azurerm_container_app_environment", "azurerm_application_insights"):
            law = attr_ref(r, "log_analytics_workspace_id") or attr_ref(r, "workspace_id")
            if law in nodes and r["address"] in nodes:
                edges.append({"from": nodes[r["address"]]["id"], "to": nodes[law]["id"], "type": "control_plane",
                              "label": "Logs"})
    # assemble tree
    roots = []
    def attach(child, parent):
        (parent["children"] if parent is not None else roots).append(child)
    for c in containers.values():
        if c["kind"] == "resource_group":
            roots.append(c)
    for n in nodes.values():
        parent = n.pop("_parent", None)
        attach(n, parent)
    for c in containers.values():
        if not c["children"]:
            c.pop("children")
    return {"schema_version": "1.0", "title": title or "Azure architecture (draft from Terraform)",
            "metadata": {"source": "Terraform: " + ", ".join(inv["files"]), "subtitle": "DRAFT - review before rendering"},
            "children": roots, "edges": edges, "_notes": notes}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Inventory Terraform Azure resources and draft a topology.json.")
    ap.add_argument("directory")
    ap.add_argument("--draft", help="write a draft topology.json here")
    ap.add_argument("--title")
    ap.add_argument("-o", "--output", help="write the inventory JSON here instead of stdout")
    a = ap.parse_args(argv)
    inv = load(a.directory)
    text = json.dumps(inv, indent=2, default=str)
    if a.output:
        with open(a.output, "w", encoding="utf-8") as fh:
            fh.write(text)
    elif not a.draft:
        print(text)
    counts = {}
    for r in inv["resources"]:
        counts[r["type"]] = counts.get(r["type"], 0) + 1
    print("inventory: %d resources across %d files" % (len(inv["resources"]), len(inv["files"])), file=sys.stderr)
    for t, n in sorted(counts.items()):
        mark = "node" if t in TF_MAP else ("structure" if t in STRUCTURAL else ("folded" if t in FOLDED else "UNMAPPED"))
        print("  %-55s %2d  %s" % (t, n, mark), file=sys.stderr)
    if a.draft:
        topo = draft_topology(inv, a.title)
        for note in topo["_notes"]:
            print("NOTE  " + note, file=sys.stderr)
        with open(a.draft, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(topo, indent=2))
        print("draft topology -> %s (refine: add data-flow edges, tiers, ingress, then run layout_to_lucid.py)" % a.draft,
              file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
