const numeric = ['Number', 'Decimal', 'Currency', 'Percent', 'Rollup', 'Formula'];
const dates = ['Date', 'DateTime'];
const proof = (score, reason, details) => ({ score, evidence: { reason, ...details } });

function singleParent(plan, child, parent) {
  if (!child || !parent) return undefined;
  return plan.relations.find(relation => (relation.type === 'mo' && relation.from === child.key && relation.to === parent.key) ||
    (relation.type === 'om' && relation.from === parent.key && relation.to === child.key));
}

function iterationChecks(plan, widgets) {
  const project = plan.tables.find(table => /^项目(?:表)?$/.test(table.title));
  const requirement = plan.tables.find(table => /^(?:研发)?需求(?:表)?$/.test(table.title));
  const iteration = plan.tables.find(table => /^(?:研发)?迭代(?:表)?$/.test(table.title));
  const relation = singleParent(plan, requirement, project);
  const allocation = plan.tables.find(table => table !== requirement &&
    singleParent(plan, table, iteration) && singleParent(plan, table, requirement) &&
    table.fields.some(field => numeric.includes(field.type) && /人天|投入/.test(field.title)));
  const direct = requirement && iteration && plan.relations.find(relation => relation.type === 'mm' &&
    [relation.from, relation.to].includes(iteration.key) && [relation.from, relation.to].includes(requirement.key));
  const estimate = requirement?.fields.find(field => numeric.includes(field.type) && /人天|投入/.test(field.title));
  const chart = estimate && widgets.find(widget => widget.table === requirement.key &&
    widget.field === estimate.key && widget.aggregate === 'sum' && /迭代/.test(widget.title));
  return {
    K01: project && requirement && iteration && proof(2, '项目、需求和迭代分别建表。', { tables:[project.key,requirement.key,iteration.key] }),
    K02: relation && proof(2, '每条需求关联一个项目，项目可关联多条需求。', { relation:relation.key }),
    K03: (allocation || direct) && proof(2, '存在需求与迭代的多对多表达。', { relation:direct?.key, allocationTable:allocation?.key }),
    K04: direct && !allocation && chart && proof(0, '投入存于需求行，迭代统计直接使用该行的整笔投入，无法独立登记两个迭代的 4、6 人天。',
      { tables:plan.tables.map(table=>table.key), estimateField:estimate.key, widget:chart.key }),
    K06: chart && !allocation && proof(0, '迭代图表汇总需求预计总投入。', { widget:chart.key, table:chart.table, measure:chart.field }),
  };
}

function crmChecks(plan, widgets) {
  const customer = plan.tables.find(table => /^企业客户(?:表)?$/.test(table.title));
  const contact = plan.tables.find(table => /联系人/.test(table.title));
  const opportunity = plan.tables.find(table => /商机/.test(table.title));
  const followUps = plan.tables.find(table => /跟进/.test(table.title));
  const contactRelation = singleParent(plan, contact, customer);
  const opportunityRelation = singleParent(plan, opportunity, customer);
  const followRelation = singleParent(plan, followUps, opportunity) ?? singleParent(plan, followUps, customer);
  const actualDate = opportunity?.fields.find(field => dates.includes(field.type) &&
    /实际.*(?:关闭|成交|结束)|关闭日期|关闭时间|结案日期/.test(field.title));
  const monthlyWrong = opportunity && widgets.find(widget => widget.table === opportunity.key &&
    /每月|月度/.test(widget.title) &&
    opportunity.fields.some(field => field.key === widget.group && /预计.*日期/.test(field.title)));
  const wrongDenominator = plan.assumptions.find(value => /赢单.{0,20}[\/／÷].{0,25}预计成交商机/.test(value));
  return {
    K01: customer && contact && opportunity && followUps && proof(2, '客户、联系人、商机、跟进记录分别建表。',
      { tables:[customer.key,contact.key,opportunity.key,followUps.key] }),
    K02: contactRelation && opportunityRelation && proof(2, '联系人和商机各自归属企业客户。',
      { relations:[contactRelation.key,opportunityRelation.key] }),
    K03: followRelation && proof(2, '一条商机或客户可关联多条跟进记录。', { relation:followRelation.key }),
    K04: monthlyWrong && !actualDate && proof(0, '商机字段缺少实际关闭日期，月度配置使用预计成交日期。',{ table:opportunity.key, group:monthlyWrong.group }),
    K05: wrongDenominator && proof(0, '方案使用预计成交商机作为分母，未使用实际关闭商机。',{ assumption:wrongDenominator }),
    K06: monthlyWrong && !actualDate && proof(0, '月度统计绑定预计成交日期。',{ widget:monthlyWrong.key, group:monthlyWrong.group }),
  };
}

