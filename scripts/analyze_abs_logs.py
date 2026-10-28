#!/usr/bin/env python3
"""Recalculate three descriptive metrics from synthetic four-column ABS logs."""
import argparse
import csv
import hashlib
import html
import json
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

MONTHS = [f'2025-{m:02}' for m in range(7, 13)]
FAMILIES = ('读取', '数据写入', '结构配置')


def classify(event):
    category, action = event.split('.', 1)
    if category == 'data':
        return '读取' if action in ('listRecords', 'export') else '数据写入'
    if category in ('table', 'field', 'view'):
        return '结构配置'
    raise ValueError(f'Unknown category: {event}')


def analyze(path):
    with (path.parent / 'synthetic_users.csv').open(encoding='utf-8-sig', newline='') as handle:
        users = {u['user_id']: u for u in csv.DictReader(handle)}
    org_active = defaultdict(set)
    account_operations = Counter()
    apps = defaultdict(set)
    events = defaultdict(Counter)
    family_apps = defaultdict(lambda: defaultdict(set))
    event_counts = Counter()
    rows = 0
    with path.open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != ['调用用户', '时间戳', '归属应用', '事件']:
            raise ValueError('Unexpected log columns')
        for row in reader:
            ts = datetime.fromisoformat(row['时间戳'])
            if ts.utcoffset().total_seconds() != 8 * 3600:
                raise ValueError('Expected UTC+08:00')
            month = ts.strftime('%Y-%m')
            if month not in MONTHS:
                raise ValueError('Out-of-range timestamp')
            family = classify(row['事件'])
            app_id = row['归属应用']
            uid = row['调用用户']
            org_active[users[uid]['team']].add(uid)
            account_operations[uid] += 1
            if not app_id.startswith('SIM_') or not row['调用用户'].startswith('SIM_'):
                raise ValueError('This report is restricted to explicitly synthetic inputs')
            apps[month].add(app_id)
            apps['all'].add(app_id)
            for key in (month, 'all'):
                events[key][family] += 1
                family_apps[key][family].add(app_id)
            event_counts[row['事件']] += 1
            rows += 1
    monthly = [dict(month=m, active_apps=len(apps[m]), operations=sum(events[m].values())) for m in MONTHS]
    retention = []
    for prior, following in zip(MONTHS, MONTHS[1:]):
        denominator = len(apps[prior])
        numerator = len(apps[prior] & apps[following])
        assert numerator <= denominator
        retention.append(dict(cohort_month=prior, followup_month=following, denominator=denominator,
                              numerator=numerator, rate=numerator / denominator if denominator else None))
    behavior = {}
    for key in ['all'] + MONTHS:
        total = sum(events[key].values())
        behavior[key] = [dict(family=f, operations=events[key][f],
                              share=events[key][f] / total if total else 0,
                              apps=len(family_apps[key][f])) for f in FAMILIES]
        assert sum(v['operations'] for v in behavior[key]) == total
        assert all(v['apps'] <= len(apps[key]) for v in behavior[key])
    assert sum(m['operations'] for m in monthly) == rows
    registered = Counter(u['team'] for u in users.values())
    organizations = []
    total_active = sum(len(v) for v in org_active.values())
    for team in ['外卖', '履约', '搜推', '工程效能', '其他内部团队']:
        counts = sorted([account_operations[u] for u in org_active[team]], reverse=True)
        operations = sum(counts)
        organizations.append(dict(team=team, registered=registered[team], active=len(org_active[team]),
                                  active_ratio=len(org_active[team]) / registered[team] if registered[team] else None,
                                  active_share=len(org_active[team]) / total_active if total_active else 0,
                                  operations=operations, operation_share=operations / rows if rows else 0,
                                  top5_account_operation_share=sum(counts[:5]) / operations if operations else 0))
    assert sum(v['operations'] for v in organizations) == rows
    return dict(synthetic=True, organizations=organizations, registered_accounts=len(users), active_accounts=total_active,
                source_file=path.name, source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                period='2025-07-01T00:00:00+08:00 / 2026-01-01T00:00:00+08:00 (exclusive)',
                rows=rows, apps=len(apps['all']), monthly=monthly, retention=retention,
                behavior=behavior, events=dict(sorted(event_counts.items())))


