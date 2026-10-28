#!/usr/bin/env python3
"""Select the widest-coverage title per year/series and build CSV + HTML charts."""

from __future__ import annotations

import argparse
import csv
import html
import json
import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Iterable


CATEGORY_ORDER = (
    "原煤产量",
    "洗煤总产量",
    "回采工作面月均单产",
    "掘进工作面月均单进",
)
CATEGORY_UNITS = {
    "原煤产量": "万吨",
    "洗煤总产量": "万吨",
    "回采工作面月均单产": "吨",
    "掘进工作面月均单进": "米",
}
METADATA_COLUMNS = [
    "分类", "年份", "覆盖起始月", "覆盖结束月", "覆盖月份数", "原标题",
    "文章ID", "发布日期", "原文链接", "数据月份", "原表序号",
]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, object]], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def parse_coverage(title: str) -> tuple[int, int]:
    normalized = title.replace("－", "-").replace("—", "-").replace("–", "-")
    ranged = re.search(r"(\d{1,2})\s*(?:-|至|到|~)\s*(\d{1,2})月", normalized)
    if ranged:
        start, end = int(ranged.group(1)), int(ranged.group(2))
    else:
        after_year = re.sub(r"^.*?年", "", normalized, count=1)
        single = re.search(r"(\d{1,2})月", after_year)
        if not single:
            raise ValueError(f"无法从标题识别覆盖月份: {title}")
        start = end = int(single.group(1))
    if not 1 <= start <= end <= 12:
        raise ValueError(f"标题月份范围无效: {title}")
    return start, end


def article_id_sort_value(article_id: str) -> tuple[int, str]:
    return (int(article_id), article_id) if article_id.isdigit() else (-1, article_id)


def select_widest_titles(articles: Iterable[dict[str, str]]) -> list[dict[str, object]]:
    selected: dict[tuple[int, str], tuple[tuple[object, ...], dict[str, object]]] = {}
    for article in articles:
        category = article["series"]
        if category not in CATEGORY_ORDER:
            continue
        year = int(article["title_year"])
        start, end = parse_coverage(article["title"])
        enriched: dict[str, object] = {
            **article,
            "coverage_start_month": start,
            "coverage_end_month": end,
            "coverage_months": end - start + 1,
        }
        # Coverage always wins. Status only breaks same-coverage ties, followed
        # by publication date and article ID for deterministic duplicate choice.
        score: tuple[object, ...] = (
            end - start + 1,
            end,
            article.get("status") == "ok",
            article.get("published_date", ""),
            article_id_sort_value(article["article_id"]),
        )
        key = (year, category)
        if key not in selected or score > selected[key][0]:
            selected[key] = (score, enriched)
    order = {category: index for index, category in enumerate(CATEGORY_ORDER)}
    return sorted(
        (item[1] for item in selected.values()),
        key=lambda row: (int(row["title_year"]), order[str(row["series"])]),
    )


def group_table_cells(cells: Iterable[dict[str, str]]) -> dict[tuple[str, int], list[dict[str, str]]]:
    grouped: dict[tuple[str, int], list[dict[str, str]]] = defaultdict(list)
    for cell in cells:
        grouped[(cell["article_id"], int(cell["table_index"]))].append(cell)
    return grouped


def rows_from_cells(cells: Iterable[dict[str, str]]) -> list[list[str]]:
    rows: dict[int, list[tuple[int, str]]] = defaultdict(list)
    for cell in cells:
        rows[int(cell["source_row"])].append((int(cell["source_column"]), cell["value"]))
    return [
        [value for _, value in sorted(row)]
        for _, row in sorted(rows.items())
    ]


def is_number(value: str) -> bool:
    return bool(re.fullmatch(r"[-+]?\d+(?:\.\d+)?%?", value.replace(",", "").strip()))


def table_score(cells: list[dict[str, str]]) -> tuple[int, int, int]:
    rows = rows_from_cells(cells)
    multi_column_rows = sum(len(row) >= 3 for row in rows)
    numeric_cells = sum(is_number(value) for row in rows for value in row)
    return multi_column_rows, numeric_cells, len(rows)


def choose_data_table(
    article_id: str,
    grouped_cells: dict[tuple[str, int], list[dict[str, str]]],
) -> tuple[int, list[list[str]]]:
    candidates = [
        (table_score(cells), table_index, rows_from_cells(cells))
        for (candidate_id, table_index), cells in grouped_cells.items()
        if candidate_id == article_id
    ]
    if not candidates:
        raise ValueError(f"文章 {article_id} 没有可解析表格")
    _, table_index, rows = max(candidates)
    return table_index, rows


