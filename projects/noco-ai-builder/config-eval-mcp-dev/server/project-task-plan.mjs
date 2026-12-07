export const projectTaskRequest=text=>/测试任务跟踪/.test(text)&&/项目/.test(text);
const choiceNames=['待开始','进行中','已完成'];
export function projectTaskPlan(){
  const table=(key,title,fields)=>({key,title,description:'',fields,views:[],records:[]});
  const field=(key,title,type)=>({key,title,type});
  return {name:'项目测试任务跟踪',description:'跟踪项目下各测试任务的负责人、截止日期与状态。',goals:['按项目跟踪测试任务'],assumptions:[],generateSamples:false,
    tables:[table('projects','项目',[field('name','项目名称','SingleLineText')]),table('tasks','测试任务',[field('name','任务名称','SingleLineText'),
      field('owner','负责人','User'),field('due','截止日期','Date'),{...field('status','状态','SingleSelect'),choices:[...choiceNames]}])],
    relations:[{key:'project',title:'所属项目',from:'tasks',to:'projects',type:'mo',links:[]}],dashboards:[],changes:[]};
}
export function validateTaskScope(plan){
  const projects=plan.tables.find(t=>/项目/.test(t.title)),tasks=plan.tables.find(t=>/任务/.test(t.title));
  const relation=plan.relations[0],status=tasks?.fields.find(f=>f.type==='SingleSelect'&&/状态/.test(f.title));
  if(plan.tables.length!==2||!projects||!tasks||projects===tasks||plan.relations.length!==1||
    !(relation.from===tasks.key&&relation.to===projects.key&&relation.type==='mo'||relation.from===projects.key&&relation.to===tasks.key&&relation.type==='om')||
    !tasks.fields.some(f=>f.type==='User'&&/负责人/.test(f.title))||!tasks.fields.some(f=>f.type==='Date'&&/截止/.test(f.title))||
    !status||status.choices.length!==3||!choiceNames.every(v=>status.choices.includes(v))||plan.dashboards.length||plan.changes.length||
    plan.generateSamples||plan.tables.some(t=>t.records.length||t.views.length)||relation.links.length)throw Error('请核对项目、测试任务、一对多关联、负责人、截止日期与三个状态；本次仅搭建两张表。');
}