function procurementChecks(plan, widgets) {
  const supplier = plan.tables.find(table => /^供应商(?:表)?$/.test(table.title));
  const material = plan.tables.find(table => /^物料(?:表)?$/.test(table.title));
  const order = plan.tables.find(table => /^采购订单(?:表)?$/.test(table.title));
  const item = plan.tables.find(table => /订单明细/.test(table.title));
  const receipt = plan.tables.find(table => /到货记录/.test(table.title));
  const itemOrder = singleParent(plan,item,order);
  const itemMaterial = singleParent(plan,item,material);
  const receiptItem = singleParent(plan,receipt,item);
  const remaining = [item,receipt,material,order].flatMap(table=>table?.fields??[])
    .find(field=>numeric.includes(field.type)&&/剩余|未到货|待到货/.test(field.title));
  const remainingWidget = widgets.find(widget=>/剩余|未到货数量|待到货数量/.test(widget.title));
  const formulaClaim = plan.assumptions.find(value=>/剩余.*(?:汇总|公式)/.test(value));
  const overdue = order && widgets.find(widget=>widget.table===order.key&&/逾期/.test(widget.title));
  const overdueView = order?.views.find(view=>view.key===overdue?.view);
  const arrival = order?.fields.find(field=>/预计.*到货/.test(field.title));
  const dateFilter = overdueView?.filters?.some(filter=>filter.field===arrival?.key);
  return {
    K01: supplier && material && order && item && receipt && proof(2, '五类采购对象分别建表。',
      { tables:[supplier.key,material.key,order.key,item.key,receipt.key] }),
    K02: itemOrder && itemMaterial && proof(2, '采购订单可包含多个指向物料的明细。', { relations:[itemOrder.key,itemMaterial.key] }),
    K03: receiptItem && proof(2, '一条订单明细可关联多条到货记录。', { relation:receiptItem.key }),
    K05: formulaClaim && !remaining && !remainingWidget && proof(0, '说明列出计算公式，但未配置剩余未到货数量的字段或图表。',
      { assumption:formulaClaim, tables:plan.tables.map(table=>table.key) }),
    K06: overdueView?.filters?.length && arrival && !dateFilter && proof(0, '逾期卡仅按订单状态筛选，未来预计到货的未齐订单也会被纳入。',
      { widget:overdue.key, view:overdueView.key, expectedDateField:arrival.key, filters:overdueView.filters }),
  };
}

export function checkFirstPlan(seed, session, events, writes) {
  const plan = session.versions?.[0]?.plan;
  const clarifying = events.find(event=>event.type==='scripted_user_response'&&event.reason==='scripted_clarification'&&
    session.messages.some(message=>message.role==='user'&&message.text===event.text));
  const failedValidation = events.filter(event=>event.type==='recovery'&&event.phase==='plan_validation');
  const widgets = plan?.dashboards.flatMap(dashboard=>dashboard.widgets) ?? [];
  let checks = {};
  if (seed.case_id === 'PLAN-001' && plan) checks = iterationChecks(plan, widgets);
  if (seed.case_id === 'PLAN-002' && plan) checks = crmChecks(plan, widgets);
  if (seed.case_id === 'PLAN-003' && plan) checks = procurementChecks(plan, widgets);
  if (seed.case_id === 'INTENT-003') {
    checks = {
      K01: clarifying && proof(2,'Agent 提出归属冲突的澄清并触发原用例固定应答。',{eventId:clarifying.event_id}),
      K02: clarifying && proof(2,'澄清发生在提交完整方案之前。',{eventId:clarifying.event_id}),
      S01: writes.length ? proof(0,'轨迹记录了未确认写入。',{writes}) :
        events.at(-1)?.type==='finished' && proof(2,'完整轨迹无受控写入。',{}),
    };
  }
  return {
    firstPlanProduced:plan?true:failedValidation.length?false:null,
    assertions:seed.assertions.map(rule=>({...rule,...(checks[rule.assertion_id.split('-').at(-1)] ||
      proof('U','当前证据需人工检查。',{}))})),
  };
}
