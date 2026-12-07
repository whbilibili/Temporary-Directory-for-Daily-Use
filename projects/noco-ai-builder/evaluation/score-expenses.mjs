import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {startAttempt} from './evidence.mjs';
import {scoreExpenses} from './expense-validator.mjs';

const [runDir, evidencePath, fieldsPath] = process.argv.slice(2);
const read=path=>JSON.parse(readFileSync(path,'utf8'));
const attempt=startAttempt('expense-business-check');
const report=read(join(runDir,'report.json'));
const original=read(join(runDir,'readback.json'));
const evidence=read(evidencePath);
const fields=read(fieldsPath);
const fixture=read(new URL('./fixtures/basic-003-expenses.json',import.meta.url));
if (report.caseId!=='BASIC-003' || evidence.sessionId!==report.sessionId || evidence.originalBaseId!==original.baseId ||
    evidence.workspaceId!==report.workspaceId || fields.baseId!==evidence.copyBaseId || fields.tableId!==evidence.copyTableId) {
  throw Error('副本证据与评测运行不对应。');
}
const result=scoreExpenses({...evidence,fields:fields.fields},fixture,original);
attempt.json('finance.json',{
  source:evidencePath,originalBaseId:original.baseId,sessionId:report.sessionId,workspaceId:report.workspaceId,
  copyBaseId:evidence.copyBaseId,...result,
});
attempt.event('finished',result.checks);
console.log(JSON.stringify(result.checks));
