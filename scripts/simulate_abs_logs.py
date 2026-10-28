#!/usr/bin/env python3
"""Synthetic ABS event simulator. No output represents observed ABS history."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

START = datetime(2025, 7, 1, tzinfo=ZoneInfo('Asia/Shanghai'))
END = datetime(2026, 1, 1, tzinfo=ZoneInfo('Asia/Shanghai'))
TEAMS = ['外卖', '履约', '搜推', '工程效能', '其他内部团队']
MONTHS = [f'2025-{m:02d}' for m in range(7, 13)]
WARNING = 'SYNTHETIC ONLY / 全部为合成数据，不是 ABS 实际历史或业绩证明'


def write_csv(path, fields, rows):
    with path.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def simulate(seed, target, user_count, active_ratio, app_count, core_share):
    rng = random.Random(seed)
    active_count = round(user_count * active_ratio)
    # The first four groups together receive 85% of active accounts by default.
    weights = [core_share * w for w in [.32, .26, .23, .19]] + [1 - core_share]
    users = []
    for i in range(user_count):
        registered = START - timedelta(days=rng.randint(1, 365)) if rng.random() < .8 else START + timedelta(days=rng.randint(0, 140))
        users.append(dict(user_id=f'SIM_U_{i+1:04d}', team=rng.choices(TEAMS, weights)[0],
                          registered_at=registered.isoformat(), planned_active=False))
    # Weight active selection independently of registry team proportions.
    remaining = users[:]
    active = []
    for _ in range(active_count):
        user = rng.choices(remaining, [weights[TEAMS.index(u['team'])] for u in remaining])[0]
        remaining.remove(user)
        user['planned_active'] = True
        active.append(user)
    by_team = {t: [u for u in active if u['team'] == t] for t in TEAMS}
    apps = []
    for i in range(app_count):
        team = TEAMS[i] if i < 5 else rng.choices(TEAMS, weights)[0]
        mode = 'long_term' if i < 5 else rng.choices(['long_term', 'task', 'trial'], [.5, .32, .18])[0]
        begin = 0 if i < 5 else rng.randint(0, 160)
        finish = 183 if mode == 'long_term' else min(183, begin + rng.randint(7, 45) if mode == 'task' else begin + rng.randint(1, 10))
        eligible = [u for u in by_team[team] if datetime.fromisoformat(u['registered_at']) < START + timedelta(days=begin + 1)]
        if not eligible:
            eligible = [u for u in active if datetime.fromisoformat(u['registered_at']) < START]
        owner = rng.choice(eligible)
        apps.append(dict(app_id=f'SIM_APP_{i+1:04d}', team=team,
                         purpose=rng.choice(['测试用例管理', '测试数据管理', '测试结果沉淀', '设备管理', '需求排期管理']),
                         lifecycle=mode, start_day=begin, last_eligible_day=finish,
                         created_at=(START + timedelta(days=begin, hours=8)).isoformat(),
                         owner=owner['user_id'], workflow_enabled=mode != 'trial' and rng.random() < .48,
                         intensity=round(rng.lognormvariate(0, .95), 4)))
    user_map = {u['user_id']: u for u in users}
    plans = []
    # Tuples: time, application index, user, source, scenario, session, count.
    def plan(time, ai, uid, source, scenario, count):
        if scenario != 'bootstrap':
            time = max(time, datetime.fromisoformat(apps[ai]['created_at']) + timedelta(minutes=1))
        plans.append((time, ai, uid, source, scenario, f'SIM_SESSION_{len(plans)+1:07d}', count))
    for ai, app in enumerate(apps):
        plan(datetime.fromisoformat(app['created_at']), ai, app['owner'], 'platform', 'bootstrap', 8)
    # Guarantee the requested six-month union of active accounts, not monthly MAU.
    for user in active:
        ai = next(i for i, a in enumerate(apps[:5]) if a['team'] == user['team'])
        first_day = max(0, (datetime.fromisoformat(user['registered_at']) - START).days + 1)
        time = START + timedelta(days=rng.randint(first_day, 181), hours=10, minutes=rng.randint(0, 59))
        plan(time, ai, user['user_id'], 'platform', 'onboarding', rng.randint(3, 10))
    # Recurring workflows share credentials with their human owners; source is hidden.
    for ai, app in enumerate(apps):
        roster = by_team[app['team']]
        for day in range(app['start_day'], app['last_eligible_day'] + 1):
            base = START + timedelta(days=day)
            eligible = [u for u in roster if datetime.fromisoformat(u['registered_at']) < base]
            if not eligible:
                eligible = [user_map[app['owner']]]
            weekday = base.weekday() < 5
            chance = min(.85, .30 * app['intensity']) * (1 if weekday else .13)
            if rng.random() < chance:
                scenario = 'debug' if rng.random() < .12 else 'manual_business'
                plan(base + timedelta(hours=rng.randint(9, 19), minutes=rng.randint(0, 59)), ai,
                     rng.choice(eligible)['user_id'], 'platform', scenario, rng.randint(6, 22))
            if app['workflow_enabled']:
                # Same app and credential recur over days; occasional loop storms.
                for hour in (2, 8, 14, 20):
                    if rng.random() < min(.97, .65 * app['intensity']):
                        storm = rng.random() < .045
                        plan(base + timedelta(hours=hour, minutes=rng.randint(0, 20)), ai, app['owner'],
                             'workflow', 'repeat_storm' if storm else 'workflow_business',
                             rng.randint(80, 180) if storm else rng.randint(8, 25))
    plans.sort()
    # Bootstrap success establishes objects. All subsequent operations are applied
    # in timestamp order, so a deleted object is never later used accidentally.
    state = [dict(tables={}, table_seq=0, field_seq=0, view_seq=0, record_seq=0) for _ in apps]
    requests = []
    for time, ai, uid, source, scenario, session, count in plans:
        count = count if scenario == 'bootstrap' else max(1, count)
        for j in range(count):
            ts = time + timedelta(seconds=j * (2 if source == 'workflow' else 5))
            requests.append((ts, ai, uid, source, scenario, session, j))
    requests.sort()
    bootstrap_count = sum(1 for x in requests if x[4] == 'bootstrap')
    # Scale repetitions by resampling sessions, while preserving chronological order.
    if len(requests) < target * 1.08:
        extras = []
        available = [x for x in requests if x[4] != 'bootstrap']
        for _ in range(int(target * 1.12) - len(requests)):
            x = rng.choice(available)
            shifted = x[0] + timedelta(microseconds=rng.randint(1, 900000))
            extras.append((shifted, *x[1:]))
        requests.extend(extras)
        requests.sort()
    logs, truth = [], []
    # Keep every bootstrap/onboarding request; sample other traffic to approach target.
    mandatory = sum(x[4] in ('bootstrap', 'onboarding') for x in requests)
    keep = min(1., max(0., (target - mandatory) / max(1, len(requests) - mandatory)))
    previous_failed = set()
    for ts, ai, uid, source, scenario, session, step in requests:
        if scenario not in ('bootstrap', 'onboarding') and rng.random() > keep:
            continue
        app, st = apps[ai], state[ai]
        tables = st['tables']
        if scenario == 'bootstrap':
            event = 'table.create' if step == 0 else 'field.create' if step < 6 else 'view.create' if step == 6 else 'data.insert'
        elif not tables:
            event = 'table.create'
        elif source == 'workflow':
            event = rng.choices(['data.listRecords', 'data.bulk_insert', 'data.update', 'data.bulk_update', 'data.insert'], [.65, .15, .08, .07, .05])[0]
        else:
            config_weight = .70 if scenario in ('debug', 'onboarding') else .12
            if rng.random() < config_weight:
                event = rng.choice(['table.create', 'table.rename', 'table.duplicate', 'table.delete',
                                    'field.create', 'field.update', 'field.rename', 'field.delete', 'field.duplicate',
                                    'field.form_update', 'field.view_create', 'field.view_update',
                                    'view.create', 'view.update', 'view.delete', 'view.rename', 'view.duplicate',
                                    'view.filter_create', 'view.filter_update', 'view.filter_delete',
                                    'view.sort_create', 'view.sort_update', 'view.sort_delete'])
            else:
                event = rng.choices(['data.listRecords', 'data.insert', 'data.update', 'data.delete', 'data.bulk_insert',
                                     'data.bulk_update', 'data.bulk_delete', 'data.all_delete', 'data.all_update',
                                     'data.cascade_update', 'data.link', 'data.unlink', 'data.import', 'data.export'],
                                    [35, 18, 15, 3, 8, 6, 2, .1, .3, 1, 3, 2, 3, 3])[0]
        table_id = rng.choice(list(tables)) if tables else ''
        category, action = event.split('.')
        # Resolve preconditions for configuration and record operations.
        if table_id:
            table = tables[table_id]
            if category == 'field' and not table['fields']:
                event = 'field.create'
            elif category == 'view' and not table['views']:
                event = 'view.create'
            elif category == 'data' and not table['records'] and action not in ('insert', 'bulk_insert', 'import', 'listRecords', 'export'):
                event = 'data.insert'
            elif event in ('data.link', 'data.unlink') and sum(bool(t['records']) for t in tables.values()) < 2:
                event = 'data.update'
        failed = scenario != 'bootstrap' and rng.random() < (.12 if scenario == 'debug' else .025 if source == 'workflow' else .008)
        retry_of_session = session if session in previous_failed else ''
        affected, object_id = 0, table_id
        if failed:
            previous_failed.add(session)
        else:
            previous_failed.discard(session)
            category, action = event.split('.')
            if category == 'table' and action in ('create', 'duplicate'):
                st['table_seq'] += 1
                new_id = f'{app["app_id"]}_T{st["table_seq"]}'
                if action == 'duplicate' and table_id:
                    original = tables[table_id]
                    tables[new_id] = dict(fields=set(original['fields']), views=set(original['views']), records=original['records'])
                else:
                    tables[new_id] = dict(fields=set(), views=set(), records=0)
                object_id = table_id = new_id
            elif category == 'table' and action == 'delete':
                del tables[table_id]
            elif category in ('field', 'view'):
                key = 'fields' if category == 'field' else 'views'
                objects = tables[table_id][key]
                if action in ('create', 'duplicate', 'view_create'):
                    seq = category + '_seq'
                    st[seq] += 1
                    object_id = f'{table_id}_{category}_{st[seq]}'
                    objects.add(object_id)
                else:
                    object_id = rng.choice(sorted(objects))
                    if action == 'delete':
                        objects.remove(object_id)
            elif category == 'data':
                table = tables[table_id]
                if action in ('insert', 'bulk_insert', 'import'):
                    affected = 1 if action == 'insert' else rng.randint(5, 80)
                    table['records'] += affected
                elif action in ('delete', 'bulk_delete', 'all_delete'):
                    affected = table['records'] if action == 'all_delete' else min(table['records'], 1 if action == 'delete' else rng.randint(2, 20))
                    table['records'] -= affected
                elif action in ('listRecords', 'export'):
                    affected = table['records']
                else:
                    affected = min(table['records'], rng.randint(2, 30) if action in ('bulk_update', 'all_update', 'cascade_update') else 1)
            logs.append(dict(调用用户=uid, 时间戳=ts.isoformat(), 归属应用=app['app_id'], 事件=event))
        truth.append(dict(request_id=f'SIM_REQ_{len(truth)+1:08d}', log_row='' if failed else len(logs),
                          user_id=uid, timestamp=ts.isoformat(), app_id=app['app_id'], event=event,
                          source=source, scenario=scenario, session_id=session,
                          status='failed' if failed else 'success', error_code='SIM_VALIDATION_OR_TRANSIENT_ERROR' if failed else '',
                          retry_after_failure_in_session=bool(retry_of_session),
                          table_id=table_id, object_id=object_id, affected_or_returned_records=affected))
    return users, apps, logs, truth


def summarize(users, apps, logs, truth):
    monthly_apps, monthly_users, writes, reads, configs, workflows = (defaultdict(set) for _ in range(6))
    active_ids, teams = set(), Counter()
    user_map = {u['user_id']: u for u in users}
    app_map = {a['app_id']: a for a in apps}
    request_rows = {int(t['log_row']): t for t in truth if t['log_row'] != ''}
    last_ts = None
    for row_no, log in enumerate(logs, 1):
        uid, app_id, ts, event = log['调用用户'], log['归属应用'], datetime.fromisoformat(log['时间戳']), log['事件']
        assert START <= ts < END
        assert ts >= datetime.fromisoformat(user_map[uid]['registered_at'])
        assert ts >= datetime.fromisoformat(app_map[app_id]['created_at'])
        assert last_ts is None or ts >= last_ts
        assert event.split('.')[0] in ('table', 'data', 'field', 'view')
        last_ts = ts
        month = ts.strftime('%Y-%m')
        active_ids.add(uid)
        teams[user_map[uid]['team']] += 1
        monthly_apps[month].add(app_id)
        monthly_users[month].add(uid)
        (reads if event == 'data.listRecords' else writes if event.startswith('data.') and event != 'data.export' else configs if not event.startswith('data.') else reads)[month].add(app_id)
        if request_rows[row_no]['source'] == 'workflow':
            workflows[month].add(app_id)
    assert active_ids == {u['user_id'] for u in users if u['planned_active']}
    assert len(request_rows) == len(logs)
    records = []
    for i, month in enumerate(MONTHS):
        prior = MONTHS[i - 1] if i else None
        previous_apps = monthly_apps[prior] if prior else set()
        previous_users = monthly_users[prior] if prior else set()
        retained_apps = len(previous_apps & monthly_apps[month]) if prior else None
        records.append(dict(month=month, active_apps=len(monthly_apps[month]), active_accounts=len(monthly_users[month]),
                            read_apps=len(reads[month]), write_apps=len(writes[month]), configuration_apps=len(configs[month]),
                            workflow_apps_truth_only=len(workflows[month]),
                            prior_month_active_apps=len(previous_apps) if prior else None,
                            retained_apps_from_prior_month=retained_apps,
                            app_retention_from_prior_month=retained_apps / len(previous_apps) if previous_apps else None,
                            account_retention_from_prior_month=len(previous_users & monthly_users[month]) / len(previous_users) if previous_users else None))
    return dict(warning=WARNING, validation='passed', registered_accounts=len(users),
                active_accounts_h2=len(active_ids), active_ratio_h2=len(active_ids) / len(users),
                active_accounts_by_team=dict(Counter(user_map[u]['team'] for u in active_ids)),
                successful_log_rows=len(logs), failed_requests_truth_only=sum(t['status'] == 'failed' for t in truth),
                logs_by_team=dict(teams), logs_by_category=dict(Counter(x['事件'].split('.')[0] for x in logs)),
                requests_by_scenario=dict(Counter(t['scenario'] for t in truth)), monthly=records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True, help='New output directory; existing directories are rejected')
    parser.add_argument('--seed', type=int, default=20250701)
    parser.add_argument('--target-rows', type=int, default=300000, help='Approximate successful row target; never a target metric')
    parser.add_argument('--users', type=int, default=1200)
    parser.add_argument('--active-ratio', type=float, default=.55)
    parser.add_argument('--apps', type=int, default=180)
    parser.add_argument('--core-team-share', type=float, default=.85, help='Team-selection weight, not a hard output quota')
    args = parser.parse_args()
    if args.users < 100 or args.apps < 5 or args.target_rows < 10000 or not .1 <= args.active_ratio <= 1 or not .1 <= args.core_team_share < 1:
        parser.error('Require users >=100, apps >=5, target-rows >=10000, active-ratio in [.1,1], core-team-share in [.1,1)')
    if args.output.exists():
        parser.error('Output already exists; choose a new directory to preserve existing results')
    users, apps, logs, truth = simulate(args.seed, args.target_rows, args.users, args.active_ratio, args.apps, args.core_team_share)
    summary = summarize(users, apps, logs, truth)
    args.output.mkdir(parents=True)
    write_csv(args.output / 'synthetic_operation_logs.csv', ['调用用户', '时间戳', '归属应用', '事件'], logs)
    write_csv(args.output / 'synthetic_users.csv', list(users[0]), users)
    write_csv(args.output / 'synthetic_apps.csv', list(apps[0]), apps)
    write_csv(args.output / 'synthetic_ground_truth.csv', list(truth[0]), truth)
    write_csv(args.output / 'synthetic_monthly_summary.csv', list(summary['monthly'][0]), summary['monthly'])
    config = vars(args).copy()
    config.update(output=str(args.output), warning=WARNING, start=START.isoformat(), end_exclusive=END.isoformat(),
                  active_ratio_definition='H2 distinct accounts with >=1 successful recorded operation / year-end registered accounts',
                  core_team_share_definition='Weights for team allocation; active selection is also weighted, so actual core share is reported, not fixed',
                  seed_note='Deterministic under the same Python version; no actual ABS observations or fixed 74/22 targets used')
    (args.output / 'simulation_config.json').write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding='utf-8')
    (args.output / 'synthetic_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    manifest = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(args.output.iterdir()) if p.is_file()}
    (args.output / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    (args.output / 'README.md').write_text('''# ABS 合成日志实验\n\n全部数据为随机生成的分析练习素材，不是实际历史、用户信息或面试业绩证据。\n\n## 文件\n\n- synthetic_operation_logs.csv：仅四列，按时间排序。一条为一次成功操作，不代表一条数据。\n- synthetic_users.csv：年底累计注册账号及注册日期；planned_active 是模拟标签。\n- synthetic_apps.csv：模拟用途、生命周期和来源设置；不代表真实业务。\n- synthetic_ground_truth.csv：每次请求的来源、场景、结果和对应主日志数据行号（首条数据为1）。失败请求不进入主日志。\n- synthetic_monthly_summary.csv / synthetic_summary.json：由生成明细重新统计的校验结果。\n- simulation_config.json / manifest.json：参数与数据文件 SHA256。\n\n## 口径\n\n55% 指半年内出现过成功日志的不同账号占年底注册账号比例，不是月活比例。核心四组权重默认85%，并非55%；实际组别分布见汇总。\n\nlistRecords 表示一次列记录请求，可能是界面加载、工作流读取或重复轮询。模拟只考虑一个请求返回当前表内全部记录，不模拟分页。数据导出属于读取，其他 data 事件属于写入，其余三类属于配置；这些类别的活跃应用有重叠，不可相加。\n\n主日志宽口径活跃=当月至少一条成功事件，包含调试、空表查询和重复运行，不等于真实业务价值。仅依赖主日志不能可靠识别调用来源、失败率、调试、去重请求或实际人工人数。工作流复用个人凭证，用户字段代表账号。\n\n次月留存=上月活跃集合与当月活跃集合的交集大小/上月集合大小；7月缺6月数据，留空，12月没有次年1月随访。\n\n## 模拟范围与限制\n\n工作日/周末权重不同，未建中国法定节假日和调休日历。生命周期是预设模拟标签，不能单凭日志推断流失原因。成功数据写入不代表业务任务成功。失败发生在提交前，不模拟部分提交。对象状态按时间处理，表/字段/视图删除后不会再被选用；记录只模拟数量，不提供逐记录事务重放。filter/sort 的具体子对象和 link 的具体关系不建模。\n\n重复请求、重试和调试标签仅在真值中；retry_after_failure_in_session 只表示同会话前次失败，不能证明是完全相同载荷的重试。目标行数为近似值；为达到规模会在已有会话内加密请求，不应把请求频次分布当成真实业务模型。\n\n## 复现\n\n在工作空间根目录运行：\n\n```sh\npython3.12 scripts/simulate_abs_logs.py --output experiments/abs-log-simulation-run2\n```\n\n只使用 Python 3.12 标准库，无需安装依赖。固定种子可复现；输出目录必须尚不存在。\n''', encoding='utf-8')
    print(json.dumps({k: summary[k] for k in ('validation', 'registered_accounts', 'active_accounts_h2', 'successful_log_rows', 'failed_requests_truth_only', 'active_accounts_by_team')}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
