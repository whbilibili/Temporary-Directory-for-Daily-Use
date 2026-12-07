export const examples = [
  {id:'crm', title:'客户关系管理系统', label:'CRM', icon:'users', description:'客户、联系人与销售商机', prompt:'帮我创建一个客户关系管理系统，管理客户、联系人、销售商机和跟进记录。按销售阶段查看商机，统计商机金额和客户分布。'},
  {id:'project', title:'研发项目管理系统', label:'研发', icon:'layers', description:'项目、需求、迭代与任务', prompt:'帮我搭建一个研发项目管理应用，管理项目、需求、任务和迭代，查看项目进度和任务状态分布。'},
  {id:'hiring', title:'招聘管理系统', label:'招聘', icon:'briefcase', description:'岗位、候选人与面试进度', prompt:'帮我搭建一个招聘管理系统，包含招聘岗位、候选人、面试记录和招聘进度仪表盘。'},
  {id:'stock', title:'商品库存管理系统', label:'库存', icon:'boxes', description:'商品、仓库与出入库流水', prompt:'帮我搭建一个商品库存管理系统，管理商品、仓库、库存和出入库记录，并分析库存状态。'},
  {id:'team', title:'团队任务协作系统', label:'协作', icon:'tasks', description:'任务分配与进度追踪', prompt:'帮我搭建一个团队任务协作系统，管理团队、成员、任务和进展记录，通过看板和仪表盘追踪任务。'},
];

