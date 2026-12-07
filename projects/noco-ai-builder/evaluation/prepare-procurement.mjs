import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { parseArgs, isDeepStrictEqual } from 'node:util';
import { errorDetail, isolateRuntime, startAttempt } from './evidence.mjs';

const {values}=parseArgs({options:{workspace:{type:'string'},apply:{type:'boolean'}}});
const fixture=JSON.parse(readFileSync(new URL('./fixtures/modify-003-procurement.json',import.meta.url),'utf8'));
if(!values.workspace) throw Error('请指定 --workspace ID。');
if(!values.apply) console.log(JSON.stringify({...fixture,workspaceId:values.workspace},null,2));
else await provision();

async function provision() {
  const attempt=startAttempt('fixture-procurement');
  const report={actor:'environment_manager',caseId:fixture.caseId,workspaceId:values.workspace,title:fixture.title};
  let mcp;
  try {
    isolateRuntime(join('.data/evaluation',attempt.id));
    const {connect,readWorkspace,authorizeAdapter,list,idOf}=await import('../server/mcp.mjs');
    mcp=await connect('live',{refreshTools:true});
    const {workspaces}=await readWorkspace(mcp);
    if(!workspaces.some(w=>w.id===values.workspace)) throw Error('指定评测空间不可访问。');
    const required=['listBases','createBase','createTable','listFields','createField','createRecords','linkRecords',
      'listLinkedRecords','createDashboard','createWidget','getWidgetData','getBaseSchema','countRecords','queryRecords'];
    const missing=required.filter(name=>!mcp.tools.some(tool=>tool.name===name));
    if(missing.length) throw Error('采购夹具缺少工具：'+missing.join('、'));
    const bases=async()=>list(await mcp.call('listBases',{workspaceId:values.workspace}),'bases');
    const initial=await bases();
    if(initial.some(base=>base.title===fixture.title)) throw Error('存在同名应用，需要使用新评测空间或核对该应用归属。');
    const writer=authorizeAdapter(mcp);
    async function write(tool,args) {
      attempt.event('fixture_request',{tool,args});
      const result=await writer.call(tool,args);
      attempt.event('fixture_response',{tool,id:idOf(result),recordCount:result.records?.length});
      return result;
    }
    function resourceId(resource) {
      const id=idOf(resource);
      if(!id) throw Error('夹具资源未返回 ID。');
      return id;
    }
    const baseId=resourceId(await write('createBase',{workspaceId:values.workspace,title:fixture.title,
      description:'MODIFY-003 合成采购评测夹具'}));
    report.baseId=baseId;
    if(initial.some(base=>idOf(base)===baseId)||!(await bases()).some(base=>idOf(base)===baseId&&base.title===fixture.title)) {
      throw Error('未在指定测试空间读回新采购应用。');
    }
    const field=(title,type='SingleLineText',options)=>({title,type,...(options&&{options})});
    const choices=labels=>({choices:labels.map(title=>({title}))});
    const supplierTable=resourceId(await write('createTable',{baseId,title:'供应商',fields:[field('供应商名称')]}));
    const ordersTable=resourceId(await write('createTable',{baseId,title:'采购订单',fields:[
      field('订单编号'),field('供应商名称','SingleSelect',choices(fixture.suppliers)),
      field('采购金额','Number'),field('状态','SingleSelect',choices(['有效','已取消'])),field('采购月份'),
    ]}));
    report.tableIds={supplierTable,ordersTable};
    const link=resourceId(await write('createField',{baseId,tableId:ordersTable,field:field('供应商','LinkToAnotherRecord',
      {relation_type:'mo',related_table_id:supplierTable})}));
    async function rows(tableId,values,primary) {
      const created=list(await write('createRecords',{baseId,tableId,records:values.map(fields=>({fields})),
        returnFields:[primary]}),'records');
      const byTitle=new Map(created.map(row=>[row.fields?.[primary],idOf(row)]));
      if(byTitle.size!==values.length||values.some(value=>byTitle.get(value[primary])==null)) throw Error('采购夹具行 ID 不完整。');
      return byTitle;
    }
    const suppliers=await rows(supplierTable,fixture.suppliers.map(name=>({供应商名称:name})),'供应商名称');
    const orderIds=await rows(ordersTable,fixture.orders.map(order=>({
      订单编号:order.id,供应商名称:order.supplier,采购金额:order.amount,状态:order.status,采购月份:order.month,
    })),'订单编号');
    const records=fixture.orders.map(order=>({id:orderIds.get(order.id),links:[{id:suppliers.get(order.supplier)}]}));
    await write('linkRecords',{baseId,tableId:ordersTable,fieldId:link,records});
    const verifiedLinks=[];
    for(const record of records) {
      const result=await mcp.call('listLinkedRecords',{baseId,tableId:ordersTable,fieldId:link,recordId:record.id});
      const linked=result.record!==undefined?(result.record?[result.record]:[]):list(result,'records');
      verifiedLinks.push({orderId:record.id,actual:linked.map(idOf),expected:record.links.map(item=>item.id)});
    }
    attempt.json('relationship-readback.json',verifiedLinks);
    if(verifiedLinks.some(row=>!isDeepStrictEqual(row.actual,row.expected))) throw Error('采购订单供应商关联回读不一致。');
    const fields=list(await mcp.call('listFields',{baseId,tableId:ordersTable}),'fields');
    const month=resourceId(fields.find(f=>f.title==='采购月份'));
    const amount=resourceId(fields.find(f=>f.title==='采购金额'));
    const dashboardId=resourceId(await write('createDashboard',{baseId,title:fixture.dashboard}));
    const widgetId=resourceId(await write('createWidget',{baseId,dashboardId,title:fixture.monthlyWidget,type:'chart',
      table_id:ordersTable,options:{chart_type:'bar',data_source:'table',data:{
        x_axis:{field_id:month},y_axis:{fields:[{field_id:amount,aggregation:'sum'}]},
      }}}));
    report.dashboard={dashboardId,widgetId};
    await mcp.close();
    mcp=undefined;
    const {captureWorkspace}=await import('./platform-state.mjs');
    const observed=await captureWorkspace(values.workspace,baseId,{targetOnly:true});
    attempt.json('fixture-readback.json',observed);
    const {checkProcurementFixture}=await import('./procurement-validator.mjs');
    if(!checkProcurementFixture(observed.bases[0]?.data,fixture)) {
      throw Error('采购订单或原月度金额图表回读不一致。');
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
