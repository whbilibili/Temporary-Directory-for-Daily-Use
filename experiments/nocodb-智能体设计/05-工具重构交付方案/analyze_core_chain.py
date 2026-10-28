"""Rebuild the core-chain inventory and issue counts from fixed public evidence.

Read-only analysis of saved official source/OpenAPI. No network or business calls.
"""
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EVIDENCE = ROOT / "evidence/core-chain"
COMMIT = "676782992299d345c8edde95ea8bc0bf922a7a57"
spec = json.loads((EVIDENCE / "swagger-v3.json").read_text())
config = json.loads((EVIDENCE / "audit-input.json").read_text())
controllers = {
    "base": ("bases-v3.controller.ts", {
        "workspace-project-list":"list",
    }),
    "table": ("tables-v3.controller.ts", {}),
    "field": ("columns-v3.controller.ts", {}),
    "record": ("data-v3.controller.ts", {}),
    "link": ("data-v3.controller.ts", {}),
    "attachment": ("data-v3.controller.ts", {}),
}
# Explicit operation→handler mapping, verified against both source and OpenAPI.
handlers = {
    ("base", "get", False): "list",
}
handler_by_path_method = {}
def bind(path, mapping):
    for method, handler in mapping.items():
        handler_by_path_method[(path, method)] = handler
base = "/api/v3/meta/bases/{baseId}"
data = "/api/v3/data/{baseId}/{tableId}"
bind("/api/v3/meta/workspaces/{workspaceId}/bases", {"get":"list","post":"baseCreate"})
bind(base, {"get":"baseGet","patch":"baseUpdate","delete":"baseDelete"})
bind(base+"/tables", {"get":"tableList","post":"tableCreate"})
bind(base+"/tables/{tableId}", {"get":"tableGet","patch":"tableUpdate","delete":"tableDelete"})
bind(base+"/tables/{tableId}/fields", {"post":"columnAdd"})
bind(base+"/fields/{fieldId}", {"get":"columnGet","patch":"columnUpdate","delete":"columnDelete"})
bind(base+"/fields/{fieldId}/options", {"post":"columnOptionsAdd","delete":"columnOptionsDelete"})
bind(data+"/records", {"get":"dataList","post":"dataInsert","patch":"dataUpdate","delete":"dataDelete"})
bind(data+"/records/upsert", {"post":"dataUpsert"})
bind(data+"/records/{recordId}", {"get":"dataRead"})
bind(data+"/records/{recordId}/fields/{fieldId}/upload", {"post":"dataAttachmentUpload"})
bind(data+"/count", {"get":"dataCount"})
bind(data+"/links/{linkFieldId}/{recordId}", {"get":"nestedDataList","post":"nestedLink","delete":"nestedUnlink"})

rows = []
for group, path, methods in config["selections"]:
    for method in methods:
        operation = spec["paths"][path][method]
        source_name = controllers[group][0]
        source = (EVIDENCE / source_name).read_text()
        handler = handler_by_path_method[(path, method)]
        pattern = rf"(?:^|\n)  async {handler}\("
        match = re.search(pattern, source)
        assert match, (source_name, handler)
        before = source[:match.start()]
        prev_method = before.rfind("\n  async ")
        decorator_block = before[prev_method if prev_method >= 0 else before.find("export class"):]
        assert "@Acl(" in decorator_block, (source_name, handler, "no ACL")
        acl = list(re.finditer(r"@Acl\(([^\n]+)", decorator_block))[-1].group(1).strip()
        acl = acl.rstrip(",")
        assert "GlobalGuard" in source and "@UseGuards(" in source
        key = f"{method.upper()} {path}"
        tags = [issue["id"] for issue in config["issues"] if key in issue["methods"]]
        rows.append({
            "id": f"R{len(rows)+1:02d}",
            "group": group,
            "method": method.upper(),
            "path": path,
            "operation_id": operation.get("operationId", ""),
            "source": source_name,
            "handler": handler,
            "handler_line": source[:match.start()].count("\n") + 2,
            "acl_declaration": acl,
            "global_guard_declared": True,
            "mutating": method != "get",
            "issue_tags": tags,
        })
by_key = {f'{r["method"]} {r["path"]}':r for r in rows}
assert len(rows) == len(by_key) == 27
assert Counter(r["group"] for r in rows) == {
    "base":5,"table":5,"field":6,"record":7,"link":3,"attachment":1
}
assert sum(r["mutating"] for r in rows) == 18
for issue in config["issues"]:
    assert len(issue["methods"]) == len(set(issue["methods"]))
    assert all(key in by_key for key in issue["methods"])
# Verify the most load-bearing counts directly in the fixed OpenAPI.
for key in config["issues"][0]["methods"]:
    method, path = key.split(" ", 1)
    assert any(p.get("name")=="where" and p["schema"]["type"]=="string"
               for p in spec["paths"][path][method.lower()]["parameters"])
field_branches = len(spec["components"]["schemas"]["CreateField"]["allOf"][0]["oneOf"])
assert field_branches == 34
for method in ["post","patch","delete"]:
    body = spec["paths"][data+"/records"][method]["requestBody"]["content"]["application/json"]["schema"]
    assert any("10 records" in choice.get("description","") for choice in body["oneOf"])
assert spec["components"]["schemas"]["DataUpsertRequest"]["properties"]["fieldsToMergeOn"]["maxItems"] == 3
summary = {
    "date":"2026-10-18",
    "source_commit":COMMIT,
    "counting_unit":"HTTP method + canonical OpenAPI path; controller aliases excluded",
    "rest_operations":len(rows),
    "read_operations":sum(not r["mutating"] for r in rows),
    "write_operations":sum(r["mutating"] for r in rows),
    "by_group":dict(Counter(r["group"] for r in rows)),
    "acl_and_global_guard_declared":len(rows),
    "field_schema_branches":field_branches,
    "issue_counts":{i["id"]:len(i["methods"]) for i in config["issues"]},
    "tagged_operations":sum(bool(r["issue_tags"]) for r in rows),
    "distinct_issue_categories":len(config["issues"]),
    "confirmed_security_vulnerabilities":None,
    "runtime_tested":False,
}
(ROOT/"core-chain-inventory.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2)+"\n")
(ROOT/"core-chain-summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n")
with (ROOT/"core-chain-inventory.csv").open("w",newline="") as f:
    writer = csv.DictWriter(f,fieldnames=list(rows[0]))
    writer.writeheader()
    for row in rows:
        writer.writerow(dict(row,issue_tags=";".join(row["issue_tags"])))
manifest = []
for file in sorted(EVIDENCE.iterdir()):
    if file.is_file() and file.name != "manifest.json":
        manifest.append({"file":file.name,"bytes":file.stat().st_size,
                         "sha256":hashlib.sha256(file.read_bytes()).hexdigest()})
(EVIDENCE/"manifest.json").write_text(json.dumps({
    "source_commit":COMMIT,"retrieved_date":"2026-10-18",
    "public_source_only":True,"files":manifest
},ensure_ascii=False,indent=2)+"\n")
print(json.dumps(summary,ensure_ascii=False,indent=2))

