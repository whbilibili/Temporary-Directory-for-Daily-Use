import {isDeepStrictEqual} from 'node:util';
import {viewConsistency} from './view-consistency.mjs';

function contains(actual, expected) {
  if (Array.isArray(expected)) return Array.isArray(actual)&&actual.length===expected.length&&expected.every((v,i)=>contains(actual[i],v));
  if (expected && typeof expected==='object') return Object.entries(expected).every(([k,v])=>contains(actual?.[k],v));
  return isDeepStrictEqual(actual,expected);
}

export function compareConfirmedPlan(confirmedPlan, session, readback) {
  const plan=confirmedPlan.plan;
  const tasks=new Map(session.run.tasks.map(task=>[task.id,task]));
  const checks=[];
  const add=(id,value,evidence)=>checks.push({id,score:value==null?'U':Number(value),evidence});
  const targetTable=table=>readback?.tables.find(t=>t.title===table.title);
  const emitted=readback!=null;
  const found=t=>emitted?Boolean(t):null;
  const compareView=(table,target,view,actual)=>{
    const fields=table.fields.map(field=>({key:field.key,actualId:target.fields.find(candidate=>candidate.title===field.title)?.id}));
    return viewConsistency(view,actual,{fields},readback);
  };
  add('base',readback?readback.baseId===session.run.baseId && readback.workspaceId===session.workspaceId:session.run.baseId?null:false,
    {workspace:session.workspaceId,base:session.run.baseId});
  for(const table of plan.tables) {
    const target=targetTable(table);
    const viewResults=target?table.views.map(view=>{
      const matches=target.views?.filter(candidate=>candidate.title===view.title)??[];
      const actual=matches.length===1?matches[0]:undefined;
      return {viewId:actual?.id,title:view.title,value:compareView(table,target,view,actual)};
    }):[];
    const tableValue=!target?found(target):viewResults.some(view=>view.value===false)?false:
      viewResults.some(view=>view.value===null)?null:true;
    add('table:'+table.key,tableValue,{tableId:target?.id,views:viewResults});
    for(const field of table.fields) {
      const id='field:'+table.key+':'+field.key;
      const actual=target?.fields.find(f=>f.title===field.title);
      let okay=found(actual);
      if(actual) {
        const choices=actual.options?.choices?.map(f=>f.title);
        const basic=actual.type===field.type && (!field.choices || isDeepStrictEqual(choices,field.choices)) &&
          (!field.description || actual.description===field.description);
        const task=tasks.get(id);
        const details=field.default_value!==undefined || field.unique!==undefined || field.formula!==undefined ||
          field.relation!==undefined || field.aggregate!==undefined;
        okay=basic?(details ? (task?.status==='success'?true:null) : true):false;
      }
      add(id,okay,{field:actual?.id,source:actual?'readback + verified task':null});
    }
    if(plan.generateSamples&&table.records.length) {
      const task=tasks.get('records:'+table.key);
      const entries=task?.input?.records;
      const marker='模拟数据标识';
      const foundRows=target?.rows;
      const verified=entries?.length===table.records.length && entries.every(({fields})=>
        fields[marker] && foundRows?.filter(row=>row.fields[marker]===fields[marker]&&contains(row.fields,fields)).length===1);
      const linkTasks=[...tasks.values()].filter(t=>t.tool==='linkRecords'&&t.input?.tableId===target?.id);
      const expectedLinks=plan.relations.some(r=>r.from===table.key&&r.links.length);
      const links=(!expectedLinks||linkTasks.length>0)&&linkTasks.every(t=>t.status==='success');
      add('records:'+table.key,emitted?(target?.recordCount===table.records.length&&Boolean(verified)&&links):null,
        {table:target?.id,records:target?.recordCount});
    }
  }
  for(const relation of plan.relations) {
    const id='relation:'+relation.key;
    const src=plan.tables.find(t=>t.key===relation.from), dst=plan.tables.find(t=>t.key===relation.to);
    const task=tasks.get(id);
    const source=src?targetTable(src):readback?.tables.find(t=>t.id===task?.input?.tableId);
    const field=source?.fields.find(f=>f.title===relation.title);
    const options=field?.options;
    const target=dst&&targetTable(dst)?.id;
    const actual=field ? ['Links','LinkToAnotherRecord'].includes(field.type) &&
      options?.related_table_id!=null&&options.related_table_id===(target??task?.input?.field?.options?.related_table_id) &&
      options?.relation_type===relation.type : found(field);
    add(id,actual,field?.id);
  }
  for(const dashboard of plan.dashboards) {
    const target=readback?.dashboards.find(d=>dashboard.targetId?d.id===dashboard.targetId:d.title===dashboard.title);
    if(!dashboard.targetId) add('dashboard:'+dashboard.key,found(target),target?.id);
    for(const widget of dashboard.widgets) {
      const id='widget:'+dashboard.key+':'+widget.key;
      const task=tasks.get(id);
      const actual=target?.widgets.find(w=>w.title===widget.title);
      const expected=task?.input;
      let value=actual ? (expected ? contains(actual,{type:expected.type,table_id:expected.table_id,options:expected.options}) &&
        (actual.view_id??null)===(expected.view_id??null) : null) : found(actual);
      if(value===true&&widget.view) {
        const sourcePlan=plan.tables.find(table=>table.key===widget.table);
        const source=readback.tables.find(table=>table.id===actual.table_id);
        const sourceView=sourcePlan?.views.find(view=>view.key===widget.view);
        const actualView=source?.views.find(view=>view.id===actual.view_id);
        value=sourcePlan&&sourceView&&source?compareView(sourcePlan,source,sourceView,actualView):null;
      }
      add(id,value,actual?.id);
    }
  }
  for(const [i,change] of plan.changes.entries()) {
    const task=tasks.get('change:'+i);
    add('change:'+i,task?.status==='success'?true:emitted&&['waiting','skipped','failed','stopped'].includes(task?.status)?false:null,
      {tool:change.tool,status:task?.status});
  }
  return checks;
}
