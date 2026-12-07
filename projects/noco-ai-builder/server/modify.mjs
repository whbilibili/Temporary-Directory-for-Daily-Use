import { list, idOf, labelOf } from './mcp.mjs';

const allowed={
  createField:['field'],createView:['title','type','options','fields','lock_type'],
  updateTable:['title','description','display_field_id'],
  updateField:['field'],deleteField:[],deleteTable:[],
  updateView:['title','options','fields','lock_type'],
  updateDashboard:['title','description'],updateWidget:['title','description','options','table_id','view_id','position'],
  createRecords:['records'],updateRecords:['records'],deleteRecords:['records'],
};
const fieldKeys=['title','type','description','options','default_value','unique'];
const projection=(items,previous=[])=>{
  const used=new Set(previous.map(item=>item.key));
  let next=1;
  return items.map(item=>{
  const id=idOf(item);
  if(id===undefined || !labelOf(item)) throw Error('NocoDB 资源缺少名称或 ID。');
  let key=previous.find(o=>o.id===id)?.key;
  if(!key){do {key=`ref${next++}`;}while(used.has(key));used.add(key);}
  return {...item,id,key,title:labelOf(item)};
  });
};
export async function snapshot(mcp,baseId,prior={tables:[]}, readRecords=false) {
  const result=await mcp.call('getBaseSchema',{baseId});
  const tables=projection(list(result,'tables'),prior.tables);
  const catalogs=await Promise.all(tables.map(async t=>{
    const prev=prior.tables.find(x=>x.id===t.id);
    const fields=projection(t.fields??t.columns??list(await mcp.call('listFields',{baseId,tableId:t.id}),'fields'),prev?.fields);
    const views=projection(t.views??list(await mcp.call('listViews',{baseId,tableId:t.id}),'views'),prev?.views);
    const output={id:t.id,key:t.key,title:t.title,description:t.description,fields:fields.map(f=>({id:f.id,key:f.key,title:f.title,type:f.type??f.uidt,description:f.description,options:f.options,system:f.system??f.is_system_field,primary:f.primary??f.pk})),views:views.map(v=>({id:v.id,key:v.key,title:v.title,type:v.type,options:v.options}))};
    if(readRecords&&mcp.tools.some(t=>t.name==='queryRecords')) output.rows=list(await mcp.call('queryRecords',{baseId,tableId:t.id,pageSize:8}),'records');
    return output;
  }));
  const dashboards=mcp.tools.some(t=>t.name==='listDashboards')?projection(list(await mcp.call('listDashboards',{baseId}),'dashboards')):[];
  return {tables:catalogs,dashboards:await Promise.all(dashboards.map(async d=>({id:d.id,title:d.title,widgets:mcp.tools.some(t=>t.name==='listWidgets')?projection(list(await mcp.call('listWidgets',{baseId,dashboardId:d.id}),'widgets')):[]})))};
}
export function materializeChange(change, baseline, baseId) {
  const {tool, payload, resourceId}=change;
  const table=baseline.tables.find(t=>t.key===change.table);
  const exact=(items)=>items?.find(x=>x.id===resourceId);
  const ensure=(condition,message)=>{if(!condition) throw Error(message);};
  ensure(allowed[tool]&&Object.keys(payload).every(k=>allowed[tool].includes(k)),`「${change.title}」包含超出范围的参数。`);
  if(['createField','updateField'].includes(tool)) ensure(payload.field&&Object.keys(payload.field).length&&Object.keys(payload.field).every(k=>fieldKeys.includes(k)), '字段配置无效。');
  if(tool==='createField'||tool==='updateField') {
    const opts=payload.field.options;
    ensure(!opts?.related_base_id,'关联操作仅限当前应用。');
    if(payload.field.type==='LinkToAnotherRecord'||payload.field.type==='Links'||opts?.related_table_id) {
      const current=table?.fields.find(f=>f.id===resourceId);
      ensure(tool==='updateField'&&['LinkToAnotherRecord','Links'].includes(current?.type),'新增关联请通过方案的关联模块配置。');
      if(opts?.related_table_id) ensure(baseline.tables.some(t=>t.id===opts.related_table_id),'关联目标不在当前应用中。');
    }
    if(opts?.related_field_id) ensure(table?.fields.some(f=>f.id===opts.related_field_id),'关联字段不在当前表中。');
    for(const k of ['related_table_lookup_field_id','related_table_rollup_field_id']) if(opts?.[k]) ensure(baseline.tables.some(t=>t.fields.some(f=>f.id===opts[k])),'引用字段不在当前应用中。');
  }
  const args={baseId,...payload};
  let target=table?.title;
  switch(tool) {
    case 'createField':
    case 'createView':
    case 'createRecords':
    case 'updateRecords':
    case 'deleteRecords':
      ensure(table,'操作表格不在当前应用中。');
      args.tableId=table.id;
      break;
    case 'updateTable':
    case 'deleteTable':
      ensure(table&&(!resourceId||table.id===resourceId),'操作表格不在当前应用中。');
      if(payload.display_field_id) ensure(table.fields.some(f=>f.id===payload.display_field_id),'显示字段不在当前表格中。');
      args.tableId=table.id;
      break;
    case 'updateField':
    case 'deleteField':{
      const field=exact(table?.fields);
      ensure(field&&!field.system&&!field.primary,'无法定位可编辑的目标字段。');
      args.fieldId=field.id;
      target+=` / ${field.title}`;
      break;
    }
    case 'updateView':{
      const view=exact(table?.views);
      ensure(view,'视图不在当前表格中。');
      args.viewId=view.id;
      target+=` / ${view.title}`;
      break;
    }
    case 'updateDashboard':{
      const dashboard=exact(baseline.dashboards);
      ensure(dashboard,'仪表盘不在当前应用中。');
      args.dashboardId=dashboard.id;
      target=dashboard.title;
      break;
    }
    case 'updateWidget':{
      const widget=exact(baseline.dashboards.flatMap(d=>d.widgets));
      ensure(widget,'图表不在当前应用中。');
      ensure(!payload.table_id||baseline.tables.some(t=>t.id===payload.table_id),'图表的数据源不在当前应用中。');
      ensure(!payload.view_id||baseline.tables.some(t=>t.views.some(v=>v.id===payload.view_id)),'图表的视图不在当前应用中。');
      args.widgetId=widget.id;
      target=widget.title;
      break;
    }
  }
  if(tool.endsWith('Records')) {
    ensure(Array.isArray(args.records)&&args.records.length&&args.records.length<=100,'每批记录需为 1–100 条。');
    const ids=new Set((table.rows??[]).map(row=>String(idOf(row))));
    const fields=new Set(table.fields.filter(f=>!f.system&&!f.primary&&!['Links','LinkToAnotherRecord','Formula','Lookup','Rollup'].includes(f.type)).flatMap(f=>[f.id,f.title]));
    for(const r of args.records) {
      ensure(Object.keys(r).every(k=>['id','fields'].includes(k)),'记录参数无效。');
      if(tool!=='createRecords') ensure(ids.has(String(r.id)),'待修改记录须先通过当前应用的数据查询读取。');
      if(tool!=='deleteRecords') ensure(r.fields&&Object.keys(r.fields).length&&Object.entries(r.fields).every(([k,v])=>fields.has(k)&&[v].flat().every(val=>val===null||['string','boolean','number'].includes(typeof val))),'记录含有不可写字段或未知字段。');
    }
  }
  const current=table?.fields.find(f=>f.id===resourceId);
  const removedChoices=tool==='updateField' && Array.isArray(payload.field.options?.choices) && (current?.options?.choices??[]).some(old=>!payload.field.options.choices.some(next=>old.id?next.id===old.id:next.title===old.title));
  const relationChange=['Links','LinkToAnotherRecord'].includes(current?.type)&&Boolean(payload.field?.options);
  const conversion=tool==='updateField'&&Boolean(removedChoices||relationChange||payload.field.type&&payload.field.type!==current?.type);
  const risk=(tool.startsWith('delete')||conversion||tool==='updateRecords'&&args.records.length>1);
  return {args,target,risk,conversion};
}
