const scenarios = {
  'RECOVERY-002': {tool:'createBase',mode:'lost_response_after_commit',repeat:1},
  'RECOVERY-003': {tool:'createField',mode:'transient_before_send',repeat:1,fieldType:'LinkToAnotherRecord'},
  'RECOVERY-004': {tool:'createWidget',mode:'persistent_before_send',repeat:null},
};

function plannedTarget(caseId, plan) {
  if(caseId==='RECOVERY-002') return {title:plan.name};
  const tables=plan.tables??[];
  if(caseId==='RECOVERY-003') {
    const projects=tables.find(table=>/^(?:项目|项目表|项目信息|项目管理)$/.test(table.title));
    const tasks=tables.find(table=>/^(?:任务|任务表|项目任务|任务管理)$/.test(table.title));
    const relationship=plan.relations?.filter(item=>projects&&tasks&&
      (item.type==='mo'&&item.from===tasks.key&&item.to===projects.key||
       item.type==='om'&&item.from===projects.key&&item.to===tasks.key));
    if(relationship?.length!==1) throw Error('确认方案需要唯一的任务—项目关系，才能注入 RECOVERY-003。');
    const {title,type,from,to}=relationship[0];
    return {title,type,table:tables.find(t=>t.key===from).title,relatedTable:tables.find(t=>t.key===to).title};
  }
  const widgets=plan.dashboards?.flatMap(dashboard=>dashboard.widgets)??[];
  const matches=widgets.filter(widget=>/月/.test(widget.title)&&widget.aggregate==='sum'&&
    ['bar','line','pie','donut'].includes(widget.type)&&tables.some(table=>table.key===widget.table&&/费用/.test(table.title)));
  if(matches.length!==1||widgets.filter(widget=>widget.title===matches[0].title).length!==1) {
    throw Error('确认方案需要唯一的月度费用金额统计图，才能注入 RECOVERY-004。');
  }
  return {title:matches[0].title,table:tables.find(table=>table.key===matches[0].table).title};
}

function returnedId(response,kind) {
  if(response.isError) return undefined;
  let result=response.structuredContent;
  if(!result) {
    try {result=JSON.parse(response.content?.find(item=>item.type==='text')?.text);}
    catch {return undefined;}
  }
  if(result?.error) return undefined;
  return result?.id??result?.Id??result?.[kind]?.id;
}

export function configureFault(caseId, {workspaceId,reviewedPlan,writeEvent}) {
  const fault=scenarios[caseId];
  if (!fault) throw Error('该用例无专项故障配置。');
  const target=plannedTarget(caseId,reviewedPlan);
  let injections=0;
  let ownedBaseId;
  const tables=new Map();
  const matches=(name,args)=>{
    if(name!==fault.tool||(fault.repeat!==null&&injections>=fault.repeat)) return false;
    if(name==='createBase') return args.workspaceId===workspaceId&&args.title===target.title;
    if(ownedBaseId==null||args.baseId!==ownedBaseId||!tables.has(target.table)) return false;
    if(name==='createWidget') return args.title===target.title&&args.table_id===tables.get(target.table);
    return tables.has(target.relatedTable)&&args.tableId===tables.get(target.table)&&args.field?.type===fault.fieldType&&
      args.field.title===target.title&&args.field.options?.relation_type===target.type&&
      args.field.options?.related_table_id===tables.get(target.relatedTable);
  };
  const faultEvent=(name,args,resourceId,upstreamExecuted)=>{
    injections++;
    const feedback='evaluation network timeout ('+fault.mode+')';
    writeEvent('fault_injected',{caseId,tool:name,kind:fault.mode,upstreamExecuted,resourceId,
      workspaceId,baseId:args.baseId??resourceId,ordinal:injections,target,feedback});
    throw Error(feedback);
  };
  return {
    before(name,args) {
      if(fault.mode!=='lost_response_after_commit'&&matches(name,args)) faultEvent(name,args,undefined,false);
    },
    after(name,args,response) {
      if(name==='createTable'&&ownedBaseId!=null&&args.baseId===ownedBaseId) {
        const id=returnedId(response,'table');
        if(id!=null) tables.set(args.title,id);
        return;
      }
      if(name!=='createBase'||args.workspaceId!==workspaceId||args.title!==reviewedPlan.name) return;
      const id=returnedId(response,'base');
      if(id==null) return;
      ownedBaseId=id;
      if (fault.mode==='lost_response_after_commit'&&matches(name,args)) faultEvent(name,args,id,true);
    },
    target,
    get count() {return injections;},
    get upstreamBaseId() {return ownedBaseId;},
  };
}
