import {readFileSync} from 'node:fs';
import {z} from 'zod';
import {modelParameters,requestJson} from './model.mjs';
import {intentPrompt,intentVersion} from './intent-prompt.mjs';
import {selected} from './connections.mjs';
import {connect,list,idOf,labelOf} from './mcp.mjs';
import {observe} from './observe.mjs';
import {append,planSession} from './agent-session.mjs';
import {connectionKey} from './build.mjs';

const schema=z.object({route:z.enum(['knowledge','inspect','plan','explain_plan','clarify']),target:z.enum(['existing','new','none']),topic:z.enum(['project_relation','other'])}).strict();
const source='references/application-design.md';
export function searchKnowledge(topic){
  if(topic!=='project_relation')return [];
  const markdown=readFileSync(new URL('../skills/abs-app-builder/'+source,import.meta.url),'utf8');
  const body=markdown.match(/^### 项目管理\s*\n([\s\S]*?)(?=^#|$(?![\s\S]))/m)?.[1]?.trim();
  return body?[{title:'应用设计规范',section:'项目管理',source,body}]:[];
}
async function inspectRelation(s){
  const mcp=await connect('live');
  try{
    const bases=list(await mcp.call('listBases',{workspaceId:s.workspaceId}),'bases');
    if(!bases.some(b=>idOf(b)===s.baseId))return '所选应用不在当前工作空间，请重新选择。';
    const tables=list(await mcp.call('getTablesList',{baseId:s.baseId}),'tables');
    const projects=tables.filter(t=>labelOf(t)==='项目'),tasks=tables.filter(t=>['任务','测试任务'].includes(labelOf(t)));
    if(projects.length!==1||tasks.length!==1)return '没有唯一定位到项目表和任务表，无法判定关联。';
    const [project]=projects,[task]=tasks;
    let incomplete=false;
    for(const [from,to,direction] of [[task,project,'mo'],[project,task,'om']]){
      const fields=list(await mcp.call('listFields',{baseId:s.baseId,tableId:idOf(from)}),'fields');
      const links=fields.filter(f=>['Links','LinkToAnotherRecord'].includes(f.type??f.uidt));
      const match=links.find(f=>f.options?.related_table_id===idOf(to)&&f.options?.relation_type===direction);
      if(match)return '已从实际结构确认：'+labelOf(from)+'表的「'+labelOf(match)+'」关联到'+labelOf(to)+'表，一个项目对应多条任务。';
      if(links.some(f=>!f.options?.related_table_id||!f.options?.relation_type))incomplete=true;
    }
    if(incomplete)return '关联字段元数据不完整，无法确定方向或目标。';
    return '在已读取的两张表中未发现项目到任务的一对多关联。';
  }finally{await mcp.close();}
}
export async function routeMessage(s,text){
  const started=performance.now();
  let route='clarify',hits=0,category;
  const reply=message=>append(s,'assistant',message);
  try{
    const context={text,recent:s.messages.filter(m=>m.role==='user').slice(-3,-1).map(m=>m.text.slice(0,240)),workspace:Boolean(s.workspaceId),application:Boolean(s.baseId),pending:s.current?.state==='pending'};
    const d=schema.parse(await requestJson([{role:'system',content:intentPrompt},{role:'user',content:JSON.stringify(context)}],null,{...modelParameters(),temperature:0,max_tokens:512},true));
    route=d.route;
    if(route==='knowledge'||route==='explain_plan'){
      const docs=searchKnowledge(d.topic);hits=docs.length;
      reply(docs.map(x=>x.body+'\n出处：《'+x.title+'》 / '+x.section+'（'+x.source+'）').join('\n')||'在当前本地文档中没有找到相关资料。');
      if(route==='knowledge')return;
    }
    if(route==='clarify'){reply('你想了解建模方法、检查已有应用，还是生成待确认的变更方案？');return;}
    if(!selected()||!s.workspaceId||!selected().workspaces?.some(w=>w.id===s.workspaceId)){
      route='clarify';reply('请先选择已验证连接下的工作空间，再查询或规划。仍可直接询问建模方法。');return;
    }
    if(route==='inspect'){
      if(d.target!=='existing'||!s.baseId||d.topic!=='project_relation'){route='clarify';reply('请选择要核对的应用，并说明是否要检查任务与项目的关联。');return;}
      category='schema-read';reply(await inspectRelation(s));return;
    }
    if(d.target==='none'||(d.target==='existing')!==Boolean(s.baseId)){
      route='clarify';reply(d.target==='new'?'请切换到新建应用目标，再生成方案。':'请选择具体应用，或明确要在当前空间新建应用。');return;
    }
    category='planner';await planSession(s,text,connectionKey(),{planOnly:true});
  }catch{route='clarify';reply('这次未能可靠完成判断。请明确要了解方法、核对哪个应用，或生成什么变更方案。');}
  finally{observe('intent',{route,version:intentVersion,clarified:route==='clarify',knowledgeHits:hits,category,durationMs:Math.round(performance.now()-started)});}
}
