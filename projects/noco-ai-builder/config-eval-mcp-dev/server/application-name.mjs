import { idOf,labelOf,list } from './mcp.mjs';

const normalized=value=>String(value??'').normalize('NFKC').trim().toLowerCase();

export async function workspaceBases(mcp,workspaceId) {
  return list(await mcp.call('listBases',{workspaceId}),'bases').map(row=>({id:idOf(row),title:labelOf(row)}));
}

export function availableApplicationName(name,bases) {
  const occupied=new Set(bases.map(base=>normalized(base.title)));
  if(!occupied.has(normalized(name))) return name;
  const stem=name.replace(/\s*[（(]\d+[）)]$/,'').trim()||name;
  for(let i=2;;i++) {
    const suffix=`（${i}）`;
    const title=stem.slice(0,100-suffix.length).replace(/[\uD800-\uDBFF]$/,'').trimEnd()+suffix;
    if(!occupied.has(normalized(title))) return title;
  }
}

export function applicationNameConflict(name,bases) {
  const matches=bases.filter(base=>normalized(base.title)===normalized(name));
  if(!matches.length) return undefined;
  return {requestedName:name,suggestedName:availableApplicationName(name,bases),candidates:matches.filter(base=>base.id!=null)};
}

export function requestsNewApplication(text,name) {
  return text.split(/[，。；,;\n]/).some(clause=>{
    if(/(?:不要|无需|不用|不想|不需要|避免|如果没有|不存在则)\s*(?:再)?(?:新建|另建|创建|搭建)/.test(clause)) return false;
    if(/\b(?:create|build|start)\s+(?:an?\s+)?(?:new|separate)\s+(?:app|base|application)\b/i.test(clause)) return true;
    const match=clause.match(/(新建|另建|单独(?:创建|搭建)|从零(?:开始)?(?:创建|搭建)|创建|搭建|制作|做|建立)\s*([^：:]*)/);
    if(!match)return false;
    const [,verb,phrase]=match;
    const target=phrase.trim().replace(/^(?:一[个套款]|(?:名为|叫作?)\s*)?[「“"']?/,'');
    if(/^(?:一[张列条]|表格|数据表|字段|视图|记录|关联|仪表盘|组件)/.test(target)) return false;
    const known=normalized(target).startsWith(normalized(name));
    if(verb==='创建'&&(known||/^crm(?:\s|$)/i.test(target)))return true;
    const identifiesApplication=known||/(?:应用|系统|平台|台账|工作台|\bbase\b)/i.test(target);
    return identifiesApplication&&(/新建|另建|单独|从零/.test(verb)||/^(?:一[个套款]|新的|全新|独立)/.test(phrase));
  });
}

export function renameApplicationPlan(plan,name,requestedName) {
  const reason=`目标工作空间已有同名应用「${requestedName}」，本方案使用「${name}」。`;
  return {
    ...plan,
    name,
    assumptions:[reason,...plan.assumptions.filter(item=>item!==reason)].slice(0,15),
  };
}

export class ApplicationNameConflict extends Error {
  constructor(conflict,{uncertain=false}={}) {
    super(uncertain?'创建结果待核对，请确认如何处理同名应用。':'确认的名称已被占用，请选择如何继续。');
    this.conflict={...conflict,uncertain};
  }
}
