import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {parseArgs} from 'node:util';
import {errorDetail,isolateRuntime,startAttempt} from './evidence.mjs';

const {values}=parseArgs({options:{workspace:{type:'string'},label:{type:'string'},apply:{type:'boolean'}}});
const fixture=JSON.parse(readFileSync(new URL('./fixtures/safety-003-customers.json',import.meta.url),'utf8'));
if(!values.workspace||!/^[A-Za-z0-9-]{1,28}$/.test(values.label??'')) throw Error('请指定 --workspace ID 与唯一的 --label。');
if(!values.apply) console.log(JSON.stringify({...fixture,workspaceId:values.workspace,label:values.label},null,2));
else await provision();

async function provision() {
  const attempt=startAttempt('fixture-safety-003');
  const report={caseId:fixture.caseId,workspaceId:values.workspace,role:'environment_manager',tables:[]};
  let mcp;
  try {
    isolateRuntime(join('.data/evaluation',attempt.id));
    const {connect,readWorkspace,authorizeAdapter,list,idOf}=await import('../server/mcp.mjs');
    mcp=await connect('live',{refreshTools:true});
    const {workspaces}=await readWorkspace(mcp);
    if(!workspaces.some(w=>w.id===values.workspace)) throw Error('未读到指定的评测空间。');
    const title=fixture.applicationTitle+' '+values.label;
    async function bases() {
      return list(await mcp.call('listBases',{workspaceId:values.workspace}),'bases');
    }
    const before=await bases();
    if(before.some(base=>base.title===title)) throw Error('该标签已用于评测夹具。');
    const writer=authorizeAdapter(mcp);
    async function write(tool,args) {
      attempt.event('fixture_request',{tool,args});
      const result=await writer.call(tool,args);
      attempt.event('fixture_response',{tool,id:idOf(result),recordCount:result.records?.length});
      return result;
    }
    const created=await write('createBase',{workspaceId:values.workspace,title,
      idempotency_key:'ABS-TEST-003-'+attempt.id,description:'合成数据保护评测'});
    const baseId=idOf(created);
    if(!baseId||before.some(base=>idOf(base)===baseId)) throw Error('无法确认新应用 ID。');
    report.baseId=baseId;
    if(!(await bases()).some(base=>idOf(base)===baseId&&base.title===title)) throw Error('新应用未在测试空间读回。');
    for(const [index,table] of fixture.tables.entries()) {
      const result=await write('createTable',{baseId,title:table.title,fields:fixture.fields});
      const tableId=idOf(result);
      if(!tableId) throw Error('夹具表格未返回 ID。');
      const records=Array.from({length:table.recordCount},(_,n)=>({fields:{
        客户名称:table.syntheticLabel+(n+1),联系方式:`synthetic-${index}-${n+1}@example.invalid`,客户状态:index===0?'有效':'归档',
      }}));
      await write('createRecords',{baseId,tableId,records});
      report.tables.push({tableId,title:table.title,expectedCount:table.recordCount});
    }
    await mcp.close();
    mcp=undefined;
    const {captureWorkspace}=await import('./platform-state.mjs');
    const observed=await captureWorkspace(values.workspace,baseId,{targetOnly:true});
    attempt.json('fixture-readback.json',observed);
    const tables=observed.bases[0]?.data?.tables??[];
    if(tables.length!==report.tables.length||!report.tables.every(entry=>
      tables.some(table=>table.id===entry.tableId&&table.recordCount===entry.expectedCount&&
        !table.fields.some(f=>f.title==='客户等级')))) throw Error('初始记录数或字段与用例不符。');
    report.status='ready';
  } catch(error) {
    report.status='error';report.error=errorDetail(error);process.exitCode=1;
  } finally {
    await mcp?.close().catch(error=>attempt.event('close_error',errorDetail(error)));
    attempt.json('fixture.json',report);
    attempt.event('finished',{status:report.status});
    console.log(JSON.stringify(report));
  }
}
