import { z } from 'zod';

const title = z.string().trim().min(1).max(100);
const detail = z.string().max(1200);
const key = z.string().regex(/^[a-z][a-z0-9_-]{0,48}$/);
const scalar = z.union([z.string().max(2000), z.number(), z.boolean(), z.null()]);
const values = z.record(title, z.union([scalar, z.array(scalar).max(30)]));
export const types = ['SingleLineText','LongText','PhoneNumber','URL','Email','Number','Decimal','Currency','Percent','Date','DateTime','Time','Year','SingleSelect','MultiSelect','Rating','Checkbox','Attachment','JSON','Formula','Lookup','Rollup','User'];
const field = z.object({ key, title, type: z.enum(types), description: detail.optional(), choices: z.array(title).max(40).optional(), default_value: scalar.optional(), unique: z.boolean().optional(), formula: detail.optional(), relation: key.optional(), sourceField: key.optional(), aggregate: z.enum(['count','countAll','sum','avg','min','max']).optional() });
const view = z.object({ key, title, type: z.enum(['grid','kanban','calendar','gallery','form','timeline','gantt','list']), field: key.optional(), sort: z.object({field:key,direction:z.enum(['asc','desc'])}).optional(), filters: z.array(z.object({field:key,operator:z.enum(['eq','neq','gt','lt','gte','lte','like']),value:scalar})).max(8).optional() });
const widget = z.object({ key, title, type: z.enum(['metric','bar','line','pie','donut']), table: key, field: key.optional(), group: key.optional(), aggregate: z.enum(['count','sum','avg','min','max']), view: key.optional() });
export const planSchema = z.object({
  name: title, description: detail, goals: z.array(detail).max(10), assumptions: z.array(detail).max(15),
  generateSamples: z.boolean(),
  tables: z.array(z.object({key,title,description:detail,fields:z.array(field).max(32),views:z.array(view).max(12),records:z.array(z.object({key,values})).max(10)})).max(15),
  relations: z.array(z.object({key,title,from:key,to:key,type:z.enum(['mo','om','mm','oo']),links:z.array(z.object({from:key,to:z.array(key).min(1).max(10)})).max(10)})).max(40),
  dashboards: z.array(z.object({key,title,targetId:z.string().min(1).max(120).optional(),description:detail,widgets:z.array(widget).max(12)})).max(5),
  changes: z.array(z.object({
    tool: z.enum(['createField','createView','updateTable','updateField','deleteField','deleteTable','updateView','updateDashboard','updateWidget','updateRecords','deleteRecords','createRecords']),
    table:key.optional(), resourceId:z.string().min(1).max(120).optional(), title, payload:z.record(z.string(),z.unknown()),
  })).max(25).default([]),
});
export const planJSON = z.toJSONSchema(planSchema);
const computed = ['Formula','Lookup','Rollup','Attachment','User'];
const numeric = ['Number','Decimal','Currency','Percent','Rating','Year'];
function unique(items, property, where) {
  if (new Set(items.map(item=>item[property])).size !== items.length) throw Error(`${where}的 ${property} 重复。`);
}
export function validatePlan(raw, existing = {tables:[]}, creating = true) {
  const plan = planSchema.parse(raw);
  const check = (test, message) => { if (!test) throw Error(message); };
  if (creating) check(plan.tables.length && !plan.changes.length,'新建方案需要业务表，且不能修改已有资源。');
  else check(plan.tables.length || plan.relations.length || plan.dashboards.length || plan.changes.length,'修改方案没有实际变更。');
  unique([...existing.tables,...plan.tables], 'key','业务表');
  unique([...existing.tables,...plan.tables], 'title','业务表');
  unique(plan.relations,'key','关联');
  unique(plan.dashboards,'key','仪表盘');
  unique(plan.dashboards,'title','仪表盘');
  const tables = new Map([...existing.tables,...plan.tables].map(t=>[t.key,t]));
  const relationKeys = new Set(plan.relations.map(r=>r.key));
  for (const table of plan.tables) {
    unique(table.fields,'key',table.title);
    unique(table.fields,'title',table.title);
    check(!plan.generateSamples||!table.fields.some(f=>f.title==='模拟数据标识'),'模拟数据标识为系统追踪字段，请为业务字段选择其他名称。');
    unique(table.views,'key',table.title);
    unique(table.views,'title',table.title);
    unique(table.records,'key',table.title);
    check(table.fields[0]?.type === 'SingleLineText', `${table.title}首字段必须为单行文本，用于显示名称。`);
    if (!plan.generateSamples) table.records = [];
    else check(table.records.length>=5 && table.records.length<=10,`${table.title}需要 5–10 条模拟数据。`);
    const fields = new Map(table.fields.map(f=>[f.key,f]));
    for(const f of table.fields) {
      if (['SingleSelect','MultiSelect'].includes(f.type)) check(f.choices?.length && new Set(f.choices).size===f.choices.length, `${f.title}需要有效的枚举选项。`);
      if (f.type==='Formula') {
        const references=[...(f.formula??'').matchAll(/\{([^}]+)\}/g)].map(match=>match[1]);
        check(f.formula && references.every(ref=>table.fields.some(other=>other.title===ref && !computed.includes(other.type))),`${f.title}公式只能依赖已定义的基础字段。`);
      }
      if (['Lookup','Rollup'].includes(f.type)) {
        const rel=plan.relations.find(r=>r.key===f.relation && r.from===table.key);
        check(rel && tables.get(rel.to)?.fields.some(sf=>sf.key===f.sourceField && !computed.includes(sf.type)),`${f.title}引用的关联或目标字段不存在。`);
        if(f.type==='Rollup') check(f.aggregate,`${f.title}缺少汇总方式。`);
      }
    }
    const primary=table.fields[0].key;
    check(new Set(table.records.map(r=>r.values[primary])).size===table.records.length,`${table.title}模拟记录显示名称重复。`);
    for(const row of table.records) {
      check(typeof row.values[primary]==='string' && row.values[primary].trim(),`${table.title}模拟记录缺少显示名称。`);
      for(const [id,value] of Object.entries(row.values)) {
        const f=fields.get(id);
        check(f && !computed.includes(f.type),`模拟数据包含未知字段或计算字段 ${id}。`);
        if(value===null) continue;
        let valid=true;
        if(numeric.includes(f.type)) valid=typeof value==='number' && (f.type!=='Year'||Number.isInteger(value));
        else if(f.type==='Checkbox') valid=typeof value==='boolean';
        else if(f.type==='SingleSelect') valid=f.choices.includes(value);
        else if(f.type==='MultiSelect') valid=Array.isArray(value)&&value.every(v=>f.choices.includes(v));
        else if(f.type==='Date') valid=typeof value==='string' && /^\d{4}-\d{2}-\d{2}$/.test(value) && !Number.isNaN(Date.parse(value)) && new Date(value).toISOString().slice(0,10)===value;
        else if(f.type==='DateTime') valid=typeof value==='string' && !Number.isNaN(Date.parse(value));
        else if(f.type==='Email') {
          valid=typeof value==='string';
          if(valid&&!/^[^@\s]+@(?:[\w-]+\.)*example\.(com|org|net)$/i.test(value)) row.values[id]=`${table.key}-${row.key}@example.com`;
        }
        else if(f.type==='PhoneNumber') {
          valid=typeof value==='string';
          if(valid&&!/^\+1-202-555-01\d{2}$/.test(value)) row.values[id]=`+1-202-555-01${String(table.records.indexOf(row)).padStart(2,'0')}`;
        }
        else if(f.type==='URL') {
          valid=typeof value==='string';
          if(valid&&!/^https?:\/\/(?:[\w-]+\.)*example\.(com|org|net)(?:[/?#]|$)/i.test(value)) row.values[id]=`https://example.com/${table.key}/${row.key}`;
        }
        else if(f.type!=='JSON') valid=typeof value==='string';
        check(valid,`${table.title}的模拟数据「${f.title}」格式有误。`);
      }
    }
    for(const v of table.views) {
      const f=fields.get(v.field);
      check(!v.field || f,`视图 ${v.title} 引用了不存在的字段。`);
      check(v.type!=='kanban'||f?.type==='SingleSelect',`看板 ${v.title} 需要单选字段。`);
      check(!['calendar','timeline','gantt'].includes(v.type)||['Date','DateTime'].includes(f?.type),`${v.title} 需要日期字段。`);
      check(!v.sort||fields.has(v.sort.field),`视图 ${v.title} 的排序字段不存在。`);
      check(!v.filters||v.filters.every(filter=>fields.has(filter.field)),`视图 ${v.title} 的筛选字段不存在。`);
    }
  }
  for(const r of plan.relations) {
    check(relationKeys.has(r.key) && tables.has(r.from) && tables.has(r.to),`关联 ${r.title} 的表格不存在。`);
    check(!tables.get(r.from).fields.some(f=>f.title===r.title),`关联 ${r.title} 与字段重名。`);
    if(!plan.generateSamples) r.links=[];
    const allTargets=[];
    unique(r.links,'from',r.title);
    for(const link of r.links) {
      check(tables.get(r.from).records?.some(row=>row.key===link.from),`关联 ${r.title} 的起始模拟记录无效。`);
      check(link.to.every(to=>tables.get(r.to).records?.some(row=>row.key===to)) && new Set(link.to).size===link.to.length,`关联 ${r.title} 的目标模拟记录无效。`);
      check(!['mo','oo'].includes(r.type)||link.to.length===1,`关联 ${r.title} 每行只允许单个目标。`);
      allTargets.push(...link.to);
    }
    if(['om','oo'].includes(r.type)) check(new Set(allTargets).size===allTargets.length,`关联 ${r.title} 的目标记录无法重复关联。`);
  }
  for(const d of plan.dashboards) {
    if(creating) delete d.targetId;
    else check(!d.targetId||existing.dashboards?.some(x=>x.id===d.targetId&&x.title===d.title),`未找到已存在的仪表盘 ${d.title}。`);
    unique(d.widgets,'key',d.title);
    unique(d.widgets,'title',d.title);
    for(const w of d.widgets) {
      const t=tables.get(w.table);
      check(t,`图表 ${w.title} 的数据表不存在。`);
      const field=t.fields.find(f=>f.key===w.field);
      check(!w.field||field,`图表 ${w.title} 的指标字段不存在。`);
      check(w.aggregate==='count'||numeric.includes(field?.type)||field?.type==='Formula',`图表 ${w.title} 的聚合需要数值字段。`);
      check(w.type==='metric'||t.fields.some(f=>f.key===w.group),`图表 ${w.title} 缺少分组字段。`);
      check(!w.view||t.views?.some(v=>v.key===w.view),`图表 ${w.title} 引用了不存在的视图。`);
    }
  }
  return plan;
}
export function totals(p) {
  return {
    tables:p.tables.length, fields:p.tables.reduce((n,t)=>n+t.fields.length,0)+p.relations.length,
    records:p.tables.reduce((n,t)=>n+t.records.length,0), relations:p.relations.length,
    views:p.tables.reduce((n,t)=>n+t.views.length,0), dashboards:p.dashboards.length,
  };
}
