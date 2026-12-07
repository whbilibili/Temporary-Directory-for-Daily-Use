const stable = value => Array.isArray(value) ? value.map(stable)
  : value && typeof value === 'object' ? Object.fromEntries(Object.keys(value).sort().map(key=>[key,stable(value[key])])) : value;
const equal = (a,b) => JSON.stringify(stable(a))===JSON.stringify(stable(b));
const changeNames={
  createField:'新增字段',createView:'新增视图',createRecords:'新增记录',
  updateTable:'修改表格',updateField:'修改字段',updateView:'修改视图',updateDashboard:'修改仪表盘',updateWidget:'修改组件',
  updateRecords:'修改记录',deleteRecords:'删除记录',deleteField:'删除字段',deleteTable:'删除表格',
};

export function planScope(version) {
  const p=version.plan, catalog=version.catalog??[];
  const name=key=>[...p.tables,...catalog].find(t=>t.key===key)?.title??key;
  const entries=[];
  const add=(id,group,label,value,operation='add',extra={})=>entries.push({id,group,label,value,operation,...extra});
  for(const t of p.tables){
    add('table:'+t.key,'表格',t.title,{title:t.title,description:t.description});
    for(const f of t.fields) add('field:'+t.key+':'+f.key,'字段',t.title+' / '+f.title,f);
    for(const v of t.views) add('view:'+t.key+':'+v.key,'视图',t.title+' / '+v.title,v);
    if(t.records.length) add('records:'+t.key,'模拟记录',t.title+' · '+t.records.length+' 条',t.records);
  }
  for(const r of p.relations) add('relation:'+r.key,'关联',name(r.from)+' / '+r.title,r);
  for(const d of p.dashboards){
    if(!d.targetId) add('dashboard:'+d.key,'仪表盘',d.title,{title:d.title,description:d.description});
    for(const w of d.widgets) add('widget:'+d.key+':'+w.key,'组件',d.title+' / '+w.title,w);
  }
  for(const [i,c] of p.changes.entries()){
    const impact=version.impacts?.[i];
    const resource=c.payload.field?.title??(!c.resourceId?c.payload.title:undefined);
    const target=[impact?.target??name(c.table),resource].filter(Boolean).join(' / ');
    const label=[changeNames[c.tool],target].filter(Boolean).join(' · ');
    add(['change',c.tool,c.table,c.resourceId??resource,c.payload.records?.map(r=>r.id).join(',')].join(':'),'已有应用',label,c.payload,c.tool.startsWith('create')?'add':'change');
  }
  return entries;
}

export function planDiff(current, previous) {
  const next=planScope(current), before=new Map(planScope(previous).map(entry=>[entry.id,entry]));
  const added=[], changed=[], retained=[];
  for(const entry of next){
    const old=before.get(entry.id);
    if(!old) added.push(entry);
    else if(old.label===entry.label&&equal(old.value,entry.value)) retained.push(entry);
    else changed.push({...entry,before:old});
    before.delete(entry.id);
  }
  const info=[];
  if(current.plan.name!==previous.plan.name) info.push(`应用名称由「${previous.plan.name}」调整为「${current.plan.name}」`);
  if(current.plan.generateSamples!==previous.plan.generateSamples) info.push(current.plan.generateSamples?'加入模拟数据':'关闭模拟数据');
  if(!equal(current.plan.goals,previous.plan.goals)||!equal(current.plan.assumptions,previous.plan.assumptions)||current.plan.description!==previous.plan.description) info.push('更新了业务说明、目标或默认值');
  return {added,changed,retained,removed:[...before.values()],info};
}

export function previousValues(change,catalog=[]) {
  if(!change) return undefined;
  const table=catalog.find(t=>t.key===change.table);
  if(change.tool==='updateTable') return table;
  if(change.tool==='updateField') return table?.fields.find(f=>f.id===change.resourceId);
  if(change.tool==='updateView') return table?.views.find(v=>v.id===change.resourceId);
  return undefined;
}
