import { createHash, randomUUID } from 'node:crypto';
import { validatePlan, planJSON, totals } from '../../server/schema.mjs';

// Remove Zod's non-enumerable metadata before passing JSON Schema to LangChain.
const planInput = JSON.parse(JSON.stringify(planJSON));
export const planTool = {
  name:'submit_application_plan',
  description:'提交完整新建应用设计。大型方案可分多次：设置 submission="part"，只发送本次的顶层字段；tables/relations/dashboards 按 key 合并。最后用 submission="finish" 完成提交。只有提交成功才会产生可确认版本。每表首字段 SingleLineText；有模拟数据时每表 5–10 条，values 用字段 key。',
  inputSchema:{...planInput,properties:{...planInput.properties,submission:{type:'string',enum:['part','finish']}},
    required:[],anyOf:[{required:['submission']},{required:planInput.required}]},
};
export function planAssembler() {
  let draft={};
  return function assemble({submission,...part}) {
    if (!submission) return {plan:part};
    if (!['part','finish'].includes(submission)) throw Error('方案分段标识无效。');
    for (const [key,value] of Object.entries(part)) {
      if (!Object.hasOwn(planInput.properties,key)) throw Error('未知方案分区。');
      if (['tables','relations','dashboards'].includes(key)) {
        if (!Array.isArray(value) || value.some(x=>typeof x?.key!=='string')) throw Error('分区元素必须包含 key。');
        const items=new Map((draft[key]??[]).map(x=>[x.key,x]));
        for (const item of value) items.set(item.key,item);
        draft[key]=[...items.values()];
      } else draft[key]=value;
    }
    if (JSON.stringify(draft).length>280000) throw Error('分段方案过大。');
    if (submission==='finish') return {plan:structuredClone(draft)};
    return {summary:{status:'draft',sections:Object.keys(draft),tables:draft.tables?.map(t=>t.key)??[]}};
  };
}
export function connectionSignature(mcp) {
  return createHash('sha256').update(JSON.stringify([mcp.workspaceId, mcp.url, mcp.authHeader, mcp.token])).digest('hex');
}
export function proposal(args, previous, target) {
  const plan = validatePlan(args);
  const changed = Object.keys(plan).filter(key => JSON.stringify(plan[key]) !== JSON.stringify(previous?.plan[key]));
  if (!changed.length) throw Error('本次提交与已有方案相同。');
  return { id: randomUUID(), version: (previous?.version ?? 0) + 1, ...target, plan, counts: totals(plan), changed };
}

export const revisionTool = {
  name:'revise_application_plan',
  description:'基于已保存版本进行增量修订。使用 JSON Pointer 路径替换已有值，数组或对象使用 JSON 文本。不变部分原样保留。提交后须重新审阅。',
  inputSchema:{type:'object',properties:{id:{type:'string'},version:{type:'integer'},changes:{type:'array',minItems:1,maxItems:32,items:{
    type:'object',properties:{path:{type:'string'},valueJson:{type:'string'}},required:['path','valueJson'],additionalProperties:false
  }}},required:['id','version','changes'],additionalProperties:false},
};
export function revise(item,args) {
  if (!item || args.id!==item.id || args.version!==item.version || !Array.isArray(args.changes) || !args.changes.length || args.changes.length>32) throw Error('修订需绑定当前方案版本。');
  const plan=structuredClone(item.plan);
  for (const {path,valueJson} of args.changes) {
    if (!path.startsWith('/')) throw Error('修订路径无效。');
    const parts=path.slice(1).split('/').map(k=>k.replaceAll('~1','/').replaceAll('~0','~'));
    let target=plan;
    for (const [i,k] of parts.entries()) {
      if (['__proto__','prototype','constructor','length'].includes(k) || !target || typeof target!=='object' || !Object.hasOwn(target,k)) throw Error('请使用方案中实际存在的属性路径。');
      if (i===parts.length-1) target[k]=JSON.parse(valueJson);
      else target=target[k];
    }
  }
  return plan;
}
