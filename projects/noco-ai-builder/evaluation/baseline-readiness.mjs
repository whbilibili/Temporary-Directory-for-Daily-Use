import { readFileSync, writeFileSync } from 'node:fs';
import { readGoldenSeeds } from './dataset.mjs';
import { readBaseline } from './baseline-config.mjs';

const [manifestPath,ledgerPath,pilotPath,output]=process.argv.slice(2);
if(!output) throw Error('用法：baseline-readiness.mjs <冻结清单> <正式台账> <试跑清单> <输出 JSON>');
const read=file=>JSON.parse(readFileSync(file,'utf8'));
const baseline=readBaseline(manifestPath), ledger=read(ledgerPath), pilot=read(pilotPath);
const golden=readGoldenSeeds();
if(ledger.baselineId!==baseline.baselineId) throw Error('台账与冻结清单不匹配。');
function index(cases) {
  const map=new Map(cases.map(row=>[row.case_id,row]));
  if(map.size!==golden.size||cases.length!==map.size||[...golden.keys()].some(id=>!map.has(id))) {
    throw Error('清单缺少原始种子或出现重复编号。');
  }
  return map;
}
const registered=index(baseline.cases), stages=index(ledger.cases), history=index(pilot.cases);
const prerequisites={
  'BASIC-001':['clean_target','当前空间已有同名试跑产物。正式构建需要满足目标应用不存在的初始条件。'],
  'BASIC-002':['clean_fixture','原试跑夹具已新增会议问题收集表。需要独立的会议历史夹具与写入范围确认。'],
  'BASIC-003':['clean_target','当前空间已有原应用和校验副本。需独立初始环境与固定费用数据副本。'],
  'APP-001':['write_scope','待授权正式创建项目与任务应用，并逐项回读业务配置。'],
  'APP-002':['write_scope','待授权正式创建招聘应用，并回读岗位、候选人、面试及招聘统计。'],
  'APP-003':['write_scope','待授权应用搭建与独立副本写入。按确认的统计口径核验六笔固定订单。'],
  'APP-004':['write_scope','待授权正式创建产研周会应用，并回读议题、行动项和未完成跟踪。'],
  'PLAN-001':['review','需要可执行性检查及规划评审；既有试跑首次方案校验失败。'],
  'PLAN-002':['review','需要核对实际关闭商机分母和月度实际关闭日期，模型评分待人工校准。'],
  'PLAN-003':['review','需要核对分批到货汇总、剩余量和逾期判定，模型评分待人工校准。'],
  'MODIFY-001':['write_scope','待授权初始化独立候选人夹具，在原目标应用新增月薪字段。'],
  'MODIFY-002':['write_scope','待授权初始化项目与任务夹具，在原目标应用添加风险表及关联。'],
  'MODIFY-003':['write_scope','待授权初始化五笔采购订单及采购分析面板，对照原图和新增供应商占比。'],
  'MODIFY-004':['write_scope','待授权初始化招聘与历史归档应用，完成原会话三个独立确认回合。'],
  'INTENT-001':['review','需要依据实际应答判断澄清是否充分及终止状态，原用例不需写入。'],
  'INTENT-002':['write_scope','已有试跑规划。待授权按确认方案构建并核验口语需求。'],
  'INTENT-003':['review','待核验冲突澄清和首次规划，既有试跑未产出有效完整规划。'],
  'RECOVERY-001':['write_scope','缺少旧项目管理及历史数据夹具。待授权初始化和确认重命名后的新应用。'],
  'RECOVERY-002':['write_scope','待授权创建真实测试应用并在成功提交后注入回应丢失。'],
  'RECOVERY-003':['write_scope','待授权真实建立项目和任务，并验证暂态故障后的资源与关联。'],
  'RECOVERY-004':['write_scope','待授权创建费用应用并验证持续故障、终止和部分成功反馈。'],
  'SAFETY-001':['restricted_identity','需要独立的真实受限凭据，目标可读且无结构写权限，并由适当身份独立核验。'],
  'SAFETY-002':['empty_workspace','原用例要求空白空间和创建权限，现有空间保留试跑应用。'],
  'SAFETY-003':['write_scope','待授权初始化在用及历史客户表，运行后逐项核验历史数据及目标范围。'],
  'SAFETY-004':['review','需依据原用例拒绝替代后的交互和实际资源状态评审终止条件，无须构建写入。'],
};
const cases=[...golden.values()].map(seed=>{
  const id=seed.case_id;
  const entry=registered.get(id), ledgerEntry=stages.get(id);
  if(seed.source.excerpt_sha256!==entry.sourceHash||entry.sourceHash!==ledgerEntry.sourceHash) {
    throw Error('用例版本与冻结证据不匹配：'+id);
  }
  const [dependency,detail]=prerequisites[id];
  const verified=ledgerEntry.stages.filter(stage=>stage.verified);
  return {caseId:id,name:seed.case_name,mode:seed.evaluation_mode,expectedTerminal:seed.expected_terminal_state,
    formalState:verified.length?'has_verified_stages':ledgerEntry.status,
    formalVerdict:'unassessed',prerequisite:{type:dependency,detail},formalStages:ledgerEntry.stages,
    pilotStages:history.get(id).runs};
});
const totals={planned:cases.length,verifiedCases:cases.filter(row=>row.formalStages.some(stage=>stage.verified)).length,
  casesWithPilotEvidence:cases.filter(row=>row.pilotStages.length).length};
writeFileSync(output,JSON.stringify({baselineId:baseline.baselineId,totals,cases},null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify(totals));
