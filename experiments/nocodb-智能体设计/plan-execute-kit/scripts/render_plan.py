"""Render the reviewed plan from validated JSON; never independent model prose."""
import argparse
import html
import json
from pathlib import Path

from contract import binding, load, validate_plan


def safe(value):
    # Plain Markdown text: no HTML, links, injected headings, or code fences.
    value = html.escape(str(value), quote=True).replace("\n", " ").replace("\r", " ")
    for char in "\\`*_{}[]()#+-.!|>~":
        value = value.replace(char, "\\" + char)
    return value


def render(plan):
    validate_plan(plan)
    b = binding(plan)
    lines = [f"# {safe(plan['title'])}", "",
             f"计划：{safe(b['plan_id'])} / 第 {b['revision']} 版", "",
             f"内容摘要：`{b['content_hash']}`", "", "## 目标", "", safe(plan["goal"]), ""]
    def section(title, values):
        lines.extend([f"## {title}", ""])
        lines.extend([f"- {safe(v)}" for v in values] or ["无"])
        lines.append("")
    section("操作范围", [f"环境：{plan['scope']['environment_ref']}",
                         f"目标：{', '.join(plan['scope']['target_refs'])}"] + plan["scope"]["allowed_changes"])
    section("保留要求", plan["scope"]["preserve"])
    section("假设", [a["statement"] for a in plan["assumptions"]])
    section("待解决问题", [("阻塞执行：" if q["blocks_execution"] else "非阻塞：") + q["question"]
                        for q in plan["open_questions"]])
    section("本版变化", plan["change_summary"])
    lines += ["## 执行步骤", ""]
    labels = {"none": "无额外确认建议", "plan": "需确认计划", "secondary": "需单独二次确认"}
    for step in plan["steps"]:
        lines += [f"### {safe(step['step_id'])}：{safe(step['title'])}", "",
                  safe(step["intent"]), "",
                  f"- 依赖：{safe(', '.join(step['depends_on']) or '无')}",
                  f"- 输入：{safe(', '.join(step['input_refs']) or '无')}",
                  f"- 目标：{safe(', '.join(step['target_refs']) or '无')}",
                  f"- 操作类别：{safe(step['effect'])}",
                  f"- 确认要求建议：{labels[step['confirmation']]}", ""]
        lines += ["预期改动（完整规格）：", ""]
        # Render structured specs as indented JSON, so embedded ``` cannot close a fence.
        lines += ["    " + line for line in json.dumps(step["spec"], ensure_ascii=False, indent=2).splitlines()]
        lines.append("")
        if step["selection"]:
            lines += ["影响范围：", ""]
            lines += ["    " + l for l in json.dumps(step["selection"], ensure_ascii=False, indent=2).splitlines()]
            lines.append("")
        for title, values in [("前置条件", step["preconditions"]), ("保留要求", step["preserve"]),
                              ("产出", [f"{o['ref_id']}：{o['description']}" for o in step["outputs"]]),
                              ("验收", [f"{c['check_id']}：{c['assertion']}；检查方法：{c['method']}"
                                        for c in step["acceptance"]])]:
            lines += [title + "：", ""] + (["- " + safe(v) for v in values] or ["无"]) + [""]
    section("整体验收", [f"{c['check_id']}：{c['assertion']}；检查方法：{c['method']}" for c in plan["acceptance"]])
    section("上下文依据", [f"{c['ref_id']}：{c['summary']}；来源：{c['locator']}；版本：{c['version']}；"
                           f"摘要：{c['content_hash'] or '未固定，执行前核实'}" for c in plan["context_refs"]])
    if plan["supersedes"]:
        section("替代版本", [json.dumps(plan["supersedes"], ensure_ascii=False)])
    lines += ["确认与执行状态由框架单独记录；本页为计划内容，不表示已经授权或执行。", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan", type=Path)
    p.add_argument("--output", required=True, type=Path)
    a = p.parse_args()
    text = render(load(a.plan))
    a.output.write_text(text, encoding="utf-8")
    print(a.output)
