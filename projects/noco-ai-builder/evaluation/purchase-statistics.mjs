import { isDeepStrictEqual } from 'node:util';
import { chartPoints } from './expense-validator.mjs';

const byLabel=([left],[right])=>left.localeCompare(right);
const byOrder=(a,b)=>a.order.localeCompare(b.order);
const cents=value=>Math.round(value*100);
const fixedDateOperators=new Set(['exactDate','dateRange']);
const sumBy=(rows,key)=>{
  const groups=new Map();
  for(const row of rows) {
    const label=key(row);
    groups.set(label,(groups.get(label)??0)+cents(row.amount));
  }
  return [...groups.entries()].sort(byLabel).map(([label,value])=>[label,value/100]);
};

export function referencePurchaseTotals({rows,asOf}) {
  const effective=rows.filter(row=>row.status!=='已取消');
  return {
    monthly:sumBy(effective,row=>row.ordered.slice(0,7)),
    suppliers:sumBy(effective,row=>row.supplier),
    overdue:effective.filter(row=>row.expected<asOf&&!row.received&&row.status!=='已到货').length,
  };
}

function normalizeRows(rows,mapping,links) {
  const suppliers=new Map();
  for(const link of links) {
    if(suppliers.has(link.orderId)||typeof link.supplier!=='string') throw Error('采购订单供应商关联回读重复或无效。');
    suppliers.set(link.orderId,link.supplier);
  }
  return rows.map(({id,fields})=>({
    order:fields[mapping.order],supplier:suppliers.get(id),amount:fields[mapping.amount],
    ordered:fields[mapping.ordered],expected:fields[mapping.expected],received:fields[mapping.received]||null,status:fields[mapping.status],
  }));
}

function evaluatePoints(widget,expected) {
  const points=chartPoints(widget);
  const readable=points&&points.every(([label,value])=>typeof label==='string'&&Number.isFinite(value));
  const actual=readable?points.sort(byLabel):null;
  return {value:actual?isDeepStrictEqual(actual,expected):null,actual,expected};
}

function supplierShares(points) {
  if(!points) return null;
  const total=points.reduce((sum,[,amount])=>sum+amount,0);
  return total>0?points.map(([supplier,amount])=>[supplier,Math.round(amount/total*10000)/100]):null;
}

