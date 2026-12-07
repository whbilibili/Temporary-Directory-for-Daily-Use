import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { errorDetail, isolateRuntime, startAttempt } from './evidence.mjs';

const [buildDir,mappingPath]=process.argv.slice(2);
if(!mappingPath) throw Error('用法：capture-purchase-statistics.mjs <APP-003 build 目录> <专项映射 JSON>');
const read=path=>JSON.parse(readFileSync(path,'utf8'));
const report=read(join(buildDir,'report.json'));
const original=read(join(buildDir,'readback.json'));
const mapping=read(mappingPath);
if(report.caseId!=='APP-003'||report.mode!=='live'||report.action!=='build'||report.cohort!=='seed'||
  report.workspaceId!==original.workspaceId||!mapping.copyBaseId||mapping.copyBaseId===original.baseId) {
  throw Error('真实采购运行与独立副本映射不匹配。');
}
const attempt=startAttempt('purchase-statistics-readback');
const result={caseId:report.caseId,runId:report.attempt,actor:'evaluator',workspaceId:report.workspaceId,
  originalBaseId:original.baseId,copyBaseId:mapping.copyBaseId};
let mcp;
try {
  isolateRuntime(join('.data/evaluation',attempt.id));
  const {captureWorkspace}=await import('./platform-state.mjs');
  const {connect,list,idOf}=await import('../server/mcp.mjs');
  const snapshot=await captureWorkspace(report.workspaceId,mapping.copyBaseId,{targetOnly:true,widgetFilters:true});
  attempt.json('copy-readback.json',snapshot);
  const copy=snapshot.bases[0]?.data;
  const orderTable=copy?.tables.find(table=>table.id===mapping.ordersTableId);
  const supplierTable=copy?.tables.find(table=>table.id===mapping.supplierTableId);
  const linkField=orderTable?.fields.find(field=>field.id===mapping.supplierLinkFieldId);
  if(!orderTable||!supplierTable||!supplierTable.fields.some(field=>field.title===mapping.supplierNameField)||
    !['LinkToAnotherRecord','Links'].includes(linkField?.type)||linkField.options?.related_table_id!==supplierTable.id) {
    throw Error('订单表的实际供应商关系与映射不一致。');
  }
  mcp=await connect('live');
  const links=[];
  for(const row of orderTable.rows) {
    const linked=await mcp.call('listLinkedRecords',{baseId:mapping.copyBaseId,tableId:orderTable.id,fieldId:linkField.id,recordId:row.id});
    const items=linked.record!==undefined?(linked.record?[linked.record]:[]):list(linked,'records');
    const supplier=items.length===1?supplierTable.rows.find(item=>item.id===idOf(items[0])):undefined;
    if(!supplier) throw Error('采购订单没有唯一且可回读的供应商关联。');
    links.push({orderId:row.id,supplier:supplier.fields[mapping.supplierNameField]});
  }
  attempt.json('copy-evidence.json',{...mapping,originalRunId:report.attempt,originalBaseId:original.baseId,links});
  result.status='observed';
} catch(error) {
  result.status='error';
  result.error=errorDetail(error);
  process.exitCode=1;
} finally {
  await mcp?.close().catch(error=>attempt.event('close_error',errorDetail(error)));
  attempt.json('capture.json',result);
  attempt.event('finished',{status:result.status});
  console.log(JSON.stringify(result));
}
