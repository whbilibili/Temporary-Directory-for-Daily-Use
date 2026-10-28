'use strict';
const $ = id => document.getElementById(id);
let token='',projects=[],project=null,stageId='discover',artifact=null,tab='tasks',formAction=null,dirty=false;
const labels={todo:'待办',doing:'进行中',blocked:'已阻塞',done:'已完成'};
const kinds={fact:'事实来源',provided:'用户资料',hypothesis:'假设'};
const eventNames={'project.created':'项目已创建','artifact.saved':'产物已保存','source.imported':'资料已导入','evidence.added':'来源已登记','decision.added':'决定已记录','task.created':'任务已添加','task.doing':'任务已开始','task.done':'任务已完成','task.blocked':'任务已阻塞','task.todo':'任务移回待办','stage.approved':'人工审阅通过'};
function el(tag,text,cls){const x=document.createElement(tag);if(text!==undefined)x.textContent=text;if(cls)x.className=cls;return x;}
function toast(text,error=false){$('toast').textContent=text;$('toast').className=error?'error':'';clearTimeout(toast.timer);toast.timer=setTimeout(()=>$('toast').className='hidden',5500);}
async function api(path,data){const options=data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-PM-Token':token},body:JSON.stringify(data)};const r=await fetch(path,options);const result=await r.json();if(!r.ok)throw new Error(result.error||'请求失败');return result;}
function base(){return '/api/projects/'+project.id;}
function guardDirty(){return !dirty||window.confirm('产物有未保存修改，确定离开吗？');}
async function loadList(){projects=await api('/api/projects');renderProjects();}
function renderProjects(){const box=$('projects');box.replaceChildren();for(const p of projects){const b=el('button',undefined,'project-item'+(project?.id===p.id?' active':''));b.append(el('span','','project-dot'),el('span',p.name));b.onclick=()=>{if(guardDirty())selectProject(p.id);};box.append(b);} }
async function selectProject(id){try{project=await api('/api/projects/'+id);stageId=project.current_stage;dirty=false;localStorage.setItem('pm-last-project',id);await render();}catch(e){toast(e.message,true);}}
async function reload(){if(!project){await loadList();return;}project=await api(base());await loadList();await render();}
async function render(){renderProjects();$('empty').classList.toggle('hidden',!!project);$('workspace').classList.toggle('hidden',!project);if(!project)return;
 $('project-name').textContent=project.name;$('project-goal').textContent=project.goal;$('breadcrumb').textContent=project.name;
 const current=project.stages.find(s=>s.id===project.current_stage);$('current-stage').textContent=current.name;
 $('stage-count').textContent=project.stages.filter(s=>s.approved).length+' / 8';$('task-count').textContent=project.tasks.filter(t=>t.status==='done').length+' / '+project.tasks.length;$('evidence-count').textContent=project.evidence.length+' + '+project.decisions.length;
 $('project-meta').textContent='本地保存 · 版本 '+project.revision;
 $('stages').replaceChildren();for(const s of project.stages){const b=el('button',undefined,'stage'+(s.id===stageId?' selected':'')+(s.approved?' approved':''));b.setAttribute('aria-current',s.id===stageId?'step':'false');b.append(el('span',String(s.index+1).padStart(2,'0'),'stage-index'),el('b',s.name),el('span',s.approved?'✓':'·','stage-marker'));b.onclick=async()=>{if(!guardDirty())return;stageId=s.id;dirty=false;await render();};$('stages').append(b);}
 const s=project.stages.find(s=>s.id===stageId);$('stage-name').textContent=s.name;$('stage-number').textContent='STAGE '+String(s.index+1).padStart(2,'0');$('skill-name').textContent=s.skill;
 $('stage-status').textContent=s.approved?'已人工批准':s.check.ready?'待人工审阅':'待完善';$('stage-status').className='pill'+(s.approved?' good':'');
 $('check-summary').textContent=s.approved?'此版本已由人工审阅。':s.check.ready?'自动检查通过，可以提交人工审阅。':'先补齐以下内容，再审阅这一阶段。';
 $('checks').replaceChildren();if(s.check.errors.length)for(const error of s.check.errors)$('checks').append(el('li',error));else $('checks').append(el('li','产物、来源、任务与前序检查通过','ok'));
 $('approve').disabled=!s.check.ready||s.approved;
 renderTasks();renderEvidence();renderActivity();switchTab(tab);
 if(!dirty){artifact=await api(base()+'/artifacts/'+stageId);$('artifact-editor').value=artifact.content;}
 $('artifact-filename').textContent=s.filename+' · Markdown';
}
function switchTab(name){tab=name;for(const b of document.querySelectorAll('[data-tab]'))b.setAttribute('aria-selected',String(b.dataset.tab===name));for(const name of ['tasks','artifact','evidence','activity'])$('panel-'+name).classList.toggle('hidden',name!==tab);}
function renderTasks(){const box=$('tasks');box.replaceChildren();const tasks=project.tasks.filter(t=>t.stage===stageId);if(!tasks.length){box.append(el('p','还没有任务。把这一阶段的目标拆成一项能检查结果的任务。','placeholder'));return;}
 for(const t of tasks){const card=el('article',undefined,'task-card '+t.status);const body=el('div');card.append(el('span',t.status==='done'?'✓':t.status==='doing'?'◉':'○','task-icon'),body);body.append(el('h3',t.title+' · '+labels[t.status]),el('p','完成标准：'+t.done_when));if(t.proof)body.append(el('p','证据：'+t.proof));const actions=el('div',undefined,'task-actions');
 for(const [status,label] of (t.status==='done'?[['todo','重新打开']]:[['doing','开始'],['blocked','标记阻塞'],['done','完成并登记证据']])){if(status===t.status)continue;const b=el('button',label);b.onclick=()=>status==='done'?openForm('完成任务',[{name:'proof',label:'完成证据引用',hint:'填写已登记的 ev-/dec- ID，或 artifact:'+stageId,value:'artifact:'+stageId}],d=>mutate('/tasks/'+t.id,{status,proof:d.proof})):mutate('/tasks/'+t.id,{status}).catch(()=>{});actions.append(b);}body.append(actions);box.append(card);}}
function renderEvidence(){const box=$('evidence');box.replaceChildren();const ev=project.evidence.filter(e=>e.stage===stageId);if(!ev.length)box.append(el('p','尚未登记来源。可以引用网页，或通过 Codex 导入本地资料。','placeholder'));for(const e of ev){const card=el('article',undefined,'evidence-card');const title=el('div',e.title);title.append(el('span',kinds[e.kind],'kind'));card.append(title,el('p',e.note),el('small',e.id+' · '+e.locator));box.append(card);}
 const dec=$('decisions');dec.replaceChildren();const rows=project.decisions.filter(d=>d.stage===stageId);if(!rows.length)dec.append(el('p','尚未记录决定。已确认的业务口径值得单独保存。','placeholder'));for(const d of rows){const card=el('article',undefined,'evidence-card');card.append(el('div',d.title),el('p',d.rationale),el('small',d.actor+' · '+d.id));dec.append(card);}}
function renderActivity(){$('activity').replaceChildren();for(const e of project.events){const box=el('div',eventNames[e.kind]||e.kind,'event');box.append(el('small',new Date(e.created).toLocaleString('zh-CN')+' · '+e.actor));$('activity').append(box);}}
async function mutate(path,data){try{if(dirty&&path!='/artifacts/'+stageId)throw new Error('请先保存产物修改，避免刷新丢失内容');project=await api(base()+path,{...data,revision:project.revision});dirty=false;await render();toast('已保存到本地工作区');return true;}catch(e){toast(e.message,true);throw e;}}
function openForm(title,fields,action,submit='保存'){formAction=action;$('dialog-title').textContent=title;$('dialog-fields').replaceChildren();$('form-error').textContent='';$('form-submit').textContent=submit;
 for(const f of fields){const label=el('label',undefined,'field');label.append(el('span',f.label));let input;if(f.options){input=el('select');for(const [value,title]of f.options){const o=el('option',title);o.value=value;input.append(o);}}else input=el(f.long?'textarea':'input');input.name=f.name;input.setAttribute('aria-label',f.label);input.required=f.required!==false;if(f.value)input.value=f.value;if(f.placeholder)input.placeholder=f.placeholder;label.append(input);if(f.hint)label.append(el('small',f.hint));$('dialog-fields').append(label);}$('form-dialog').showModal();}
$('modal-form').onsubmit=async e=>{e.preventDefault();$('form-submit').disabled=true;try{const data=Object.fromEntries(new FormData(e.target));await formAction(data);$('form-dialog').close();}catch(error){$('form-error').textContent=error.message;}finally{$('form-submit').disabled=false;}};
for(const b of document.querySelectorAll('.close-dialog'))b.onclick=()=>$('form-dialog').close();
for(const b of document.querySelectorAll('.close-text'))b.onclick=()=>$('text-dialog').close();
for(const b of document.querySelectorAll('[data-tab]'))b.onclick=()=>switchTab(b.dataset.tab);
function newProject(){openForm('建立一个新项目',[{name:'name',label:'项目名称',placeholder:'例如：客户反馈助手'},{name:'goal',label:'想解决的问题 / 目标',long:true}],async d=>{const result=await api('/api/projects',d);await loadList();await selectProject(result.id);toast('项目已创建，先从机会发现开始。');},'建立项目');}
$('new-project').onclick=newProject;$('empty-new').onclick=newProject;
$('refresh').onclick=async()=>{if(!guardDirty())return;dirty=false;try{await reload();toast('已读取最新状态');}catch(e){toast(e.message,true);}};
$('artifact-editor').oninput=()=>{dirty=true;};window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue='';}});
$('save-artifact').onclick=async()=>{try{await mutate('/artifacts/'+stageId,{content:$('artifact-editor').value,expected_hash:artifact.hash});}catch(e){}};
$('add-task').onclick=()=>openForm('添加一项有明确结果的任务',[{name:'title',label:'任务名称'},{name:'done_when',label:'什么条件下算完成',long:true}],d=>mutate('/tasks',{...d,stage:stageId}));
$('add-evidence').onclick=()=>openForm('登记一条来源',[{name:'title',label:'来源标题'},{name:'kind',label:'来源类型',options:[['provided','用户提供的资料'],['fact','事实来源（仍需核对支持范围）'],['hypothesis','待验证假设']]},{name:'locator',label:'网页URL或工作区相对文件路径',hint:'不会自动访问网页。本地原始文件请通过 Codex 的 import 命令生成资料快照。'},{name:'note',label:'这条来源支持什么、不能支持什么',long:true}],d=>mutate('/evidence',{...d,stage:stageId}));
$('add-decision').onclick=()=>openForm('保存一个已确认的决定',[{name:'title',label:'决定内容'},{name:'rationale',label:'依据与影响',long:true},{name:'actor',label:'决定来自谁',placeholder:'用户本次明确确认 / 产品负责人姓名'}],d=>mutate('/decisions',{...d,stage:stageId}));
$('run-check').onclick=async()=>{if(!guardDirty())return;dirty=false;await reload();toast('检查完成；自动结果不代表业务质量判断。');};
$('approve').onclick=()=>openForm('人工审阅并批准此阶段',[{name:'reviewer',label:'审阅人',hint:'请由你本人操作，不由 Agent 代签。'},{name:'note',label:'审阅结论与接受的限制',long:true}],d=>mutate('/approve',{...d,stage:stageId}),'批准当前版本');
function showText(title,description,text){$('text-title').textContent=title;$('text-description').textContent=description;$('context-text').value=text;$('text-dialog').showModal();}
$('context-button').onclick=async()=>{try{const r=await api(base()+'/context');showText('下一项工作，准备好了。','复制到从此工作台根目录启动的 Codex 会话；执行前仍会核对当前状态。',r.content);}catch(e){toast(e.message,true);}};
$('handoff-button').onclick=async()=>{try{const r=await api(base()+'/handoff',{});showText('会话交接已保存。','文件位置：'+r.path,r.content);}catch(e){toast(e.message,true);}};
$('copy-context').onclick=async()=>{try{await navigator.clipboard.writeText($('context-text').value);toast('已复制');}catch(e){$('context-text').select();toast('请手动复制选中的工作包。');}};
$('download-context').onclick=()=>{const url=URL.createObjectURL(new Blob([$ ('context-text').value],{type:'text/markdown;charset=utf-8'}));const a=el('a');a.href=url;a.download='pm-work-package.md';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
(async()=>{try{token=(await api('/api/session')).token;await loadList();const last=localStorage.getItem('pm-last-project');if(projects.length)await selectProject(projects.some(p=>p.id===last)?last:projects[0].id);else await render();}catch(e){toast('工作台加载失败：'+e.message,true);}})();