export function scoreReferencePurchase({fixture,evidence,original,clone}) {
  if(!clone.baseId||clone.baseId===original.baseId||clone.workspaceId!==original.workspaceId||evidence.copyBaseId!==clone.baseId||
    evidence.asOf!==fixture.asOf) throw Error('独立副本、空间或评测日期未匹配。');
  const orders=clone.tables.find(table=>table.id===evidence.ordersTableId);
  if(!orders||!orders.rows?.length) throw Error('独立副本没有采购订单回读。');
  const required=['order','amount','ordered','expected','received','status'];
  if(new Set(required.map(key=>evidence.fields[key])).size!==required.length||
    required.some(key=>!orders.fields.some(field=>field.title===evidence.fields[key]))) {
    throw Error('独立副本的核心字段映射无法核验。');
  }
  const actualRows=normalizeRows(orders.rows,evidence.fields,evidence.links);
  if(actualRows.some(row=>typeof row.order!=='string')||
    !isDeepStrictEqual(actualRows.sort(byOrder),[...fixture.rows].sort(byOrder))||evidence.links.length!==fixture.rows.length) {
    throw Error('独立副本的订单、到货日期、状态或供应商关联与固定数据不符。');
  }
  const sourceTable=original.tables.find(table=>table.id===evidence.sourceOrdersTableId);
  if(!sourceTable||sourceTable.title!==orders.title) throw Error('源应用与副本的数据源表不匹配。');
  const widget=(snapshot,id)=>snapshot.dashboards.flatMap(d=>d.widgets).find(entry=>entry.id===id);
  const expected=referencePurchaseTotals(fixture);
  const observed={};
  const names=['monthly','suppliers','overdue'];
  if(new Set(names.map(key=>evidence.widgets[key]?.source)).size!==names.length||
    new Set(names.map(key=>evidence.widgets[key]?.copy)).size!==names.length) throw Error('三个统计项须使用独立组件回读。');
  for(const key of names) {
    const pair=evidence.widgets[key];
    const left=widget(original,pair.source),right=widget(clone,pair.copy);
    if(!left||!right||left.table_id!==sourceTable.id||right.table_id!==orders.id||left.title!==right.title||
      !isDeepStrictEqual(widgetConfig(left,sourceTable),widgetConfig(right,orders))) {
      throw Error('独立副本统计组件与 Agent 原始配置不一致：'+key);
    }
    if(left.view_id||right.view_id) {
      const sourceFilters=original.widgetFilters?.[left.view_id],copyFilters=clone.widgetFilters?.[right.view_id];
      if(!Array.isArray(sourceFilters)||!Array.isArray(copyFilters)||
        !isDeepStrictEqual(filterConfig(sourceFilters,sourceTable),filterConfig(copyFilters,orders))) {
        throw Error('统计组件的来源视图筛选条件缺失或不同：'+key);
      }
    }
    if(key==='overdue') {
      const actual=right.observedData?.data;
      observed[key]={value:right.type!=='metric'?false:Number.isFinite(actual)?actual===expected[key]:null,actual,expected:expected[key]};
      if(relativeDates(clone.widgetFilters?.[right.view_id]??[])) {
        observed[key].value=null;
        observed[key].reason='相对日期筛选需要独立验证平台日期，或使用与实际运行日期等价的测试数据。';
      }
    } else {
      observed[key]=evaluatePoints(right,expected[key]);
      if(key==='suppliers') {
        observed[key].actualShares=supplierShares(observed[key].actual);
        observed[key].expectedShares=supplierShares(expected[key]);
        if(observed[key].value===true&&!['pie','donut'].includes(right.options?.chart_type)) {
          observed[key].value=null;
          observed[key].reason='使用其他图表表达占比时，需核验实际页面是否展示占比。';
        }
      }
    }
  }
  const checks=Object.values(observed);
  return {
    check:'APP-003-A11',score:checks.some(row=>row.value===false)?0:checks.every(row=>row.value===true)?2:'U',
    fixtureVerified:true,configurationVerified:true,asOf:fixture.asOf,observed,
  };
}

function relativeDates(filters) {
  return filters.some(rule=>{
    const children=rule.filters??rule.children??[];
    return (rule.sub_operator&&!fixedDateOperators.has(rule.sub_operator))||relativeDates(children);
  });
}

function widgetConfig(widget,table) {
  const fields=new Map(table.fields.map(field=>[field.id,field.title]));
  const normalize=(value,key)=>{
    if(key==='field_id') {
      if(!fields.has(value)) throw Error('统计配置引用了无法核验的字段 ID。');
      return fields.get(value);
    }
    if(Array.isArray(value)) return value.map(item=>normalize(item));
    if(value&&typeof value==='object') return Object.fromEntries(Object.entries(value).map(([name,item])=>[name,normalize(item,name)]));
    return value;
  };
  const view=widget.view_id==null?null:table.views.find(item=>item.id===widget.view_id);
  if(widget.view_id&&!view) throw Error('统计组件引用了无法回读的视图。');
  return [widget.type,view?.title??null,normalize(widget.options)];
}

function filterConfig(filters,table) {
  return filters.map(rule=>{
    const children=rule.filters??rule.children;
    if(Array.isArray(children)) return [rule.group_operator??rule.logical_op,filterConfig(children,table)];
    const field=table.fields.find(entry=>entry.id===rule.field_id);
    if(!field) throw Error('统计筛选引用了无法核验的字段 ID。');
    return [field.title,rule.operator,rule.sub_operator??null,rule.value??null,rule.logical_op??null];
  });
}
