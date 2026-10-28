"""Validate delivery materials only. Does not call a model or a NocoDB service."""
import csv
import hashlib
import io
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SUPPORT = ROOT / "support"
CSV = ROOT / "03-测试用例-450.csv"
EXPECTED = ["场景编号", "场景名称", "用例编号", "测试输入（用户问题）", "预期行为（检查点）", "备注"]


def main():
    payload = CSV.read_bytes()
    assert payload.startswith(b"\xef\xbb\xbf"), "CSV needs UTF-8 BOM"
    decoded = payload.decode("utf-8-sig")
    records = list(csv.reader(io.StringIO(decoded, newline=""), strict=True))
    assert records[0] == EXPECTED
    rows = records[1:]
    assert len(rows) == 450
    assert all(len(row) == 6 and all(cell.strip() for cell in row) for row in rows)
    assert len({row[2] for row in rows}) == 450
    assert len({row[3] for row in rows}) == 450
    assert Counter(row[0] for row in rows) == {f"S{i:02d}": 15 for i in range(1, 31)}
    assert all(re.fullmatch(r"S\d{2}-C\d{3}", row[2]) for row in rows)
    assert all(not cell.startswith(("=", "+", "-", "@")) for row in rows for cell in row)
    assert sum("分组=开发" in row[5] for row in rows) == 150
    assert sum("分组=留出" in row[5] for row in rows) == 300
    assert all(len(re.findall(r"难度=(?:简单|复杂)", row[5])) == 1 for row in rows)

    manifest = json.loads((SUPPORT / "case-manifest.json").read_text())
    fixture = json.loads((SUPPORT / "fixtures.json").read_text())
    assert [c["id"] for c in manifest["cases"]] == [row[2] for row in rows]
    assert all(c["result"] == "not_run" for c in manifest["cases"])
    assert all(c["metric_tags_are_not_automatic_denominators"] for c in manifest["cases"])
    for case in manifest["cases"]:
        if case["context_id"]:
            assert case["context_id"] in fixture["long_contexts"]

    defects = fixture["tables"]["缺陷"]["records"]
    get_ids = lambda predicate: sorted(r["业务ID"] for r in defects if predicate(r))
    assert len(defects) == 8
    assert sum(r["工时"] for r in defects) == 19
    assert get_ids(lambda r: r["优先级"] == "P0") == ["D001", "D005"]
    assert get_ids(lambda r: r["状态"] == "未解决" and r["负责人"] is None) == ["D005", "D008"]
    assert get_ids(lambda r: r["优先级"] == "P0" or r["状态"] == "已关闭") == ["D001", "D003", "D004", "D005"]
    assert get_ids(lambda r: r["工时"] == 0) == ["D003", "D006", "D008"]
    assert get_ids(lambda r: r["状态"] not in ("已关闭", "已取消")) == ["D001", "D002", "D005", "D007", "D008"]
    assert get_ids(lambda r: r["负责人"] not in ("U-Z", None)) == ["D002", "D003", "D004"]
    assert get_ids(lambda r: r["负责人"] in ("U-L", None)) == ["D002", "D004", "D005", "D008"]
    assert get_ids(lambda r: r["工时"] < 3 and r["状态"] not in ("已关闭", "已取消")) == ["D007", "D008"]
    assert Counter(r["优先级"] for r in defects) == {"P0": 2, "P1": 3, "P2": 2, "P3": 1}
    assert Counter(r["负责人"] for r in defects) == {"U-Z": 3, "U-L": 2, "U-W": 1, None: 2}
    assert Counter(r["需求"] for r in defects) == {"R001": 3, "R002": 3, "R003": 2}
    assert len([r for r in defects if r["创建时间"].startswith("2026-10")]) == 7
    assert len([r for r in defects if r["创建时间"].startswith("2026-10-17")]) == 2
    assert len([r for r in defects if "2026-10-12" <= r["创建时间"] < "2026-10-19"]) == 4
    assert [r["业务ID"] for r in sorted(defects, key=lambda r: (-datetime.fromisoformat(r["创建时间"]).timestamp(), r["业务ID"]))[:3]] == ["D008", "D007", "D005"]

    # Check fixture references independently of export authoring.
    reference_ids = {key: {r["业务ID"] for r in fixture["tables"][key]["records"]} for key in ("需求", "任务")}
    for row in defects:
        assert row["需求"] is None or row["需求"] in reference_ids["需求"]
        assert row["任务"] is None or row["任务"] in reference_ids["任务"]
    for doc in ROOT.glob("*.md"):
        text = doc.read_text()
        assert text.count("```") % 2 == 0, f"unclosed code fence: {doc.name}"
    main_doc = (ROOT / "01-评测体系与初次模型选型.md").read_text()
    for i in range(1, 19):
        assert f"M{i:02d}" in main_doc
    environment_doc = (ROOT / "02-测试环境与执行说明.md").read_text()
    assert len(re.findall(r"^\| S\d{2} \|", environment_doc, flags=re.MULTILINE)) == 30

    report_path = SUPPORT / "validation-report.json"
    report = json.loads(report_path.read_text())
    report["independent_csv_validation"] = True
    report["fixture_query_arithmetic_validation"] = True
    report["independent_reference_validation"] = True
    report["markdown_structure_validation"] = True
    report["csv_sha256"] = hashlib.sha256(payload).hexdigest()
    report["all_result_statuses"] = ["not_run"]
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"rows": 450, "scenarios": 30, "columns": 6, "independent_checks": "passed", "model_tests_executed": False}, ensure_ascii=False))


if __name__ == "__main__":
    main()
