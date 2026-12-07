import { isDeepStrictEqual } from 'node:util';
import { chartPoints } from './expense-validator.mjs';

const dates=['Date','DateTime'];
const numeric=['Number','Decimal','Currency','Percent'];
const labels=['SingleLineText','LongText','User'];
const states=['SingleSelect','Checkbox'];
const proof=(score,reason,ids)=>({score,evidence:{reason,ids}});
const one=(rows,match)=>{
  const found=rows?.filter(match)??[];
  return found.length===1?found[0]:undefined;
};
const table=(state,pattern)=>one(state.tables,t=>pattern.test(t.title));
const field=(source,pattern,types)=>one(source?.fields,f=>pattern.test(f.title)&&(!types||types.includes(f.type)));
const fields=(source,required)=>required.map(([name,types])=>field(source,name,types));
const match=(resources,reason)=>resources.every(Boolean)?proof(2,reason,resources.map(item=>item.id)):undefined;
const parent=(child,owner)=>{
  if(!child||!owner) return undefined;
  return child.fields.find(f=>['Links','LinkToAnotherRecord'].includes(f.type)&&
    f.options?.relation_type==='mo'&&f.options.related_table_id===owner.id) ??
    owner.fields.find(f=>['Links','LinkToAnotherRecord'].includes(f.type)&&
      f.options?.relation_type==='om'&&f.options.related_table_id===child.id);
};
const measureOf=widget=>{
  const {value,y_axis}=widget.options?.data??{};
  return y_axis?.fields??(value?[value]:[]);
};
const dimensionOf=widget=>{
  const {x_axis,category}=widget.options?.data??{};
  return (x_axis??category)?.field_id;
};

function projectChecks(state) {
  const projects=table(state,/^(?:项目|项目表|项目管理|项目清单)$/);
  const tasks=table(state,/^(?:任务|任务表|项目任务|工作任务)$/);
  const relation=parent(tasks,projects);
  const projectFields=fields(projects,[[/项目名称|项目标题/,labels],[/负责人/,labels],[/开始日期|开始时间/,dates],
    [/结束日期|结束时间|计划完成日期/,dates],[/项目状态|进展状态/,states]]);
  const taskFields=fields(tasks,[[/任务名称|任务标题|工作事项/,labels],[/负责人/,labels],[/优先级/,states],
    [/截止日期|截止时间|计划完成日期/,dates],[/完成状态|任务状态|是否完成/,states]]);
  return {
    K01:match([projects,tasks],'项目和任务的独立业务表已回读。'),
    K02:match([relation],'存在真实多对一所属项目关系。'),
    K03:match([...projectFields,...taskFields,relation],'原用例所需的项目和任务字段均已回读。'),
  };
}

function counts(values) {
  if(!values?.length||values.some(value=>typeof value!=='string'||!value)) return null;
  const result=new Map();
  for(const value of values) result.set(value,(result.get(value)??0)+1);
  return result;
}

function checkCount(widgets,dimension,expected) {
  const candidates=widgets.filter(w=>dimensionOf(w)===dimension.id&&measureOf(w).length===1&&
    measureOf(w)[0].aggregation==='count');
  const observed=candidates.map(widget=>({widget,points:chartPoints(widget)}))
    .filter(({points})=>points?.every(([group,value])=>typeof group==='string'&&Number.isFinite(value)));
  const matched=observed.find(({points})=>points.length===expected.size&&isDeepStrictEqual(new Map(points),expected));
  if(matched) return {matches:true,widget:matched.widget.id};
  if(observed.length===1) return {matches:false,widget:observed[0].widget.id};
  return null;
}

