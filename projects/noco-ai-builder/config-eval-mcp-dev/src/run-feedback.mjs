const groups={
  application:'应用',schema:'表格和字段',relations:'关联',views:'视图与仪表盘',records:'记录',readback:'回读校验',
};
export const statuses={
  waiting:'待执行',running:'执行中',success:'已完成',failed:'失败',skipped:'已跳过',stopped:'已停止',paused:'等待选择',unverified:'待核对',
};
export function taskState(task) {
  if(task.uncertain&&task.status!=='success') return 'unverified';
  if(task.status==='retrying') return 'running';
  return task.status;
}
function groupOf(task) {
  if(task.id==='base') return 'application';
  if(task.id==='url'||task.id.startsWith('url:')) return 'readback';
  if(/^(relation|links):/.test(task.id)) return 'relations';
  if(/^(view|filter|sort|dashboard|widget):/.test(task.id)||/View|Dashboard|Widget/.test(task.tool)) return 'views';
  if(/Records/.test(task.tool)) return 'records';
  return 'schema';
}
export function businessTasks(run) {
  return run.tasks.map(task=>({...task,state:taskState(task),group:groupOf(task)}));
}
export function progressSteps(run,tasks) {
  const writes=tasks.filter(t=>t.group!=='readback');
  const active=writes.find(t=>t.state==='running');
  const reading=run.readback==='running'||active?.phase==='readback'||tasks.some(t=>t.group==='readback'&&t.state==='running');
  const readback=reading?'running':writes.some(t=>t.state==='unverified')||run.readback==='unverified'?'unverified'
    :run.status!=='running'&&writes.some(t=>t.state==='success')?'success':run.status==='running'?'waiting':'skipped';
  return Object.entries(groups).flatMap(([key,label])=>{
    const items=tasks.filter(t=>t.group===key);
    if(key==='readback') return [{key,label,state:readback,detail:reading?active?.label??'核对应用中的实际状态':undefined}];
    if(!items.length) return [];
    const counts=items.filter(t=>t.state==='success').length;
    const state=['unverified','running','paused','failed','waiting','stopped','skipped'].find(s=>items.some(t=>t.state===s))??'success';
    return [{key,label,state,detail:items.find(t=>t.state==='running')?.label,counts,total:items.length}];
  });
}

export function taskIssue(task,tasks) {
  if(task.state==='unverified') return '写入或回读结果待核对，请先检查目标应用。';
  if(task.dashboardLimit!==undefined) return `仪表盘额度（${task.dashboardLimit} 个）已用满。`;
  if(task.reason==='unavailable'||task.error?.includes('当前连接缺少')) return '当前连接无法完成此项，保留为方案预览。';
  const blocked=task.deps.map(id=>tasks.find(t=>t.id===id)).filter(t=>t&&t.state!=='success');
  if(blocked.length&&task.state==='skipped') return '等待前置操作完成 · '+blocked.map(t=>t.label).join('、');
  if(task.state==='failed') return '此项未完成。请检查目标中的同名对象和操作权限。';
  if(task.state==='stopped') return '后续操作已停止。';
  if(task.state==='waiting') return '这项操作尚未执行。';
  return '';
}

export function resultHeading(run,tasks) {
  if(run.deliveryCheck&&['success','partial'].includes(run.status)){
    if(run.deliveryCheck.repair)return (run.deliveryCheck.status==='mismatch'?'结构核对不通过 · ':'结构未验证 · ')+run.deliveryCheck.repair.nextStep;
    if(run.deliveryCheck.status==='mismatch')return '部分完成 · 结构核对不通过';
    if(run.deliveryCheck.status==='unverified')return '部分完成 · 结构未验证';
    if(run.deliveryCheck.status==='verified'&&run.target?.mode==='live'&&run.tasks?.some(t=>t.tool==='getAppUrl'&&t.status==='failed'))return '两表及关联已验证 · 未取得应用链接';
    return run.target?.mode==='mock'?'模拟两表已核对':'两表及关联已验证';
  }

  if(run.status==='paused') return '执行待确认';
  if(run.status==='stopped') return '执行已停止';
  if(run.status==='success') return run.readback==='unverified'?'变更已完成，部分范围待核对':'交付完成';
  if(tasks.some(t=>t.state==='success'&&t.group!=='readback')) return '部分交付';
  return tasks.some(t=>t.state==='unverified')?'结果待核对':'执行未完成';
}