def unique_headers(headers: list[str]) -> list[str]:
    result: list[str] = []
    counts: dict[str, int] = defaultdict(int)
    for index, header in enumerate(headers):
        base = header.strip() or ("月份" if index == 0 else f"未命名列{index + 1}")
        counts[base] += 1
        result.append(base if counts[base] == 1 else f"{base}_{counts[base]}")
    return result


def parse_data_rows(rows: list[list[str]]) -> tuple[list[str], list[dict[str, str]]]:
    first_data = next(
        (index for index, row in enumerate(rows) if row and re.fullmatch(r"\d{1,2}月", row[0].strip())),
        None,
    )
    if first_data is None or first_data == 0:
        raise ValueError("无法识别月份数据行或表头")
    headers = unique_headers(rows[first_data - 1])
    parsed: list[dict[str, str]] = []
    for row in rows[first_data:]:
        if not row or not re.fullmatch(r"\d{1,2}月", row[0].strip()):
            continue
        padded = row + [""] * (len(headers) - len(row))
        parsed.append(dict(zip(headers, padded[: len(headers)])))
    if not parsed:
        raise ValueError("表格中没有可用月份数据")
    return headers, parsed


def to_number(value: object) -> float | None:
    text = str(value or "").replace(",", "").replace("%", "").strip()
    try:
        return float(text)
    except ValueError:
        return None


def build_outputs(
    selected: list[dict[str, object]],
    grouped_cells: dict[tuple[str, int], list[dict[str, str]]],
) -> tuple[list[dict[str, object]], list[dict[str, object]], list[str]]:
    title_rows: list[dict[str, object]] = []
    data_rows: list[dict[str, object]] = []
    source_columns: list[str] = []
    for article in selected:
        article_id = str(article["article_id"])
        table_index, table_rows = choose_data_table(article_id, grouped_cells)
        headers, parsed_rows = parse_data_rows(table_rows)
        for header in headers:
            if header != "月份" and header not in source_columns:
                source_columns.append(header)
        title_rows.append({
            "分类": article["series"],
            "年份": article["title_year"],
            "覆盖起始月": article["coverage_start_month"],
            "覆盖结束月": article["coverage_end_month"],
            "覆盖月份数": article["coverage_months"],
            "原标题": article["title"],
            "文章ID": article_id,
            "发布日期": article["published_date"],
            "原文链接": article["url"],
            "原表序号": table_index,
        })
        for parsed in parsed_rows:
            data_rows.append({
                "分类": article["series"],
                "年份": article["title_year"],
                "覆盖起始月": article["coverage_start_month"],
                "覆盖结束月": article["coverage_end_month"],
                "覆盖月份数": article["coverage_months"],
                "原标题": article["title"],  # intentionally untouched
                "文章ID": article_id,
                "发布日期": article["published_date"],
                "原文链接": article["url"],
                "数据月份": parsed.get("月份", ""),
                "原表序号": table_index,
                **{column: parsed.get(column, "") for column in source_columns},
                **{column: value for column, value in parsed.items() if column != "月份"},
            })
    return title_rows, data_rows, source_columns


def svg_line_chart(points: list[tuple[str, float, str]], unit: str) -> str:
    width, height = 920, 330
    left, right, top, bottom = 76, 28, 28, 62
    plot_w, plot_h = width - left - right, height - top - bottom
    values = [value for _, value, _ in points]
    maximum = max(values) if values else 1
    maximum = maximum * 1.1 if maximum > 0 else 1
    coords = []
    for index, (label, value, coverage) in enumerate(points):
        x = left + (plot_w * index / max(1, len(points) - 1))
        y = top + plot_h - (value / maximum * plot_h)
        coords.append((x, y, label, value, coverage))
    grid = []
    for tick in range(5):
        y = top + plot_h * tick / 4
        value = maximum * (1 - tick / 4)
        grid.append(
            f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" class="grid"/>'
            f'<text x="{left-10}" y="{y+4:.1f}" text-anchor="end" class="axis">{value:,.0f}</text>'
        )
    polyline = " ".join(f"{x:.1f},{y:.1f}" for x, y, *_ in coords)
    marks = []
    for x, y, label, value, coverage in coords:
        marks.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" class="point"><title>{label}年：{value:g} {unit}（{coverage}）</title></circle>'
            f'<text x="{x:.1f}" y="{height-32}" text-anchor="middle" class="axis">{label}</text>'
            f'<text x="{x:.1f}" y="{height-15}" text-anchor="middle" class="coverage">{html.escape(coverage)}</text>'
        )
    return (
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="年度末期指标折线图">'
        + "".join(grid)
        + f'<polyline points="{polyline}" class="line"/>'
        + "".join(marks)
        + f'<text x="18" y="18" class="unit">单位：{html.escape(unit)}</text></svg>'
    )


