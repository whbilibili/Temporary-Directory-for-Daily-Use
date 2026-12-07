import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {parseArgs} from 'node:util';
import {errorDetail,isolateRuntime,startAttempt} from './evidence.mjs';

const {values}=parseArgs({options:{workspace:{type:'string'},case:{type:'string'},label:{type:'string'},apply:{type:'boolean'}}});
const fixture=JSON.parse(readFileSync(new URL('./fixtures/project-management.json',import.meta.url),'utf8'));
if(!values.workspace || !fixture.caseIds.includes(values.case) || !/^[A-Za-z0-9-]{1,28}$/.test(values.label??'')) {
  throw Error('请指定 --workspace ID、--case MODIFY-002 或 RECOVERY-001 和 --label。');
}
const title=values.case==='RECOVERY-001'?'项目管理':'ABS Eval MODIFY-002 Projects '+values.label;
if(!values.apply) console.log(JSON.stringify({...fixture,caseId:values.case,title,workspaceId:values.workspace},null,2));
else await provision();

async function provision() {
  const attempt=startAttempt('fixture-project');
  const report={actor:'environment_manager',caseId:values.case,workspaceId:values.workspace,title,label:values.label};
  let mcp;
  try {
    isolateRuntime(join('.data/evaluation',attempt.id));
    const {connect,readWorkspace,authorizeAdapter,list,idOf}=await import('../server/mcp.mjs');
    mcp=await connect('live',{refreshTools:true});
    const {workspaces}=await readWorkspace(mcp);
    if(!workspaces.some(w=>w.id===values.workspace)) throw Error('未读到指定的测试空间。');
    const required=['listBases','createBase','createTable','createField','createRecords','linkRecords','listLinkedRecords',
      'createDashboard','createWidget','getWidgetData','getBaseSchema','countRecords','queryRecords'];
    const missing=required.filter(name=>!mcp.tools.some(tool=>tool.name===name));
    if(missing.length) throw Error('项目夹具缺少工具：'+missing.join('、'));
    const bases=async()=>list(await mcp.call('listBases',{workspaceId:values.workspace}),'bases');
    const original=await bases();
    if(original.some(base=>base.title===title)) throw Error('存在同名应用，需要使用新评测空间或核对该应用归属。');
    const writer=authorizeAdapter(mcp);
    async function write(tool,args) {
      attempt.event('fixture_request',{tool,args});
      const result=await writer.call(tool,args);
      attempt.event('fixture_response',{tool,id:idOf(result),recordCount:result.records?.length});
      return result;
    }
    const requested={workspaceId:values.workspace,title,description:'合成项目评测夹具'};
    if(mcp.tools.find(tool=>tool.name==='createBase')?.inputSchema?.properties?.idempotency_key) {
      requested.idempotency_key='ABS-PROJECT-FIXTURE-'+attempt.id;
    }
    const baseId=idOf(await write('createBase',requested));
    if(!baseId||original.some(base=>idOf(base)===baseId)) throw Error('新夹具应用 ID 无法确认。');
    report.baseId=baseId;
    if(!(await bases()).some(base=>idOf(base)===baseId&&base.title===title)) throw Error('未在指定测试空间读回新项目应用。');
    const {projects,tasks}=fixture.tables;
    async function makeTable(template) {
      const tableId=idOf(await write('createTable',{baseId,title:template.title,fields:template.fields}));
      if(!tableId) throw Error('表格未返回 ID。');
      return tableId;
    }
    const projectTableId=await makeTable(projects),taskTableId=await makeTable(tasks);
    report.tableIds={projects:projectTableId,tasks:taskTableId};
    const linkFieldId=idOf(await write('createField',{baseId,tableId:taskTableId,field:{
      title:fixture.relationship,type:'LinkToAnotherRecord',options:{relation_type:'mo',related_table_id:projectTableId},
    }}));
    if(!linkFieldId) throw Error('关联字段未返回 ID。');
    async function makeRows(tableId,fields,nameKey) {
      const result=list(await write('createRecords',{baseId,tableId,records:fields.map(values=>({fields:values})),
        returnFields:[nameKey]}),'records');
      if(result.length!==fields.length) throw Error('写入记录的返回数量不符。');
      const byName=new Map(result.map(row=>[row.fields?.[nameKey],idOf(row)]));
      if(fields.some(row=>byName.get(row[nameKey])==null)) throw Error('夹具记录缺少实际 ID。');
      return byName;
    }
    const projectIds=await makeRows(projectTableId,projects.records.map(name=>({项目名称:name})),'项目名称');
    const taskIds=await makeRows(taskTableId,tasks.records.map(task=>({任务名称:task.title,任务状态:task.status})),'任务名称');
    const records=tasks.records.map(task=>({id:taskIds.get(task.title),links:[{id:projectIds.get(task.project)}]}));
    await write('linkRecords',{baseId,tableId:taskTableId,fieldId:linkFieldId,records});
    const verifiedLinks=[];
    for(const record of records) {
      const result=await mcp.call('listLinkedRecords',{baseId,tableId:taskTableId,fieldId:linkFieldId,recordId:record.id});
      const linked=result.record!==undefined?(result.record?[result.record]:[]):list(result,'records');
      verifiedLinks.push({taskId:record.id,projectIds:linked.map(idOf),expected:record.links[0].id});
    }
    attempt.json('relationship-readback.json',verifiedLinks);
    if(verifiedLinks.some(row=>row.projectIds.length!==1||row.projectIds[0]!==row.expected)) throw Error('项目任务关联回读不一致。');
    const dashboardId=idOf(await write('createDashboard',{baseId,title:fixture.dashboard.title}));
    if(!dashboardId) throw Error('仪表盘未返回 ID。');
    const widgetId=idOf(await write('createWidget',{baseId,dashboardId,title:fixture.dashboard.widgetTitle,
      type:'metric',table_id:taskTableId,options:{data_source:'table',metric:{type:'count',aggregation:'count'}}}));
    if(!widgetId) throw Error('组件未返回 ID。');
    report.dashboard={dashboardId,widgetId};
    await mcp.close();
    mcp=undefined;
    const {captureWorkspace}=await import('./platform-state.mjs');
    const observed=await captureWorkspace(values.workspace,baseId,{targetOnly:true});
    attempt.json('fixture-readback.json',observed);
    const state=observed.bases[0]?.data;
    const widget=state?.dashboards.find(d=>d.id===dashboardId)?.widgets.find(w=>w.id===widgetId);
    if(state?.tables.length!==2 || state.tables.find(t=>t.id===projectTableId)?.recordCount!==3 ||
      state.tables.find(t=>t.id===taskTableId)?.recordCount!==6 || widget?.observedData?.data!==6) {
      throw Error('项目、任务记录或图表统计回读不一致。');
    }
    report.status='ready';
  } catch(error) {
    report.status='error';
    report.error=errorDetail(error);
    process.exitCode=1;
  } finally {
    await mcp?.close().catch(error=>attempt.event('close_error',errorDetail(error)));
    attempt.json('fixture.json',report);
    attempt.event('finished',{status:report.status});
    console.log(JSON.stringify(report));
  }
}