const fields = (primary, status) => [
  {key:'name', title:primary, type:'SingleLineText', description:'供检索和关联时展示的业务名称'},
  {key:'status',title:'状态',type:'SingleSelect',description:'当前业务阶段',choices:status,default_value:status[0]},
  {key:'owner',title:'负责人',type:'SingleLineText',description:'跟进该事项的团队角色'},
  {key:'date',title:'业务日期',type:'Date',description:'登记、跟进或计划发生的日期'},
  {key:'notes',title:'备注',type:'LongText',description:'帮助团队补充业务上下文'},
];
const icons = ['table','users','trend','calendar'];
export const formatKey = (i) => `t${i+1}`;
function table(i,title,description,primary,status,names,extra=[]) {
  const all = [...fields(primary,status), ...extra];
  return {key:formatKey(i),title,description,icon:icons[i],fields:all,
    views:[{key:'all',title:`全部${title}`,type:'grid'},{key:'board',title:'按状态看板',type:'kanban',field:'status'}],
    records:names.map((name,index)=>({key:`r${index+1}`,values:{
      name,status:status[index%status.length],owner:['业务一组','业务二组','业务三组'][index%3],date:`2026-${String(6+index).padStart(2,'0')}-${String(6+index*3).padStart(2,'0')}`,
      notes:['待业务负责人复核','已完成本轮沟通','下次例会同步进展'][index%3],
      ...Object.fromEntries(extra.flatMap(f=>f.samples?[[f.key,f.samples[index%f.samples.length]]]:[])),
    }})),
  };
}
const crm = [
  ['客户','维护企业客户档案、行业分类及合作状态','客户名称',['潜在客户','合作中','已签约'],['青禾智造','远岚科技','白屿零售','星原物流','澄谷能源','云篱数字'],[{key:'industry',title:'所属行业',type:'SingleSelect',description:'业务所属行业',choices:['制造','软件','零售','物流','能源'],samples:['制造','软件','零售','物流','能源','软件']}]],
  ['联系人','记录客户方参与沟通的联系人及角色','联系人姓名',['待联系','已联系','主要联系人'],['顾一禾','林向远','周青屿','沈原野','叶澄江','乔云舟'],[{key:'email',title:'邮箱',type:'Email',description:'业务联络邮箱',samples:['contact01@example.com','contact02@example.com','contact03@example.com','contact04@example.com','contact05@example.com','contact06@example.com']}]],
  ['销售商机','管理销售机会、预计成交额与阶段','商机名称',['初步接洽','方案中','商务谈判','已赢单'],['生产管理升级','企业协作试点','门店数据整合','配送数字化','能耗分析项目','客户平台扩展'],[{key:'amount',title:'预计金额',type:'Currency',description:'预计成交额，单位元',samples:[68000,125000,46000,98000,220000,56000]}]],
  ['跟进记录','跟踪客户沟通、进展及下次行动','跟进事项',['待跟进','已完成','需复访'],['需求访谈','试用复盘','演示培训','报价确认','采购沟通','实施评估']],
];
const config = {
  project:[['项目','管理研发项目和交付状态','项目名称',['待启动','开发中','已交付'],['门户改版','搜索升级','数据治理','应用迁移','消息中心','国际化']],['需求','评审和追踪产品需求','需求标题',['待评审','已排期','已完成'],['数据看板','文档检索','角色设置','批量导入','消息提醒','语言切换']],['任务','分配开发和测试任务','任务标题',['待办','进行中','已完成'],['接口联调','组件修复','性能测试','迁移验证','模板开发','文案校对']],['迭代','安排里程碑和迭代交付','迭代名称',['待规划','进行中','已验收'],['五月第一期','六月第一期','七月第一期','八月第一期','九月第一期','十月第一期']]],
  hiring:[['招聘岗位','维护招聘需求和进度','岗位名称',['开放','面试中','已招满'],['前端工程师','研发经理','客户成功','视觉设计师','数据分析师','实施顾问']],['候选人','跟踪候选人和应聘状态','候选人姓名',['筛选中','面试中','已录用'],['候选人 A','候选人 B','候选人 C','候选人 D','候选人 E','候选人 F']],['面试记录','记录各轮面试安排和评价','面试安排',['待面试','已通过','已结束'],['前端初面','研发复试','客户案例面','设计作品面','数据业务面','实施终面']]],
  stock:[['商品','管理商品主数据及库存状态','商品名称',['充足','偏低','缺货'],['便携显示器','无线鼠标','机械键盘','桌面支架','便携充电器','收纳箱']],['仓库','管理仓库和库位','仓库名称',['正常','盘点中','维护中'],['华东一仓','华南二仓','西南仓','华北仓','备货仓','退货仓']],['库存台账','追踪各仓库的现存商品','库存批次',['充足','偏低','缺货'],['显示器 A','鼠标 B','键盘 C','支架 D','充电器 E','收纳箱 F'],[{key:'quantity',title:'可用库存',type:'Number',description:'当前可用商品数量',samples:[17,156,55,31,90,4]}]],['出入库','记录商品的仓库变动','流水名称',['待登记','已入库','已出库'],['入库单 001','出库单 002','盘点调整','调拨单 004','入库单 005','出库单 006']]],
  team:[['团队','维护工作组和协作状态','团队名称',['活跃','筹备','已归档'],['增长组','交付组','研发组','运营组','设计组','支持组']],['成员','组织成员并维护角色','成员显示名',['在岗','新加入','休假'],['成员 A','成员 B','成员 C','成员 D','成员 E','成员 F']],['协作任务','分配事项及跟踪交付','任务标题',['待办','进行中','已完成'],['梳理需求','复核数据','补全界面','准备发布','用户沟通','业务回访']],['进展记录','记录任务进展与阻塞','进展事项',['有进展','有阻塞','已解决'],['需求评审','数据核对','测试覆盖','评审反馈','发布准备','交付复盘']]],
};
export function samplePlan(id='crm', noSamples=false) {
  const example=examples.find(e=>e.id===id);
  const tables=(id==='crm'?crm:config[id]).map((t,i)=>table(i,...t));
  const edges=id==='crm'?[[1,0],[2,0],[3,2]]:id==='stock'?[[2,0],[2,1],[3,2]]:[[1,0],[2,0],...(tables.length>3?[[3,2]]:[])];
  const relations=edges.map(([from,to],i)=>({key:`rel${i+1}`,title:`关联${tables[to].title}`,from:tables[from].key,to:tables[to].key,type:'mo',links:tables[from].records.map((r,j)=>({from:r.key,to:[tables[to].records[(j+i)%6].key]}))}));
  const focus=tables[Math.min(2,tables.length-1)];
  const widgets=[
    {key:'total',title:`${tables[0].title}总数`,type:'metric',table:tables[0].key,aggregate:'count'},
    {key:'status',title:`${focus.title}阶段分布`,type:'donut',table:focus.key,group:'status',aggregate:'count'},
    {key:'trend',title:`${focus.title}趋势`,type:'line',table:focus.key,group:'date',aggregate:id==='crm'?'sum':'count',...(id==='crm'?{field:'amount'}:{})},
  ];
  if(id==='crm') {
    widgets.push({key:'pipeline',title:'预计商机总金额',type:'metric',table:focus.key,field:'amount',aggregate:'sum'});
    widgets.push({key:'industry',title:'客户行业分布',type:'bar',table:tables[0].key,group:'industry',aggregate:'count'});
    tables[3].views.push({key:'calendar',title:'跟进日程',type:'calendar',field:'date'});
    focus.fields.push({key:'weighted',title:'保守预测金额',type:'Formula',description:'按预计成交额的 60% 估算',formula:'ROUND({预计金额} * 0.6, 2)'});
  }
  return {name:example.title,description:`集中管理${example.description.replace('与','和')}，让团队在一个工作空间查看业务进展。`,
    goals:[example.description,'建立统一的数据录入、协作和统计口径'],assumptions:['团队角色与企业名称为虚构示例。','默认通过业务状态看板协作，按业务日期展示趋势。'],
    tables:tables.map(t=>({...t,records:noSamples?[]:t.records})),relations:noSamples?relations.map(r=>({...r,links:[]})):relations,
    dashboards:[{key:'dashboard',title:id==='crm'?'销售经营概览':'业务进展概览',description:'汇总核心指标和阶段分布',widgets}],generateSamples:!noSamples,changes:[],
  };
}
