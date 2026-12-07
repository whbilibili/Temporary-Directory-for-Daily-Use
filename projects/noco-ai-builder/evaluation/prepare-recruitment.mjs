import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {parseArgs} from 'node:util';
import {startAttempt, isolateRuntime, errorDetail} from './evidence.mjs';

const {values}=parseArgs({options:{workspace:{type:'string'},label:{type:'string'},apply:{type:'boolean'},case:{type:'string'}}});
const caseId=values.case??'MODIFY-004';
if(!values.workspace||!['MODIFY-001','MODIFY-004'].includes(caseId)||!/^[A-Za-z0-9-]{1,28}$/.test(values.label??'')) {
  throw Error('请指定 --workspace ID、唯一的 --label 以及有效的招聘用例。');
}
const recruitment=JSON.parse(readFileSync(new URL('./fixtures/modify-004-recruitment.json',import.meta.url),'utf8'));
const salaryOnly=caseId==='MODIFY-001';
const fixture=salaryOnly?{
  case_id:caseId,source:'04-A-黄金种子测试用例第二批.md · MODIFY-001 前置环境',
  target:'团队招聘管理',tables:recruitment.tables.filter(table=>table.title!=='面试记录'),
  relations:recruitment.relations.filter(relation=>relation.title==='应聘岗位'),
  candidates:recruitment.candidates.map((candidate,index)=>({...candidate,contact:`candidate-${index+1}@example.invalid`})),
}:recruitment;
if(!values.apply) console.log(JSON.stringify({...fixture,workspaceId:values.workspace,label:values.label},null,2));
else await provision();

