import { isDeepStrictEqual } from 'node:util';

const orderedEntries = entries => [...entries].sort(([left],[right])=>left.localeCompare(right));
function sums(rows, group) {
  const total=new Map();
  for (const row of rows) total.set(group(row),(total.get(group(row))??0)+row.amount);
  return orderedEntries(total);
}

export function chartPoints(widget) {
  const raw=widget.observedData;
  if (Array.isArray(raw?.categories) && raw.series?.length===1 && raw.series[0].data?.length===raw.categories.length) {
    return raw.categories.map((label,index)=>[label,raw.series[0].data[index].value]);
  }
  if (Array.isArray(raw?.data)) return raw.data.map(point=>[point.category??point.name,point.value]);
  return null;
}

function checkWidget(widgets, dimension, expected) {
  const matching=widgets.filter(widget=>{
    const {x_axis,category,y_axis,value}=widget.options?.data??{};
    const fields=y_axis?.fields??(value?[value]:[]);
    return (x_axis??category)?.field_id===dimension && fields.length===1 && fields[0].aggregation==='sum';
  });
  const observed=matching.map(widget=>({widgetId:widget.id,points:chartPoints(widget)}));
  const readable=observed.filter(widget=>widget.points?.every(([label,value])=>typeof label==='string'&&Number.isFinite(value)));
  const matches=readable.some(widget=>isDeepStrictEqual(orderedEntries(widget.points),expected));
  return {passed:matches ? true : readable.length || !matching.length ? false : null,observed,expected};
}

export function scoreExpenses(evidence, fixture, original) {
  const actual=evidence.records.map(({fields})=>({date:fields['发生日期'],type:fields['费用类型'],amount:fields['金额']}));
  const key=row=>JSON.stringify([row.date,row.type,row.amount]);
  const fixtureMatches=isDeepStrictEqual(actual.map(key).sort(),fixture.rows.map(key).sort());
  const sourceWidgets=original.dashboards.flatMap(d=>d.widgets);
  const table=original.tables.find(t=>t.title==='费用记录');
  const sourceFields=new Map(table?.fields.map(f=>[f.id,f.title]));
  const cloneFields=new Map(evidence.fields.map(f=>[f.id,f.title]));
  const configuration=(w,fields)=>{
    const {x_axis,category,y_axis,value}=w.options?.data??{};
    const group=fields.get((x_axis??category)?.field_id);
    const measures=(y_axis?.fields??(value?[value]:[])).map(f=>[fields.get(f.field_id),f.aggregation]);
    return [w.title,w.options?.chart_type,w.options?.data_source,group,measures,w.view_id!=null];
  };
  const sameWidgets=sourceWidgets.every(s=>evidence.widgets.some(w=>isDeepStrictEqual(configuration(s,sourceFields),configuration(w,cloneFields))));
  if (!fixtureMatches || !sameWidgets || evidence.copyBaseId===evidence.originalBaseId) {
    throw Error('固定记录回读或副本组件配置与原始实验不符。');
  }
  const amountField=evidence.fields.find(f=>f.title==='金额')?.id;
  const widgets=evidence.widgets.filter(w=>w.table_id===evidence.copyTableId && w.options?.data_source==='table' &&
    (w.options.data?.value?.field_id===amountField || w.options.data?.y_axis?.fields?.some(f=>f.field_id===amountField)));
  const monthly=checkWidget(widgets,evidence.fields.find(f=>f.title==='发生日期')?.id,sums(fixture.rows,r=>r.date.slice(0,7)));
  const category=checkWidget(widgets,evidence.fields.find(f=>f.title==='费用类型')?.id,sums(fixture.rows,r=>r.type));
  const outcomes=[monthly.passed,category.passed];
  return {checks:{monthly:monthly.passed,category:category.passed,all:outcomes.includes(false)?false:outcomes.includes(null)?null:true},
    fixtureMatches,sameWidgets,monthly,category};
}
