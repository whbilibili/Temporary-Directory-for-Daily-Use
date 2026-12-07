import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { scoreReferencePurchase } from './purchase-statistics.mjs';
import { readGoldenSeeds } from './dataset.mjs';

const [dir,copyReadbackPath,copyEvidencePath,output]=process.argv.slice(2);
if(!output) throw Error('用法：score-purchase-statistics.mjs <APP-003 build 目录> <副本快照> <专项取证 JSON> <输出 JSON>');
const read=file=>JSON.parse(readFileSync(file,'utf8'));
const report=read(join(dir,'report.json')),input=read(join(dir,'input.json')),original=read(join(dir,'readback.json'));
const seed=readGoldenSeeds().get('APP-003');
const fixture=read(new URL('./fixtures/app-003-orders.json',import.meta.url));
const copyState=read(copyReadbackPath),evidence=read(copyEvidencePath);
const copy=copyState.bases.find(base=>base.id===evidence.copyBaseId)?.data;
if(report.caseId!==seed.case_id||report.action!=='build'||report.mode!=='live'||report.cohort!=='seed'||
  input.prompt!==seed.user_input||report.workspaceId!==original.workspaceId||evidence.originalBaseId!==original.baseId||
  evidence.originalRunId!==report.attempt||!copy) throw Error('真实 Agent 运行与独立副本的取证记录不匹配。');
const result=scoreReferencePurchase({fixture,evidence,original,clone:{...copy,workspaceId:copyState.workspaceId,baseId:evidence.copyBaseId}});
writeFileSync(output,JSON.stringify({case_id:seed.case_id,run_id:report.attempt,originalBaseId:original.baseId,
  copyBaseId:evidence.copyBaseId,copyReadbackPath,copyEvidencePath,...result},null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({check:result.check,score:result.score}));