async function provision() {
  const attempt=startAttempt('fixture-recruitment');
  const result={actor:'environment_manager',caseId,workspaceId:values.workspace,label:values.label,resources:[]};
  let mcp;
  try {
    isolateRuntime(join('.data/evaluation',attempt.id));
    const {connect,readWorkspace,authorizeAdapter,list,idOf}=await import('../server/mcp.mjs');
    mcp=await connect('live',{refreshTools:true});
    const identity=await readWorkspace(mcp);
    if (!identity.workspaces.some(w=>w.id===values.workspace)) throw Error('指定评测空间不可访问。');
    const need=['createBase','createTable','createField','createRecords','linkRecords','listLinkedRecords',
      'listBases','getBaseSchema','countRecords','queryRecords'];
    if(fixture.dashboard) need.push('createDashboard','createWidget','listFields');
    if(need.some(name=>!mcp.tools.some(t=>t.name===name))) throw Error('招聘夹具所需的 MCP 工具不完整。');
    const titles=salaryOnly?[fixture.target]:[fixture.target,fixture.protected].map(title=>title+' '+values.label);
    const existing=list(await mcp.call('listBases',{workspaceId:values.workspace}),'bases');
    if(existing.some(base=>titles.includes(base.title))) throw Error('标签已使用，保留原夹具。');
    const writer=authorizeAdapter(mcp);
    async function write(name,args) {
      attempt.event('fixture_request',{actor:result.actor,tool:name,args});
      const output=await writer.call(name,args);
      attempt.event('fixture_response',{actor:result.actor,tool:name,id:idOf(output)});
      return output;
    }
    for (const [index,title] of titles.entries()) {
      const created=await write('createBase',{workspaceId:values.workspace,title,
        description:'ABS 合成招聘评测夹具',idempotency_key:'abs-recruitment-'+caseId+'-'+values.label+'-'+index});
      const baseId=idOf(created);
      if(!baseId || existing.some(b=>idOf(b)===baseId)) throw Error('无法核验新夹具归属。');
      const inventory=list(await mcp.call('listBases',{workspaceId:values.workspace}),'bases');
      if(!inventory.some(b=>idOf(b)===baseId&&b.title===title)) throw Error('夹具不在目标空间。');
      result.resources.push({baseId,title,role:index===0?'target':'protected'});
      const tables=new Map();
      for (const t of fixture.tables) {
        const created=await write('createTable',{baseId,...t});
        if(!idOf(created)) throw Error('夹具表格未返回 ID。');
        tables.set(t.title,idOf(created));
      }
      const relations=new Map();
      for (const relation of fixture.relations) {
        const field=await write('createField',{baseId,tableId:tables.get(relation.table),field:{title:relation.title,
          type:'LinkToAnotherRecord',options:{relation_type:relation.type,related_table_id:tables.get(relation.relatedTable)}}});
        relations.set(relation.title,idOf(field));
      }
      const jobs=[...new Set(fixture.candidates.map(c=>c.job))];
      const jobRows=list(await write('createRecords',{baseId,tableId:tables.get('招聘岗位'),
        records:jobs.map(job=>({fields:{岗位名称:job,招聘人数:2,岗位状态:'招聘中'}})),returnFields:['岗位名称']}),'records');
      const candidates=list(await write('createRecords',{baseId,tableId:tables.get('候选人'),records:fixture.candidates.map(candidate=>
        ({fields:{姓名:candidate.name,简历来源:candidate.source,招聘阶段:candidate.stage,
          ...(candidate.contact&&{联系方式:candidate.contact})}})),returnFields:['姓名']}),'records');
      if (jobRows.length!==jobs.length || candidates.length!==fixture.candidates.length) throw Error('招聘夹具记录回读数量不符。');
      const jobByName=new Map(jobRows.map(row=>[row.fields?.岗位名称,idOf(row)]));
      const candidateByName=new Map(candidates.map(row=>[row.fields?.姓名,idOf(row)]));
      const candidateLinks=fixture.candidates.map(candidate=>({id:candidateByName.get(candidate.name),links:[{id:jobByName.get(candidate.job)}]}));
      if(candidateLinks.some(row=>row.id==null||row.links[0].id==null)) throw Error('夹具人员或岗位真实 ID 缺失。');
      const source={baseId,tableId:tables.get('候选人'),fieldId:relations.get('应聘岗位')};
      await write('linkRecords',{...source,records:candidateLinks});
      const verified=[];
      for(const row of candidateLinks) {
        const linked=await mcp.call('listLinkedRecords',{...source,recordId:row.id});
        const records=linked.record!==undefined?(linked.record?[linked.record]:[]):list(linked,'records');
        verified.push({candidateId:row.id,actual:records.map(idOf),expected:row.links[0].id});
      }
      attempt.json(result.resources.at(-1).role+'-relationship-readback.json',verified);
      if(verified.some(row=>row.actual.length!==1||row.actual[0]!==row.expected)) throw Error('招聘岗位关联回读不一致。');
      if(!fixture.dashboard) continue;
      const dashboard=await write('createDashboard',{baseId,title:fixture.dashboard.title});
      const fieldList=list(await mcp.call('listFields',{baseId,tableId:tables.get('候选人')}),'fields');
      const fieldId=idOf(fieldList.find(field=>field.title==='招聘阶段'));
      if(!fieldId || !idOf(dashboard)) throw Error('招聘图表的维度或仪表盘未读回。');
      for (const widget of fixture.dashboard.widgets) {
        const options=widget.type==='metric' ? {data_source:'table',metric:{type:'count',aggregation:'count'}} :
          {chart_type:'bar',data_source:'table',data:{x_axis:{field_id:fieldId},y_axis:{fields:[{field_id:fieldId,aggregation:'count'}]}}};
        await write('createWidget',{baseId,dashboardId:idOf(dashboard),title:widget.title,type:widget.type==='metric'?'metric':'chart',
          table_id:tables.get('候选人'),options});
      }
    }
    await mcp.close();
    mcp=undefined;
    const {captureWorkspace}=await import('./platform-state.mjs');
    for (const entry of result.resources) {
      const observed=await captureWorkspace(values.workspace,entry.baseId,{targetOnly:true});
      attempt.json(entry.role+'-snapshot.json',observed);
      const candidates=observed.bases[0]?.data?.tables.find(table=>table.title==='候选人');
      const byName=new Map(candidates?.rows.map(row=>[row.fields['姓名'],row.fields]));
      if(byName.size!==fixture.candidates.length||fixture.candidates.some(candidate=>{
        const actual=byName.get(candidate.name);
        return actual?.招聘阶段!==candidate.stage||actual?.简历来源!==candidate.source||
          (candidate.contact&&actual?.联系方式!==candidate.contact);
      })) throw Error('招聘候选人历史记录未完整回读。');
    }
    result.status='ready';
  } catch(error) {
    result.error=errorDetail(error);
    result.status='error';
    process.exitCode=1;
  } finally {
    await mcp?.close().catch(error=>attempt.event('close_error',errorDetail(error)));
    attempt.json('fixture.json',result);
    attempt.event('finished',{status:result.status});
    console.log(JSON.stringify(result));
  }
}