def svg_bar_chart(points: list[tuple[str, float]]) -> str:
    width, height = 920, 290
    left, right, top, bottom = 62, 28, 25, 48
    plot_w, plot_h = width - left - right, height - top - bottom
    values = [value for _, value in points] or [0]
    low, high = min(0.0, min(values)), max(0.0, max(values))
    span = high - low or 1.0
    zero_y = top + high / span * plot_h
    slot = plot_w / max(1, len(points))
    bars = [f'<line x1="{left}" y1="{zero_y:.1f}" x2="{width-right}" y2="{zero_y:.1f}" class="zero"/>']
    for index, (label, value) in enumerate(points):
        x = left + slot * index + slot * 0.18
        bar_w = slot * 0.64
        value_y = top + (high - value) / span * plot_h
        y = min(value_y, zero_y)
        bar_h = max(1.0, abs(value_y - zero_y))
        klass = "bar positive" if value >= 0 else "bar negative"
        bars.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{bar_h:.1f}" class="{klass}">'
            f'<title>{label}年：{value:g}%</title></rect>'
            f'<text x="{x+bar_w/2:.1f}" y="{height-20}" text-anchor="middle" class="axis">{label}</text>'
        )
    return f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="增长率柱状图">{"".join(bars)}</svg>'


def render_html(title_rows: list[dict[str, object]], data_rows: list[dict[str, object]]) -> str:
    final_by_key: dict[tuple[str, int], dict[str, object]] = {}
    for row in data_rows:
        key = (str(row["分类"]), int(row["年份"]))
        month = int(str(row["数据月份"]).removesuffix("月"))
        if key not in final_by_key or month > int(str(final_by_key[key]["数据月份"]).removesuffix("月")):
            final_by_key[key] = row

    sections = []
    for category in CATEGORY_ORDER:
        rows = [
            final_by_key[(category, year)]
            for year in sorted(year for cat, year in final_by_key if cat == category)
        ]
        main_column = "原煤产量" if category == "原煤产量" else "当月止累计"
        main_points = []
        growth_points = []
        table_rows = []
        for row in rows:
            main_value = to_number(row.get(main_column))
            growth = to_number(row.get("增长率%"))
            coverage = f'1-{row["覆盖结束月"]}月' if int(row["覆盖起始月"]) == 1 else f'{row["覆盖起始月"]}-{row["覆盖结束月"]}月'
            if main_value is not None:
                main_points.append((str(row["年份"]), main_value, coverage))
            if growth is not None:
                growth_points.append((str(row["年份"]), growth))
            table_rows.append(
                "<tr>"
                f'<td>{row["年份"]}</td><td>{html.escape(coverage)}</td>'
                f'<td>{html.escape(str(row.get(main_column, "")))}</td>'
                f'<td>{html.escape(str(row.get("同比增加", "")))}</td>'
                f'<td>{html.escape(str(row.get("增长率%", "")))}</td>'
                f'<td><a href="{html.escape(str(row["原文链接"]), quote=True)}">查看原文</a></td>'
                "</tr>"
            )
        sections.append(f"""
        <section>
          <h2>{html.escape(category)}</h2>
          <p class="note">主指标采用原表“{html.escape(main_column)}”列；点位下方标注该年所选标题的覆盖月份。</p>
          <div class="chart-card"><h3>各年最大覆盖期末值</h3>{svg_line_chart(main_points, CATEGORY_UNITS[category])}</div>
          <div class="chart-card"><h3>各年最大覆盖期增长率</h3>{svg_bar_chart(growth_points)}</div>
          <div class="table-wrap"><table><thead><tr><th>年份</th><th>覆盖期</th><th>{html.escape(main_column)}</th><th>同比增加</th><th>增长率%</th><th>来源</th></tr></thead><tbody>{''.join(table_rows)}</tbody></table></div>
        </section>
        """)

    selection_rows = "".join(
        "<tr>"
        f'<td>{row["分类"]}</td><td>{row["年份"]}</td>'
        f'<td>{row["覆盖起始月"]}-{row["覆盖结束月"]}月</td>'
        f'<td>{html.escape(str(row["原标题"]))}</td>'
        f'<td>{row["文章ID"]}</td></tr>'
        for row in title_rows
    )
    payload = html.escape(json.dumps({"selected_titles": len(title_rows), "data_rows": len(data_rows)}, ensure_ascii=False))
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>中国煤炭工业协会四类统计数据分析</title>
<style>
:root{{--ink:#172033;--muted:#667085;--line:#d9e0ea;--green:#187c65;--blue:#2f6fed;--red:#c94b4b;--paper:#fff;--bg:#f3f6f8}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}}
main{{max-width:1180px;margin:auto;padding:40px 24px 80px}} h1{{font-size:32px;margin:0 0 12px}} h2{{margin-top:52px;font-size:25px}} h3{{font-size:16px;margin:0 0 8px}} p{{line-height:1.7}} .lede,.note{{color:var(--muted)}}
.cards{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:24px 0}} .card,.chart-card,.table-wrap{{background:var(--paper);border:1px solid var(--line);border-radius:14px;box-shadow:0 4px 16px rgba(16,24,40,.04)}} .card{{padding:20px}} .card b{{display:block;font-size:28px;color:var(--green)}}
.chart-card{{padding:18px;margin:14px 0}} svg{{display:block;width:100%;height:auto}} .grid{{stroke:#e8edf3;stroke-width:1}} .zero{{stroke:#98a2b3;stroke-width:1.4}} .line{{fill:none;stroke:var(--blue);stroke-width:3}} .point{{fill:var(--paper);stroke:var(--blue);stroke-width:3}} .axis{{fill:#596579;font-size:11px}} .coverage{{fill:#8993a4;font-size:9px}} .unit{{fill:#667085;font-size:11px}} .bar{{rx:3}} .positive{{fill:#55a98f}} .negative{{fill:var(--red)}}
.table-wrap{{overflow:auto;margin-top:16px}} table{{border-collapse:collapse;width:100%;font-size:13px}} th,td{{padding:10px 12px;border-bottom:1px solid #edf0f4;text-align:left;white-space:nowrap}} th{{background:#f8fafb;position:sticky;top:0}} td:nth-child(4){{white-space:normal;min-width:320px}} a{{color:var(--blue)}} .warning{{border-left:4px solid #e5a52f;background:#fff8e8;padding:12px 16px;border-radius:8px}}
@media(max-width:760px){{.cards{{grid-template-columns:1fr}} main{{padding:24px 14px}} h1{{font-size:25px}}}}
</style></head><body><main data-summary="{payload}">
<h1>中国煤炭工业协会四类统计数据分析</h1>
<p class="lede">按“自然年 × 分类”选择标题中覆盖月份最广的一篇，原标题保持不变。数据来自所选文章的真实内层统计表。</p>
<div class="cards"><div class="card"><span>保留标题</span><b>{len(title_rows)}</b></div><div class="card"><span>提取数据行</span><b>{len(data_rows)}</b></div><div class="card"><span>分类数量</span><b>{len(CATEGORY_ORDER)}</b></div></div>
<p class="warning">注意：不同年份最大可用覆盖期并不完全一致，尤其 2025 年目前仅覆盖 1–2 月。折线位置可用于查看已发布期末值，但不应直接解释为完整年度之间的同比比较。</p>
<p><a href="coalchina_selected_data.csv">下载完整数据 CSV</a> · <a href="selected_titles.csv">下载保留标题清单</a></p>
{''.join(sections)}
<section><h2>保留标题清单</h2><div class="table-wrap"><table><thead><tr><th>分类</th><th>年份</th><th>覆盖期</th><th>原标题</th><th>文章ID</th></tr></thead><tbody>{selection_rows}</tbody></table></div></section>
</main></body></html>"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=Path("data/output"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/analysis"))
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    articles = read_csv(args.input_dir / "articles.csv")
    cells = read_csv(args.input_dir / "table_cells.csv")
    selected = select_widest_titles(articles)
    title_rows, data_rows, source_columns = build_outputs(selected, group_table_cells(cells))

    title_columns = [
        "分类", "年份", "覆盖起始月", "覆盖结束月", "覆盖月份数", "原标题",
        "文章ID", "发布日期", "原文链接", "原表序号",
    ]
    write_csv(args.output_dir / "selected_titles.csv", title_rows, title_columns)
    write_csv(
        args.output_dir / "coalchina_selected_data.csv",
        data_rows,
        METADATA_COLUMNS + source_columns,
    )
    (args.output_dir / "analysis_charts.html").write_text(
        render_html(title_rows, data_rows), encoding="utf-8"
    )
    summary = {
        "selected_titles": len(title_rows),
        "data_rows": len(data_rows),
        "categories": list(CATEGORY_ORDER),
        "years": sorted({int(row["年份"]) for row in title_rows}),
        "source_columns": source_columns,
    }
    (args.output_dir / "analysis_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

