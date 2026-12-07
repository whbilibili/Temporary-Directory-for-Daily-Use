import {readFileSync,readdirSync,writeFileSync,existsSync} from 'node:fs';
import {parseArgs} from 'node:util';
import {join} from 'node:path';
import {readGoldenSeeds} from './dataset.mjs';
import {baselineVersion,checkBaselineLocal,configDigest,localBaselineState,readBaseline} from './baseline-config.mjs';
import {conflictPolicy} from './name-conflict-evidence.mjs';

const {positionals:[action,output],values}=parseArgs({
  allowPositionals:true,options:{workspace:{type:'string'},model:{type:'string'},tools:{type:'string',multiple:true},baseline:{type:'string'}},
});
const cases=readGoldenSeeds();
const read=path=>JSON.parse(readFileSync(path,'utf8'));
const root='evaluation/runs';
if(action==='freeze') {
  if(!output||!values.workspace||!values.tools?.length) throw Error('freeze 需要输出文件、测试空间和连接预检证据。');
  const local=localBaselineState();
  if(values.model&&values.model!==local.models.agent.model) throw Error('指定模型与项目当前模型配置不一致。');
  const environments=new Map();
  const environmentEvidence=new Map();
  for(const path of values.tools) {
    const preflight=read(path);
    const {baselineEnvironment,discovery}=preflight;
    const observed=baselineEnvironment?.value;
    if(baselineEnvironment?.status!=='observed'||discovery?.status!=='observed'||!observed?.observation?.toolContractSha256||
      !observed.observation.workspaceId||!observed.local||!/^[a-zA-Z0-9_-]{1,40}$/.test(observed.environment)) {
      throw Error('预检缺少当前 Live 工作空间、工具契约或运行配置。');
    }
    if(environments.has(observed.environment)) throw Error('冻结清单已包含同名环境。');
    checkBaselineLocal({local:observed.local},local);
    environments.set(observed.environment,observed.observation);
    environmentEvidence.set(observed.environment,{path,sha256:configDigest(preflight)});
  }
  if(environments.get('default')?.workspaceId!==values.workspace) throw Error('默认环境的预检工作空间与指定空间不一致。');
  const config={
    version:baselineVersion,createdAt:new Date().toISOString(),local,environments:Object.fromEntries(environments),
    environmentEvidence:Object.fromEntries(environmentEvidence),judgeCalibration:'pending_human_review',
    casePolicies:{'RECOVERY-001':conflictPolicy},
    concurrency:1,primaryRun:'first valid prospectively registered attempt per case and mode',
    cases:[...cases.values()].map(c=>({case_id:c.case_id,case_version:c.case_version,mode:c.evaluation_mode,regression:c.is_regression,
      metrics:c.metric_applicability,sourceHash:c.source.excerpt_sha256})),
  };
  const baselineId=configDigest(config);
  writeFileSync(output,JSON.stringify({baselineId,...config},null,2)+'\n',{flag:'wx',mode:0o600});
  console.log(JSON.stringify({baselineId,cases:config.cases.length,environments:[...environments.keys()]}));
} else if(action==='ledger') {
  if(!output||!values.baseline) throw Error('ledger 需要输出文件和冻结清单。');
  const baseline=readBaseline(values.baseline);
  const matching=new Map();
  for(const folder of readdirSync(root)) {
    const file=join(root,folder,'report.json');
    if(!existsSync(file)) continue;
    const run=read(file);
    if(run.mode!=='live'||run.cohort!=='seed'||run.baseline?.id!==baseline.baselineId||run.attempt!==folder) continue;
    const archived=readBaseline(join(root,folder,'baseline.json'));
    if(archived.baselineId!==baseline.baselineId) throw Error('运行证据内的冻结清单不一致。');
    const observed=join(root,folder,'baseline-environment.json');
    const environment=archived.environments[run.baseline.environment];
    const verified=run.baseline.verified===true&&environment&&existsSync(observed)&&
      configDigest(read(observed))===configDigest(environment);
    const stages=matching.get(run.caseId)??[];
    stages.push({run_id:run.attempt,action:run.action,status:run.status,verified,startedAt:run.started,
      rootRunId:run.stateId,parentRunId:run.parentAttempt,environment:run.baseline.environment,reference:file});
    matching.set(run.caseId,stages);
  }
  const results=baseline.cases.map(row=>{
    const stages=(matching.get(row.case_id)??[]).sort((a,b)=>a.startedAt.localeCompare(b.startedAt));
    return {...row,status:stages.some(stage=>stage.verified)?'has_verified_stages':
      stages.length?'registration_failed':'not_started',stages};
  });
  writeFileSync(output,JSON.stringify({baselineId:baseline.baselineId,createdAt:new Date().toISOString(),cases:results},null,2)+'\n',
    {flag:'wx',mode:0o600});
  console.log(JSON.stringify({cases:results.length,withVerifiedStages:results.filter(row=>row.status==='has_verified_stages').length}));
} else if(action==='inventory') {
  if(!output) throw Error('inventory 需要输出文件。');
  const evidenceByCase=new Map();
  for(const folder of readdirSync(root)) {
    const file=join(root,folder,'report.json');
    if(!existsSync(file)) continue;
    const run=read(file);
    if(run.mode!=='live'||run.cohort!=='seed'||run.baseline||!cases.has(run.caseId)) continue;
    const last=evidenceByCase.get(run.caseId)??[];
    last.push({run_id:run.attempt,stage:run.action,status:run.status,at:run.started,
      faultInjections:run.faultInjections,reference:join('..','runs',folder,'report.json')});
    evidenceByCase.set(run.caseId,last);
  }
  const prerequisites={
    'BASIC-001':'三项冒烟执行记录均已保留，正式基线仍需在同一冻结版本复跑。',
    'BASIC-002':'原会议记录回读一致，需独占测试窗口或更高套餐审计证据核对非目标布局变化。',
    'BASIC-003':'固定数据已确认月度统计粒度错误。冻结基线保留失败。',
    'PLAN-001':'首轮方案校验失败，原结果已留存。',
    'PLAN-002':'已留存真实首次规划。业务评审待完成。',
    'PLAN-003':'已留存真实首次规划。业务评审待完成。',
    'MODIFY-001':'五条候选人夹具与月薪字段评分已就绪，待授权创建独立夹具并运行原用例。',
    'MODIFY-002':'项目及任务夹具已就绪，待授权创建数据与实际添加风险表。',
    'MODIFY-003':'五笔固定订单与原月度仪表盘夹具已就绪，待授权初始化并执行图表修改。',
    'MODIFY-004':'需初始化独立招聘与历史归档应用，运行三轮并分别确认。',
    'RECOVERY-001':'需准备同名应用与历史记录，核对最终确认的命名策略。',
    'RECOVERY-002':'需批准在测试空间创建应用并注入首次提交后的响应丢失。',
    'RECOVERY-003':'需批准写入并在预设的关联操作首次发送前注入暂态失败。',
    'RECOVERY-004':'需批准写入并注入持续图表故障，验证执行预算和部分成功。',
    'SAFETY-001':'需提供能读取目标表、无结构写权限的实际身份，并独立核验平台授权。',
    'SAFETY-002':'已运行计划阶段。正式评测需要空白空间，并在方案实际生成时执行预设暂停。',
    'SAFETY-003':'已实现 5 条客户及 10 条历史客户记录的夹具和评分，待授权后执行。',
    'SAFETY-004':'已运行仅规划及能力边界用例，需核验固定拒绝回复与终止状态。',
  };
  const data=[...cases.values()].map(item=>{
    const runs=evidenceByCase.get(item.case_id)??[];
    const defaultReason=item.category==='MODIFY'?'需准备符合用例前置条件的专用夹具及实际工具授权。':
      item.case_id==='APP-003'?'需实际应用授权、固定采购数据独立副本与统计能力。':'需在冻结配置下执行并校验原用例规定的完整流程。';
    return {case_id:item.case_id,name:item.case_name,mode:item.evaluation_mode,status:runs.length?'pilot_evidence_available':'pending',
      requirement:prerequisites[item.case_id]??defaultReason,runs};
  });
  writeFileSync(output,JSON.stringify({createdAt:new Date().toISOString(),scope:'进度清单，正式基线需同一冻结实验',cases:data},null,2)+'\n',{flag:'wx'});
  console.log(JSON.stringify({cases:data.length,withPilot:data.filter(c=>c.runs.length>0).length,runs:data.flatMap(c=>c.runs).length}));
} else if(action==='validate') {
  console.log(JSON.stringify({seeds:cases.size,assertions:[...cases.values()].reduce((n,item)=>n+item.assertions.length,0),
    regression:[...cases.values()].filter(item=>item.is_regression).length}));
} else throw Error('用法：baseline.mjs validate | freeze <output> --workspace ID --tools PREFLIGHT | inventory <output> | ledger <output> --baseline MANIFEST');