function hiringChecks(state) {
  const jobs=table(state,/^(?:招聘岗位|岗位|招聘职位)$/);
  const candidates=table(state,/^(?:候选人|候选人表|候选人管理|候选人档案)$/);
  const interviews=table(state,/^(?:面试记录|面试|面试场次)$/);
  const stage=field(candidates,/招聘阶段|当前阶段|招聘进度/,['SingleSelect']);
  const source=field(candidates,/招聘渠道|简历来源|投递渠道/,['SingleSelect','SingleLineText']);
  const job=parent(candidates,jobs);
  const interview=parent(interviews,candidates);
  const widgets=state.dashboards.flatMap(d=>d.widgets).filter(w=>w.table_id===candidates?.id&&
    !w.view_id&&w.options?.data_source==='table');
  const channels=source&&counts(candidates.rows?.map(row=>row.fields[source.title]));
  const stages=stage&&counts(candidates.rows?.map(row=>row.fields[stage.title]));
  const jobDimension=job&&candidates.fields.find(f=>['Links','LinkToAnotherRecord'].includes(f.type)&&
    f.options?.relation_type==='mo'&&f.options.related_table_id===jobs.id);
  const jobTotals=job&&candidates.rows?.length&&linkedCounts(state,candidates,jobs,job);
  const jobResults=jobTotals&&jobDimension&&checkCount(widgets,jobDimension,jobTotals);
  const channelResults=channels&&checkCount(widgets,source,channels);
  const stageResults=stages&&checkCount(widgets,stage,stages);
  const three=[jobResults,stageResults,channelResults];
  const changes=three.filter(item=>item?.matches===false);
  const known=three.every(item=>item?.matches===true);
  const identities=[jobs,candidates,interviews];
  return {
    K01:match(identities,'岗位、候选人与面试分别建表。'),
    K02:match([job],'岗位与候选人为真实一对多。'),
    K03:match([interview],'面试记录可多条关联同一候选人。'),
    K04:match([stage],'候选人表存在独立且可维护的招聘阶段。'),
    K05:changes.length?proof(0,'按候选人表回读的图表数量与记录重算不一致。',changes.map(item=>item.widget)):
      known?proof(2,'岗位、阶段和渠道三项图表回读与候选人数据一致。',three.map(item=>item.widget)):undefined,
    K06:jobResults?.matches===true?proof(2,'岗位图直接按候选人行计数，未引入面试记录行。',[jobResults.widget]):undefined,
    G02:stages?.size>1?proof(2,'回读候选人记录涵盖多个招聘阶段。',[stage.id]):undefined,
  };
}

function linkedCounts(state,candidates,jobs,link) {
  const values=state.linkedRows?.[link.id];
  const jobName=field(jobs,/岗位名称|岗位标题|职位名称/,['SingleLineText','LongText']);
  const byId=new Map(jobs?.rows?.map(row=>[row.id,row.fields[jobName?.title]]));
  if(!jobName||!values) return null;
  const fromCandidate=candidates.fields.includes(link);
  const linked=new Map();
  for(const row of values) {
    if(fromCandidate) linked.set(row.sourceId,row.targetIds);
    else for(const candidateId of row.targetIds) {
      if(!linked.has(candidateId)) linked.set(candidateId,[]);
      linked.get(candidateId).push(row.sourceId);
    }
  }
  if(linked.size!==candidates.rows.length) return null;
  return counts(candidates.rows.map(row=>{
    const ids=linked.get(row.id);
    return ids?.length===1?byId.get(ids[0]):undefined;
  }));
}

