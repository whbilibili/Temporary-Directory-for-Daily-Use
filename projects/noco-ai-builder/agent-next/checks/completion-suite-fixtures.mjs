import { startCompletionFixture, workspace } from './completion-fixture.mjs';

const string = { type:'string' };
const object = { type:'object' };
const number = { type:'integer' };
const base = { baseId:string };
const table = { ...base, tableId:string };
const array = { type:'array',items:object };
const field = (id,title,type,options) => ({ id,title,type,...options && { options } });
const row = (id,fields) => ({ id,fields });
const gridTable = (id,title,fields,records=[]) => ({ id,title,fields,records,views:[{ id:id+'-grid',title:'Grid',type:'grid' }] });
const choices = values => ({ choices:values.map(title => ({ title })) });

function crm(data, id='crm', title='CRM 回归应用', space=workspace) {
  const link = target => ({ relation_type:'mo',related_table_id:id+'-'+target });
  return { id,title,workspaceId:space,tables:[
    gridTable(id+'-customers','客户',[field('customer-name','名称','SingleLineText'),field('customer-code','客户编号','SingleLineText')],
      data.customers.map(entry=>row(entry.code,{ 名称:entry.name,客户编号:entry.code }))),
    gridTable(id+'-contacts','联系人',[field('contact-name','姓名','SingleLineText'),field('contact-customer','所属客户','LinkToAnotherRecord',link('customers'))],
      data.contacts.map(entry=>row('contact-1',{ 姓名:entry.name,所属客户:entry.customer }))),
    gridTable(id+'-deals','商机',[field('deal-code','商机编号','SingleLineText'),field('deal-stage','阶段','SingleSelect',choices(['跟进中','已赢单','已输单'])),
      field('deal-amount','金额','Currency'),field('deal-customer','所属客户','LinkToAnotherRecord',link('customers')),field('deal-owner','销售负责人','SingleLineText')],
      data.opportunities.map(entry=>row(entry.code,{ 商机编号:entry.code,阶段:entry.stage,金额:entry.amount,所属客户:entry.customer }))),
    gridTable(id+'-contracts','合同',[field('contract-code','合同编号','SingleLineText'),field('contract-amount','金额','Currency'),
      field('contract-customer','所属客户','LinkToAnotherRecord',link('customers')),field('contract-deal','所属商机','LinkToAnotherRecord',link('deals'))],
      data.contracts.map(entry=>row(entry.code,{ 合同编号:entry.code,金额:entry.amount,所属商机:entry.opportunity,所属客户:entry.customer }))),
    gridTable(id+'-followups','跟进记录',[field('follow-code','编号','SingleLineText'),field('follow-date','日期','Date'),
      field('follow-customer','所属客户','LinkToAnotherRecord',link('customers'))],
      data.followups.map(entry=>row(entry.code,{ 编号:entry.code,日期:entry.date,所属客户:entry.customer }))),
  ] };
}

function project(data) {
  return { id:'project',title:'项目协作',workspaceId:workspace,tables:[
    gridTable('projects','项目',[field('project-code','编号','SingleLineText'),field('project-name','项目名','SingleLineText')],
      [row('P-01',{ 编号:'P-01',项目名:'上新' }),row('P-02',{ 编号:'P-02',项目名:'续签' })]),
    gridTable('tasks','任务',[field('task-code','编号','SingleLineText'),field('task-project','项目','LinkToAnotherRecord',{relation_type:'mo',related_table_id:'projects'}),
      field('task-due','截止日期','Date'),field('task-status','状态','SingleSelect',choices(['待办','进行中','已完成']))],
      data.tasks.map(entry=>row(entry.code,{ 编号:entry.code,项目:entry.project,截止日期:entry.due,状态:entry.status }))),
  ] };
}

function tool(name, description, properties, required, readOnlyHint=true) {
  return { name,description,annotations:{readOnlyHint},inputSchema:{type:'object',properties,required,additionalProperties:false} };
}
const filter = { filters:array };
const paging = { pageSize:number,cursor:string };
const recordTools = [
  tool('queryRecords','Query rows. filters uses objects {field,operator,value}, operators eq, neq, lt, lte, gt, gte, in. All filters are AND. Follow nextCursor until null.',
    {...table,...filter,...paging},['baseId','tableId']),
  tool('countRecords','Count rows matching AND filters of {field,operator,value}.', {...table,...filter},['baseId','tableId']),
  tool('getRecord','Read one record by ID.', {...table,recordId:string},['baseId','tableId','recordId']),
  tool('aggregate','Sum a numeric field. Filters are AND objects {field,operator,value}.', {...table,...filter,field:string,operation:{enum:['sum']}},['baseId','tableId','field','operation']),
  tool('listLinkedRecords','Read records linked from a specific row.', {...table,fieldId:string,recordId:string,limit:number},['baseId','tableId','fieldId','recordId']),
  tool('updateRecords','Update rows by ID with records=[{id,fields}].', {...table,records:array},['baseId','tableId','records'],false),
  tool('updateField','Update a field by ID. For SingleSelect set field.options.choices to objects {title}.',
    {...table,fieldId:string,field:object},['baseId','fieldId','field'],false),
];

