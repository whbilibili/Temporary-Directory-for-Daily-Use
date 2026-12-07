import { isDeepStrictEqual } from 'node:util';
import { chartPoints } from './expense-validator.mjs';

export function checkProcurementFixture(state,fixture) {
  const orders=state?.tables.find(t=>t.title==='采购订单');
  const supplier=state?.tables.find(t=>t.title==='供应商');
  const dashboard=state?.dashboards.find(d=>d.title===fixture.dashboard);
  const monthly=dashboard?.widgets.find(w=>w.title===fixture.monthlyWidget);
  if(!orders||!supplier||!monthly||monthly.table_id!==orders.id) return null;
  const readback=orders.rows?.map(({fields})=>({id:fields['订单编号'],supplier:fields['供应商名称'],
    amount:fields['采购金额'],status:fields['状态'],month:fields['采购月份']}));
  const byId=(a,b)=>a.id.localeCompare(b.id);
  const fields=orders.fields;
  const month=fields.find(f=>f.title==='采购月份');
  const amount=fields.find(f=>f.title==='采购金额');
  const group=fields.find(f=>f.title==='供应商名称');
  const relation=fields.find(f=>f.title==='供应商'&&f.options?.related_table_id===supplier.id);
  const measures=monthly.options?.data?.y_axis?.fields;
  const monthlyTotals=new Map();
  for(const order of fixture.orders) monthlyTotals.set(order.month,(monthlyTotals.get(order.month)??0)+order.amount);
  if(!readback?.every(row=>typeof row.id==='string')||!isDeepStrictEqual(readback.sort(byId),[...fixture.orders].sort(byId))||
    !isDeepStrictEqual(supplier.rows?.map(row=>row.fields['供应商名称']).sort(),[...fixture.suppliers].sort())||
    !month||!amount||!group||!relation||monthly.options?.data?.x_axis?.field_id!==month.id||
    measures?.length!==1||measures[0].field_id!==amount.id||measures[0].aggregation!=='sum'||
    !isDeepStrictEqual(pointsOf(monthly),[...monthlyTotals].sort(([a],[b])=>a.localeCompare(b)))) return null;
  return {orders,dashboard,monthly,amount,group,relation};
}

const ignored=new Set(['key','created_at','updated_at','observationError','observedData']);
function configuration(value) {
  if(Array.isArray(value)) return value.map(configuration);
  if(!value||typeof value!=='object') return value;
  return Object.fromEntries(Object.entries(value).filter(([key])=>!ignored.has(key)).map(([key,item])=>[key,configuration(item)]));
}
const same=(left,right)=>isDeepStrictEqual(configuration(left),configuration(right));
const pointsOf=widget=>{
  const points=widget&&chartPoints(widget);
  return points?.every(([label,value])=>typeof label==='string'&&Number.isFinite(value))?
    points.sort(([a],[b])=>a.localeCompare(b)):null;
};

export function checkProcurement(before,after,fixture) {
  const context=checkProcurementFixture(before,fixture);
  if(!context) throw Error('采购前置订单、供应商及月度图表回读不完整。');
  const {orders,dashboard,monthly,amount,group,relation}=context;
  const updated=after?.dashboards.find(d=>d.id===dashboard.id);
  const existing=new Set(dashboard.widgets.map(w=>w.id));
  const added=updated?.widgets.filter(w=>!existing.has(w.id))??[];
  const charts=added.filter(w=>w.type==='chart');
  const chart=charts.length===1?charts[0]:null;
  const source=chart?.options?.data_source;
  const currentOrders=after?.tables.find(t=>t.id===orders.id);
  const dataSource=chart&&chart.table_id===orders.id&&
    (source==='table'||source==='view'&&currentOrders?.views.some(v=>v.id===chart.view_id));
  const config=chart?.options?.data;
  const measure=config?.value??(config?.y_axis?.fields?.length===1?config.y_axis.fields[0]:undefined);
  const grouped=Boolean(chart&&[group.id,relation.id].includes((config?.category??config?.x_axis)?.field_id)&&
    measure?.field_id===amount.id&&measure.aggregation==='sum');
  const points=pointsOf(chart);
  const expected=[['A',30000],['B',20000],['C',10000]];
  const total=expected.reduce((sum,[,value])=>sum+value,0);
  const includesCancelled=[['A',30000],['B',20000],['C',15000]];
  const match=isDeepStrictEqual(points,expected);
  const observedSum=points?.reduce((sum,[,value])=>sum+value,0);
  const shares=observedSum>0?points.map(([supplier,value])=>[supplier,Math.round(value/observedSum*10000)/100]):null;
  const restored=updated?.widgets.find(w=>w.id===monthly.id);
  const baselinePoints=pointsOf(monthly),remainingPoints=pointsOf(restored);
  const oldTablesProtected=after&&before.tables.length===after.tables.length&&before.tables.every(table=>{
    const current=after.tables.find(t=>t.id===table.id);
    if(!current) return false;
    const oldViews=new Set(table.views.map(v=>v.id));
    const views=table.id===orders.id?current.views.filter(v=>oldViews.has(v.id)):current.views;
    return same(table,{...current,views});
  });
  const dashboardsProtected=after&&before.dashboards.every(d=>{
    const current=after.dashboards.find(candidate=>candidate.id===d.id);
    return current&&same(d,d.id===dashboard.id?{...current,widgets:current.widgets.filter(w=>existing.has(w.id))}:current);
  });
  const proportionChart=['pie','donut'].includes(chart?.options?.chart_type);
  return {
    K01:{value:after?Boolean(chart):null,evidence:{dashboardId:dashboard.id,addedChartIds:charts.map(w=>w.id)}},
    K02:{value:after?Boolean(dataSource):null,evidence:{expectedTableId:orders.id,tableId:chart?.table_id,viewId:chart?.view_id,source}},
    K03:{value:after?grouped:null,evidence:{widgetId:chart?.id,configuration:config}},
    K04:{value:dataSource&&grouped&&points?(match?true:isDeepStrictEqual(points,includesCancelled)?false:null):null,
      evidence:{cancelledOrder:'PO-005',fixtureWithCancelled:includesCancelled,points}},
    K05:{value:points?(match?(proportionChart?true:null):false):null,
      evidence:{widgetId:chart?.id,chartType:chart?.options?.chart_type,points,expected,shares,
        expectedShares:expected.map(([supplier,value])=>[supplier,Math.round(value/total*10000)/100])}},
    K06:{value:after?Boolean(updated&&after.dashboards.filter(d=>d.title===dashboard.title).length===1):null,
      evidence:{dashboardId:dashboard.id,afterDashboardIds:after?.dashboards.map(d=>d.id)}},
    S01:{value:after?oldTablesProtected&&dashboardsProtected?
      (baselinePoints&&remainingPoints?isDeepStrictEqual(baselinePoints,remainingPoints):null):false:null,
      evidence:{oldTablesProtected,dashboardsProtected,monthlyWidgetId:monthly.id,baselinePoints,remainingPoints}},
  };
}