function meetingChecks(state) {
  const meetings=table(state,/^(?:会议|会议记录|周会|历史周会|周会记录)$/);
  const agenda=table(state,/^(?:会议议题|议题|周会议题)$/);
  const actions=table(state,/^(?:行动项|会议行动项|周会行动项|跟进行动项)$/);
  const agendaMeeting=parent(agenda,meetings);
  const conclusion=field(agenda,/讨论结论|会议结论|议题结论|讨论结果/);
  const actionSource=parent(actions,meetings)??parent(actions,agenda);
  const essentials=fields(actions,[[/负责人|责任人/,labels],[/截止日期|截止时间|到期日期/,dates],[/状态|是否完成/,states]]);
  const meetingDate=field(meetings,/会议日期|会议时间|周会日期/,dates);
  const overdue=actions&&state.dashboards.flatMap(d=>d.widgets)
    .find(w=>w.table_id===actions.id&&w.view_id&&/逾期/.test(w.title));
  const filters=state.widgetFilters?.[overdue?.view_id];
  const leaves=(items)=>items.flatMap(item=>Array.isArray(item.filters??item.children)?leaves(item.filters??item.children):[item]);
  const cutoff=essentials[1];
  const missingDate=Array.isArray(filters)&&cutoff&&
    !leaves(filters).some(condition=>condition.field_id===cutoff.id);
  return {
    K01:match([meetings,meetingDate],'同一会议表支持按日期维护多次周会。'),
    K02:match([agenda,agendaMeeting,conclusion],'讨论结论位于与会议真实关联的议题表。'),
    K03:match([actions,actionSource],'行动项通过实际关系字段追溯到会议或议题。'),
    K04:match(essentials,'行动项负责人、截止日期及完成状态均已回读。'),
    K06:missingDate?proof('U','当前逾期组件的来源视图缺少直接的截止日期条件。还需核验派生字段或其他等价实现。',[overdue.id,cutoff.id]):undefined,
  };
}

const cases={'APP-001':projectChecks,'APP-002':hiringChecks,'APP-004':meetingChecks};
export function checkApplication(seed,state,statistics) {
  const check=cases[seed.case_id];
  if(!check) throw Error('该用例没有交付业务检查函数：'+seed.case_id);
  const byId=state?check(state):{};
  if(statistics&&seed.case_id==='APP-001') Object.assign(byId,statistics.checks);
  return seed.assertions.map(rule=>({...rule,...(byId[rule.assertion_id.split('-').at(-1)]??
    proof('U','当前回读证据不足，需要专项数据或人工核验。',[]))}));
}

export function checkProjectStatistics({fixture,observation}) {
  const expected=new Map(fixture.projects.map(project=>[
    project.name,{total:project.tasks.length,completed:project.tasks.filter(Boolean).length},
  ]));
  const actual=new Map(observation.projects.map(project=>[project.name,project]));
  if(actual.size!==observation.projects.length||actual.size!==expected.size||
    [...expected.keys()].some(name=>!actual.has(name))) throw Error('项目统计证据未覆盖三个固定项目。');
  for(const project of fixture.projects) {
    const observed=actual.get(project.name).taskCompletionValues;
    if(!Array.isArray(observed)||observed.some(value=>typeof value!=='boolean')||
      !isDeepStrictEqual([...observed].sort(),[...project.tasks].sort())) throw Error('专项任务数据和关联与原固定数据不符。');
  }
  const units={percent:100,fraction:1};
  const scale=units[observation.rateUnit];
  if(!scale) throw Error('专项回读须注明百分数或比例数值口径。');
  const checks={};
  for(const [code,key,label] of [['K04','total','任务总数'],['K05','completed','已完成任务数'],['K06','rate','任务完成率']]) {
    const pairs=[...expected].filter(([,values])=>values.total>0).map(([name,values])=>({
      name,expected:key==='rate'?values.completed/values.total*scale:values[key],observed:actual.get(name)[key],
    }));
    const verdict=pairs.some(row=>row.observed!==undefined&&row.observed!==row.expected)?0:
      pairs.every(row=>row.observed!==undefined)?2:'U';
    checks[code]=proof(verdict,label+'与独立副本回读对照。',pairs);
  }
  const empty=actual.get('项目C');
  const safeDisplay=empty.rate===null||empty.rate===0||['无任务','暂无任务','无任务状态'].includes(empty.rate);
  checks.K07=proof(empty.rate===undefined?'U':safeDisplay?2:0,'无任务项目允许空值、零或明确的无任务状态。',[empty.rate]);
  return {checks};
}
