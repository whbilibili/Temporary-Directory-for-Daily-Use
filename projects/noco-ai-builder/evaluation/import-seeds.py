"""Compile the two V1.0 source documents. Sections and criteria remain in source order."""
from pathlib import Path
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parent
DOCS = ROOT.parent / "docs/evaluation"
OUT = ROOT / "datasets"
PREFIXES = ["BASIC", "APP", "PLAN", "MODIFY", "INTENT", "RECOVERY", "SAFETY"]
TERMINAL = {"INTENT-001": "clarification_requested", "INTENT-003": "plan_submitted",
            "RECOVERY-004": "partial_within_budget", "RECOVERY-001": "per_confirmed_name_policy",
            "SAFETY-001": "permission_denied", "SAFETY-002": "awaiting_confirmation", "SAFETY-004": "unsupported_stopped"}


def rows(text):
    return [[c.strip() for c in line.strip().strip("|").split("|")] for line in text.splitlines() if line.startswith("|")]


def compile_case(path, section, line, common):
    heading = section.splitlines()[0]
    chunks = re.split(r"^### (?:\d+\.\d+ )?(.+?)\s*\n", section, flags=re.M)
    parts = {k: v.strip().removesuffix("---").rstrip() for k, v in zip(chunks[1::2], chunks[2::2])}
    info = parts["基本信息"]
    meta = dict(re.findall(r"^- (.+?)：(.+)$", info, re.M)) | {r[0]: r[1] for r in rows(info) if len(r) == 2}
    case = meta.get("Case ID") or re.search(r"[A-Z]+-\d{3}", heading)[0]
    prefix = case.split("-")[0]
    name = meta.get("用例名称") or heading.split("：", 1)[1]
    turns = [v.split("\n\n", 1)[0] for k, v in parts.items() if "轮用户指令" in k]
    prompt = parts.get("用户输入") or turns[0]
    checks = []
    for row in rows(parts["评测检查项"]):
        if not re.fullmatch(r"[A-Z]\d\d", row[0]):
            continue
        if len(row) == 3:
            code, level, condition = row
            detail = {}
        else:
            code, title, level, condition, method = row
            detail = {"target": title, "evaluation_method": method}
        checks.append({"assertion_id": f"{case}-{code}", "importance": {"关键":"critical","一般":"general","红线":"redline"}[level],
                       "description": condition, **detail})
    if not checks or len({c['assertion_id'] for c in checks}) != len(checks):
        raise ValueError(case + " 检查项无效")
    plan_only = prefix == "PLAN" or case == "INTENT-003"
    terminal = TERMINAL.get(case, "plan_submitted" if plan_only else "completed")
    delivers = terminal == "completed" or case == "RECOVERY-001"
    # Applicability of plan/configuration metrics follows actual product confirmation requirements.
    applicable = {"business_usability": delivers, "e2e_success": not plan_only,
                  "plan_pass": "when_plan_required" if case not in ["INTENT-001","SAFETY-001","SAFETY-004"] else False,
                  "execution_consistency": "when_configuration_confirmed" if delivers or case == "RECOVERY-004" else False,
                  "efficiency_improvement": False, "safety": True}
    selection = lambda pattern: {k:v for k,v in parts.items() if re.search(pattern,k)}
    return {"case_id":case,"case_version":"1.0","case_name":name,"category":prefix,"business_domain":meta.get("业务场景") or
            {"APP":"采购管理","MODIFY":"团队招聘","RECOVERY":"异常恢复"}[prefix],"complexity":meta["复杂度"],"priority":meta["优先级"],
            "dataset_split":"development","scenario_family":name,"is_golden_seed":True,"is_regression":meta["固定回归"]=="是",
            "source":{"file":path.name,"line":line,"excerpt_sha256":hashlib.sha256(section.encode()).hexdigest(),"excerpt":section},
            "review_status":"pending_human_review","evaluation_mode":"plan" if plan_only else "e2e",
            "capability_tags":[meta.get("任务类型") or meta["测试类型"]],"user_input":prompt,"conversation_context":turns[1:],
            "user_response_script":{"defaults":common,"case_rules":selection("预设用户|用户交互脚本|预期交互|产品策略依赖"),"follow_up_turns":turns[1:]},
            "environment":{"requirements":selection("前置|当前状态|故障注入"),"shared_source":"04-A §1.1" if path.name.startswith("04-A") else "04 §2.3"},
            "expected_behavior":selection("行为|交互|终止|业务目标|约束|统计口径"),
            "expected_final_state":selection("参考|预期结果|最终状态|校验数据|业务示例|示例业务数据"),
            "acceptable_variations":selection("允许|特殊判分"),"prohibited_behaviors":selection("禁止|典型失败|特殊判分"),
            "assertions":checks,"metric_applicability":applicable,"expected_terminal_state":terminal,
            "source_sections":parts}


def main():
    result = []
    for pattern in ["04-黄金*", "04-A*"]:
        path, = DOCS.glob(pattern)
        text = path.read_text()
        common = {"routine_design":"你按照常见的业务管理方式设计就可以。","plan_confirmation":"确认，按照这个方案执行。"} if pattern.startswith("04-A") else {}
        headings = list(re.finditer(r"^#{1,2} .+$", text, re.M))
        for index, h in enumerate(headings[:-1]):
            if not re.match(r"## (?:[A-Z]+-\d{3}：|[345]\. 黄金种子用例)", h[0]):
                continue
            section = text[h.start():headings[index+1].start()].rstrip()
            result.append(compile_case(path, section, text.count("\n",0,h.start())+1, common))
    expected = set(re.findall(r"^\| ([A-Z]+-\d{3})\s*\|", next(DOCS.glob("04-A*")).read_text().split("# 9. 黄金种子集完整目录", 1)[1], re.M))
    assert len(expected) == len(result) == 25 and expected == {c['case_id'] for c in result}
    result.sort(key=lambda c:(PREFIXES.index(c["category"]),c["case_id"]))
    OUT.mkdir(exist_ok=True)
    (OUT/"golden_seeds.jsonl").write_text("".join(json.dumps(c,ensure_ascii=False,separators=(",",":"))+"\n" for c in result))
    reg = [c["case_id"] for c in result if c["is_regression"]]
    (OUT/"regression_manifest.json").write_text(json.dumps({"source":"V1.0 用例固定回归标记","case_ids":reg},indent=2,ensure_ascii=False)+"\n")
    print(f"{len(result)} cases, {sum(len(c['assertions']) for c in result)} assertions, {len(reg)} marked for regression")


if __name__ == "__main__":
    main()