def bars(labels, values, unit, percent=False):
    maximum = 100 if percent else max(values) or 1
    result = []
    for label, value in zip(labels, values):
        number = f'{value:.1f}%' if percent else f'{value:,}'
        result.append(f'<div class="barrow"><span>{html.escape(label)}</span><div class="track"><div class="fill" style="width:{value / maximum * 100:.4f}%"></div></div><b>{number}{"" if percent else unit}</b></div>')
    return ''.join(result)


def render(data):
    monthly, retention = data['monthly'], data['retention']
    month_bars = bars([m['month'][5:] + '月' for m in monthly], [m['active_apps'] for m in monthly], ' 个')
    retention_bars = bars([r['cohort_month'][5:] + '→' + r['followup_month'][5:] + '月' for r in retention],
                          [(r['rate'] or 0) * 100 for r in retention], '', True)
    retention_rows = ''.join(f'<tr><td>{r["cohort_month"]} → {r["followup_month"]}</td><td>{r["numerator"]} ÷ {r["denominator"]}</td><td>{r["rate"]:.1%}</td></tr>' if r['rate'] is not None else f'<tr><td>{r["cohort_month"]} → {r["followup_month"]}</td><td>0 ÷ 0</td><td>不适用</td></tr>' for r in retention)
    event_rows = ''.join(f'<tr><td><code>{html.escape(e)}</code></td><td>{classify(e)}</td><td>{n:,}</td></tr>' for e, n in data['events'].items())
    behavior_rows = ''.join(f'<tr><td>{v["family"]}</td><td>{v["operations"]:,}</td><td>{v["share"]:.1%}</td><td>{v["apps"]}</td></tr>' for v in data['behavior']['all'])
    first, last = monthly[0]['active_apps'], monthly[-1]['active_apps']
    template = '''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ABS 使用分析｜合成数据练习</title>
<style>
:root{color-scheme:light;--ink:#192d3b;--muted:#526574;--line:#dbe5eb;--accent:#176b68;--pale:#e9f2f1;--bg:#f3f6f8}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.7 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC",sans-serif}main{max-width:1000px;margin:auto;padding:36px 24px 64px}h1{font-size:30px;line-height:1.3;margin:12px 0}h2{font-size:23px;margin:0 0 8px}h3{font-size:17px;margin:20px 0 6px}p{margin:8px 0 14px}.eyebrow{font-size:13px;font-weight:650;letter-spacing:1px;color:var(--accent)}.notice{padding:14px 18px;background:#fff2d9;border-left:4px solid #a16a0b;border-radius:4px;margin:20px 0}.muted,footer{color:var(--muted)}.meta{display:flex;flex-wrap:wrap;gap:8px 24px;font-size:14px}.section{background:#fff;border:1px solid var(--line);border-radius:14px;padding:26px;margin-top:22px}.lead{font-size:18px}.formula{background:var(--pale);padding:12px 16px;border-radius:7px;font-weight:550}.chart{margin:22px 0}.barrow{display:grid;grid-template-columns:82px minmax(0,1fr) 84px;gap:12px;align-items:center;margin:14px 0;font-variant-numeric:tabular-nums}.barrow b{text-align:right;font-size:15px}.track{height:18px;background:#edf2f5;border-radius:4px;overflow:hidden}.fill{height:100%;background:var(--accent);border-radius:4px}.chartnote{font-size:13px;color:var(--muted)}details{border-top:1px solid var(--line);padding-top:13px;margin-top:18px}summary{cursor:pointer;font-weight:600;min-height:38px}dl{margin:12px 0}dt{font-weight:650;margin-top:15px}dd{margin:3px 0 12px;color:var(--muted)}table{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}th,td{padding:10px 8px;border-bottom:1px solid var(--line);text-align:right}th:first-child,td:first-child{text-align:left}caption{text-align:left;margin:12px 0 5px;font-weight:600}label{font-size:14px}select{font:inherit;padding:7px 10px;margin-left:8px;border:1px solid #aebfc9;border-radius:6px;background:#fff;color:var(--ink)}.answer{border-left:3px solid var(--accent);padding:2px 14px;margin:14px 0}.small{font-size:14px}.wrap{overflow-x:auto}code{overflow-wrap:anywhere;font-size:12px}.conclusion{padding:14px 0}footer{font-size:13px;margin-top:24px;overflow-wrap:anywhere}button{font:inherit;padding:7px 14px;background:white;border:1px solid #aebfc9;border-radius:6px;color:var(--ink);cursor:pointer}.topline{display:flex;justify-content:space-between;align-items:center;gap:12px}a{color:var(--accent)}:focus-visible{outline:3px solid #b37400;outline-offset:3px}
@media(max-width:600px){main{padding:22px 14px}h1{font-size:26px}.section{padding:20px 16px}.barrow{grid-template-columns:68px minmax(0,1fr) 70px;gap:8px}.barrow b{font-size:13px}.meta{gap:4px 14px}th,td{padding:9px 5px;font-size:12px}select{margin:6px 0;display:block}h2{font-size:21px}}
@media print{body{background:white}main{max-width:none;padding:0}.section{break-inside:avoid}button{display:none}details{display:block}details>*{display:block!important}.notice{background:#fff8e8}select{border:0}}
</style></head><body><main>
<div class="topline"><span class="eyebrow">ABS · 使用分析练习</span><button type="button" onclick="window.print()">打印 / 保存 PDF</button></div>
<h1>四个问题，看清平台怎样被使用</h1>
<p class="muted">2025 年 7—12 月 · Asia/Shanghai · 从四列操作日志直接计算</p>
<div class="notice"><strong>全部为模拟数据。</strong>用于分析与面试方法练习，不能作为 ABS 的真实历史或个人业绩。下方数字均由已生成日志计算，不是实际业务结论。</div>
<div class="meta"><span>成功操作 <strong>__ROWS__ 条</strong></span><span>半年涉及 <strong>__APPS__ 个应用</strong></span><span>仅使用：账号 / 时间 / 应用 / 事件</span></div>

<section class="section"><h2>01 · 每月有多少应用在用？</h2>
<p class="lead">月操作活跃应用数</p><div class="formula">当月有至少一条成功操作日志的应用，按应用 ID 去重。</div>
<div class="chart" role="img" aria-label="7月至12月每月操作活跃应用数量，具体数值逐行标注">__MONTH_BARS__</div>
<p>模拟结果：7 月为 <strong>__FIRST__</strong> 个，12 月为 <strong>__LAST__</strong> 个。说明两个月被日志观察到的应用规模不同。</p>
<p class="muted">不能据此判断：这些应用都在深度使用，或平台已经带来提效。月份之间也不一定是同一批应用。</p>
<details><summary>指标解释与面试追问</summary><dl>
<dt>什么操作算活跃？</dt><dd>本次纳入成功的查询、数据增删改及关联等操作，以及建表、字段和视图配置。调用一次就计入，包括空表查询和调试。它是宽口径操作活跃，不称为“有效业务活跃”。</dd>
<dt>一个应用被调用一万次，怎么算？</dt><dd>该月仍然只算一个应用。这个指标不被重复次数直接放大；但没有业务意义的操作也可能让应用进入活跃集合。</dd>
<dt>为什么包含查询和建表？</dt><dd>查询是平台数据服务的一种使用，建表反映搭建行为。为避免混淆，下一个指标将它们分开，不直接把任一类型等同于业务收益。</dd>
<dt>这里有分母吗？为什么不报活跃率？</dt><dd>本指标是数量，没有分母。第一版不使用累计创建应用数做活跃率分母，以免把试用、已结束任务和长期应用混在一起解释。</dd>
<dt>增长是不是说明产品更好了？</dt><dd>不能。新建应用、用户规模、任务周期和自动调用都可能改变数量；本次只描述变化，不给出因果结论。</dd>
</dl><p class="answer">可练习的表达：“我先按应用去重观察每月操作规模，再结合操作类型和持续使用情况解释，避免只报调用次数。”</p></details></section>

<section class="section"><h2>02 · 用户主要在做什么？</h2><p class="lead">把读取、写入与配置分开看</p>
<label for="period">统计时间 <select id="period"><option value="all">整个下半年</option>__OPTIONS__</select></label>
<div id="behavior-chart" class="chart" role="img" aria-label="三类操作次数占比"></div>
<div class="wrap"><table><caption id="behavior-caption">下半年操作构成</caption><thead><tr><th>操作类型</th><th>次数</th><th>次数占比</th><th>涉及应用数</th></tr></thead><tbody id="behavior-table">__BEHAVIOR_ROWS__</tbody></table></div>
<p class="small" id="behavior-note" aria-live="polite"></p>
<p class="muted">次数可以相加；涉及应用数不能相加，因为同一应用可以同时读、写和配置。查询多可能来自工作流轮询，不代表人工浏览多。</p>
<details><summary>指标解释与面试追问</summary><dl>
<dt>三类操作如何划分？</dt><dd>读取 = data.listRecords + data.export。数据写入 = 其他 data 事件，包括新增、更新、删除、批量操作、关联/取消关联、导入。结构配置 = table、field、view 三类的所有事件。</dd>
<dt>次数占比怎么算？</dt><dd>某类成功操作日志条数 ÷ 所选时间内全部成功操作日志条数。分子与分母来自同一时间范围。显示值四舍五入，三类占比相加可能有0.1个百分点的误差。</dd>
<dt>一条日志等于一条数据吗？</dt><dd>不等于。一次批量写入多条数据仍是一条操作日志；一次 listRecords 返回多条甚至零条记录，也是一条日志。本报告不以日志次数估算数据行数。</dd>
<dt>能分出人工和工作流吗？</dt><dd>不能。四列日志没有来源标识；账号也可能被工作流复用。日志量和账号活跃都不能直接当作人工使用时长或人数。</dd>
<dt>报错、重试和调试怎么处理？</dt><dd>本次生成规则是主日志只记成功操作，失败请求不在分母中。成功的调试、重复运行和重试仍包含在内，主日志无法可靠辨别，不凭空去重或剔除。因此也不能由本报告计算接口成功率。</dd>
<dt>写入一定比查询更有价值吗？</dt><dd>不能这样排序。数据服务可以主要被读取；调试也可以大量写入。这里只描述使用方式，业务价值需要任务和用户反馈支撑。</dd>
</dl><p class="answer">可练习的表达：“我把读取、数据写入和结构配置分开呈现，确认平台承载了哪些行为，但不把操作量直接解释为效率收益。”</p></details></section>

<section class="section"><h2>03 · 同一批应用有没有继续用？</h2><p class="lead">应用次月留存率</p>
<div class="formula">上月活跃且本月仍活跃的应用数 ÷ 上月活跃应用数。</div>
<div class="chart" role="img" aria-label="7月到8月等五组次月留存，横向比例尺为0到100%">__RETENTION_BARS__</div><p class="chartnote">百分比统一按 0—100% 比例尺展示；每行跟踪的是左侧月份的那一批应用。</p>
<div class="wrap"><table><caption>每个百分比都能追溯到分子和分母</caption><thead><tr><th>观察批次 → 次月</th><th>仍活跃 ÷ 原批次</th><th>留存率</th></tr></thead><tbody>__RETENTION_ROWS__</tbody></table></div>
<p>例如：7 月活跃的 <strong>__DEN__</strong> 个应用中，8 月仍活跃 <strong>__NUM__</strong> 个，留存率为 <strong>__RATE__</strong>。8 月新增的应用不参与这一批次计算。</p>
<p class="muted">留存反映同一批应用继续出现操作，不能单独代表满意度或业务价值。一次性测试任务完成后不再活跃，也可能是正常结束。</p>
<details><summary>指标解释与面试追问</summary><dl>
<dt>这里比较的是同一批应用吗？</dt><dd>每一期内部是同一批。7→8月固定以7月活跃应用为分母；8→9月则换成8月那一批。不同期的分母可能变化，不能把折线变化都归因于产品体验变化。</dd>
<dt>如果8月没用，9月又用了呢？</dt><dd>它不属于7→8月留存。要观察回流或7月批次在9月的使用，需要另设口径，不能补进次月留存。</dd>
<dt>为什么没有6→7月和12→次年1月？</dt><dd>没有6月和次年1月日志，缺少完整观察窗口。没有数据时留空，不当成0%。</dd>
<dt>怎样算好，怎样算差？</dt><dd>本次不设合格阈值。需要结合应用用途、任务周期和历史基线；不能把模拟留存当作内部产品的行业标准。</dd>
<dt>怎样验证下降原因？</dt><dd>先找上月活跃、本月未活跃的应用，再联系负责人确认任务结束、转移工具还是中途放弃。主日志只能帮助选样，不能直接确认原因。</dd>
</dl><p class="answer">可练习的表达：“留存只说明应用是否继续发生操作。我会结合任务周期解释；跨应用持续使用则需要另看账号或团队。”</p></details></section>

__ORGANIZATION_SECTION__
<section class="section"><h2>这版报告能说到哪里？</h2><p>可以说明：模拟数据中的操作规模、操作构成、应用跨月持续情况，以及操作账号的组织分布。</p><p>尚不能证明：实际用户满意度、任务是否成功、节省多少时间或研发成本，以及真实的投入产出。</p><p class="answer">本次练习的价值：把每个数字的来源、计算方法和解释边界讲清楚。</p>
<details><summary>数据来源、复算与全部事件</summary><p class="small">行为和留存直接读取 synthetic_operation_logs.csv，组织分析再关联 synthetic_users.csv。没有使用调用来源、场景、报错或 planned_active 等独立模拟标签，也没有读取生成器汇总结果。注册数1,200和半年活跃占比55%属于模拟条件，不作为产品效果结论。</p><p class="small">统计区间：[2025-07-01 00:00:00, 2026-01-01 00:00:00)，UTC+08:00。按自然月划分。无抽样、无去重日志、无噪声剔除，应用和账号分别按ID去重。应用在整个半年按ID去重为__APPS__个，不能将每月应用数相加替代。</p><p class="small">运行 scripts/analyze_abs_logs.py 可复算；同目录 analysis_metrics.json、analysis_monthly.csv 和 analysis_organizations.csv 保存统计。主日志来源 SHA256：<code>__HASH__</code></p><div class="wrap"><table><thead><tr><th>事件</th><th>分类</th><th>日志条数</th></tr></thead><tbody>__EVENT_ROWS__</tbody></table></div></details></section>
<footer>合成数据练习 · 固定随机种子生成，不代表真实 ABS 指标。页面不依赖联网资源，可离线打开。</footer>
</main><script id="metrics" type="application/json">__JSON__</script><script>
const data=JSON.parse(document.getElementById('metrics').textContent);
const select=document.getElementById('period');
function update(){const values=data.behavior[select.value];let bars='';let rows='';
 for(const v of values){const share=(v.share*100).toFixed(1);bars+=`<div class="barrow"><span>${v.family}</span><div class="track"><div class="fill" style="width:${share}%"></div></div><b>${share}%</b></div>`;rows+=`<tr><td>${v.family}</td><td>${v.operations.toLocaleString('zh-CN')}</td><td>${share}%</td><td>${v.apps}</td></tr>`;}
 document.getElementById('behavior-chart').innerHTML=bars;
 document.getElementById('behavior-table').innerHTML=rows;
 const label=select.value==='all'?'整个下半年':select.value;
 document.getElementById('behavior-caption').textContent=label+'操作构成';
 document.getElementById('behavior-note').textContent=label+'共 '+values.reduce((n,v)=>n+v.operations,0).toLocaleString('zh-CN')+' 条成功操作日志。';
}select.addEventListener('change',update);update();
</script></body></html>'''
    replacements = dict(ROWS=f'{data["rows"]:,}', APPS=str(data['apps']), MONTH_BARS=month_bars,
                        FIRST=str(first), LAST=str(last), OPTIONS=''.join(f'<option value="{m}">{m}</option>' for m in MONTHS),
                        BEHAVIOR_ROWS=behavior_rows, RETENTION_BARS=retention_bars, RETENTION_ROWS=retention_rows,
                        DEN=str(retention[0]['denominator']), NUM=str(retention[0]['numerator']),
                        RATE=f'{retention[0]["rate"]:.1%}' if retention[0]['rate'] is not None else '不适用',
                        HASH=data['source_sha256'], EVENT_ROWS=event_rows,
                        JSON=json.dumps(data, ensure_ascii=False).replace('<', '\\u003c'))
    orgs = data['organizations']
    org_rows = ''.join(f'<tr><td>{v["team"]}</td><td>{v["registered"]}</td><td>{v["active"]}</td><td>{v["active_ratio"]:.1%}</td><td>{v["active_share"]:.1%}</td><td>{v["operations"]:,}</td><td>{v["operation_share"]:.1%}</td></tr>' for v in orgs)
    top_rows = ''.join(f'<tr><td>{v["team"]}</td><td>{v["top5_account_operation_share"]:.1%}</td></tr>' for v in orgs)
    core = sum(v['active'] for v in orgs[:4]) / data['active_accounts']
    most_active = max(orgs, key=lambda v: v['active'])
    most_operations = max(orgs, key=lambda v: v['operations'])
    org_bars = bars([v['team'] for v in orgs], [v['active'] for v in orgs], ' 个')
    replacements['ORGANIZATION_SECTION'] = f'''<section class="section"><h2>04 · 哪些组织在使用？</h2>
<p class="lead">半年活跃操作账号分布</p><div class="formula">先将调用账号关联用户组织，再按组织去重统计半年内出现过成功操作的账号。</div>
<div class="chart" role="img" aria-label="各组织半年活跃操作账号数">{org_bars}</div>
<div class="wrap"><table><caption>组织规模、采用与调用量要分开看</caption><thead><tr><th>组织</th><th>注册账号</th><th>活跃账号</th><th>组内活跃占比</th><th>活跃账号构成</th><th>操作次数</th><th>操作量构成</th></tr></thead><tbody>{org_rows}</tbody></table></div>
<p>四个核心组占全部活跃账号的 <strong>{core:.1%}</strong>。活跃账号最多的是<strong>{most_active['team']}</strong>；操作次数最多的是<strong>{most_operations['team']}</strong>。人数和调用量应分别评价。</p>
<h3>从分布中可以发现什么？</h3><dl>
<dt>① 使用集中：推广是否只覆盖少数组织？</dt><dd>可以确认分布集中，但不能认定推广失败。要核查其他组是否属于目标用户、注册多久，以及有无对应任务。模拟器本就对四组设置了较高权重，这种集中是生成设定的结果，不是现实发现。</dd>
<dt>② 组内占比不同：是需求差异，还是使用门槛？</dt><dd>注册人数大的组织，活跃人数多也可能只是规模效应。组内活跃占比帮助比较，但晚注册者观察时间短；不同岗位和任务周期也不同，不能据此直接排名产品满意度。</dd>
<dt>③ 调用集中：是自动化价值，还是少数账号反复运行？</dt><dd>对比活跃账号构成与操作量构成，再检查高频账号。不能把操作量大直接称为团队参与更广或人均提效更高。</dd></dl>
<details><summary>指标口径、集中度与面试追问</summary><dl>
<dt>组内活跃占比怎么算？</dt><dd>本组半年内出现成功操作的不同账号数 ÷ 本组年底注册账号数。不是月活率，也不是整个部门员工的覆盖率，因为没有未注册员工信息。</dd>
<dt>活跃账号构成和操作量构成怎么算？</dt><dd>分别为本组活跃账号数 ÷ 全部活跃账号数、本组操作次数 ÷ 全部操作次数。一个是账号分布，一个是请求量分布，分母不同。</dd>
<dt>能判断实际操作人的组织吗？</dt><dd>本次按调用账号在用户维表中的单一组织归属统计，不按应用所属组归属。账号可能被跨团队工作流复用，无法直接认定真实操作人或业务受益团队。组织未模拟历史变更；真实数据若有调岗，需要按事件发生时的组织关联。</dd>
<dt>少数账号是否主导调用？</dt><dd>下面展示每组调用量最高的5个账号贡献的操作量 ÷ 本组全部操作量。集中可以提示核查对象，不能直接判定工作流或异常。</dd></dl>
<div class="wrap"><table><thead><tr><th>组织</th><th>Top 5 账号操作占比</th></tr></thead><tbody>{top_rows}</tbody></table></div>
<p class="answer">可练习的表达：“使用集中在几个组织。我同时看注册基数、活跃账号和调用量，区分采用范围与调用强度，再通过访谈判断差异原因。”</p>
</details></section>'''
    for key, value in replacements.items():
        template = template.replace('__' + key + '__', value)
    return template


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=Path('experiments/abs-log-simulation-2025-h2/synthetic_operation_logs.csv'))
    parser.add_argument('--output', type=Path, default=Path('experiments/abs-log-simulation-2025-h2/analysis'))
    args = parser.parse_args()
    data = analyze(args.input)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'analysis_metrics.json').write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    (args.output / 'abs-analysis.html').write_text(render(data), encoding='utf-8')
    with (args.output / 'analysis_organizations.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(data['organizations'][0]))
        writer.writeheader()
        writer.writerows(data['organizations'])
    with (args.output / 'analysis_monthly.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=['month', 'active_apps', 'operations'])
        writer.writeheader()
        writer.writerows(data['monthly'])
    print(json.dumps(dict(rows=data['rows'], apps=data['apps'], organizations=data['organizations'],
                         report=str(args.output / 'abs-analysis.html')), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