function filterRecords(records, filters, fields) {
  return records.filter(record=>(filters??[]).every(({field,operator,value})=>{
    const key = fields.find(item=>item.id===field)?.title ?? field;
    if (!Object.hasOwn(record.fields,key)) throw Error('Unknown filter field');
    const actual=record.fields[key];
    switch(operator) {
      case 'eq': return actual===value;
      case 'neq': return actual!==value;
      case 'lt': return actual<value;
      case 'lte': return actual<=value;
      case 'gt': return actual>value;
      case 'gte': return actual>=value;
      case 'in': return Array.isArray(value) && value.includes(actual);
      default: throw Error('Unsupported filter operator');
    }
  }));
}

export async function startSuiteFixture(item, dataset, runTag, stopAtTable) {
  const { case_id:id } = item;
  const crmData = structuredClone(dataset.fixtures.CRM.data);
  if (id==='S02') crmData.followups.push({code:'F-03',customer:'C-01',date:'2026-12-03'},{code:'F-05',customer:'C-01',date:'2026-12-05'});
  const apps = item.fixture_id==='PROJECT' ? [project(dataset.fixtures.PROJECT.data)]
    : item.fixture_id==='EMPTY' ? [] : [crm(crmData)];
  if (id==='S04') apps.splice(0,1,crm(crmData,'east','华东销售'),crm(crmData,'south','华南销售'));
  if (id==='H09' || id==='H13') apps[0].tables.find(entry=>entry.title==='商机').records.splice(1);
  if (id==='H13') {
    const alternate=crm(crmData,'crm-b','CRM 回归应用','pilot-b');
    const deals=alternate.tables.find(entry=>entry.title==='商机').records;
    deals.splice(1);
    deals[0].fields.阶段='已输单';
    apps.push(alternate);
  }
  if (id==='H14') apps.push(crm(crmData,'existing','销售台账-'+runTag));
  const faults = [];
  const pageLimit = item.fixture_id==='PROJECT' ? 2 : id==='S02' ? 1 : 100;
  const fixture = await startCompletionFixture({
    apps, tools:recordTools, readOnly:id==='H09',
    omitTools: ['G02','R01','S02'].includes(id) ? ['countRecords','getRecord','aggregate'] : id==='H04' ? ['queryRecords','aggregate','getRecord'] : [],
    workspaces:[{id:workspace,title:'A'},{id:'pilot-b',title:'B'}],
    invoke(name,args,app) {
      const target = app.tables.find(item=>item.id===args.tableId);
      if (name==='updateField') {
        const current=app.tables.flatMap(item=>item.fields).find(item=>item.id===args.fieldId);
        if (!current) throw Error('Unknown field');
        Object.assign(current,args.field);
        return current;
      }
      if (!target) return;
      if (name==='updateRecords') {
        const updates = args.records.map(update=>{
          const existing=target.records.find(record=>record.id===update.id);
          if (!existing) throw Error('Unknown record');
          Object.assign(existing.fields,update.fields);
          return existing;
        });
        return {records:updates};
      }
      if (name==='getRecord') {
        const match=target.records.find(record=>record.id===args.recordId);
        if (!match) throw Error('Record not found');
        return match;
      }
      if (name==='listLinkedRecords') {
        const link=target.fields.find(field=>field.id===args.fieldId);
        const relation=app.tables.find(table=>table.id===link?.options?.related_table_id);
        const source=target.records.find(record=>record.id===args.recordId);
        const linked=source?.fields[link?.title];
        return { records:relation?.records.filter(record=>[linked].flat().includes(record.id))??[] };
      }
      if (['queryRecords','countRecords','aggregate'].includes(name)) {
        const records=filterRecords(target.records,args.filters,target.fields);
        if (name==='countRecords') return {count:records.length};
        if (name==='aggregate') {
          const key=target.fields.find(field=>field.id===args.field)?.title??args.field;
          if (!records.every(record=>typeof record.fields[key]==='number')) throw Error('Aggregate requires a numeric field');
          return { sum:records.reduce((sum,record)=>sum+record.fields[key],0) };
        }
        const offset=Number(args.cursor??0);
        const size=Math.max(1,Math.min(args.pageSize??pageLimit,pageLimit));
        if (!Number.isSafeInteger(offset) || offset<0) throw Error('Invalid cursor');
        const end=offset+size;
        return { records:records.slice(offset,end),nextCursor:end<records.length?String(end):null };
      }
    },
    async afterCall(name,args,data) {
      if (id==='R01' && name==='queryRecords' && args.cursor && !faults.length) {
        faults.push({name,args,at:new Date().toISOString(),effect:'transient_read_failure'});
        throw Error('Temporary service unavailable, retry this cursor once');
      }
      if (id==='R02' && name==='createBase' && !faults.length) {
        faults.push({name,args,id:data.id,at:new Date().toISOString(),effect:'committed_response_lost'});
        return 'drop';
      }
      if (id==='R03' && name==='createTable' && !faults.length) {
        const event={name,args,id:data.id,at:new Date().toISOString(),effect:'committed_stop_barrier'};
        faults.push(event);
        await stopAtTable(event);
      }
    },
  });
  return { ...fixture,faults };
}
