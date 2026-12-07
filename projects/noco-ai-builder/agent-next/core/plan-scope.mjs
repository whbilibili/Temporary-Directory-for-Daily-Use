// Record observed writes against a reviewed plan. This is trace metadata only;
// MCP APIToken permissions remain the source of business authorization.
import { isDeepStrictEqual as equal } from 'node:util';
const keys = (obj, allowed) => Object.keys(obj).every(k => allowed.includes(k));
function matchesField(field, spec) {
  if (!spec || !field || field.title !== spec.title || field.type !== spec.type ||
      !keys(field, ['title','type','description','default_value','unique','options'])) return false;
  if (field.options && !equal(field.options, spec.choices ? {choices:spec.choices.map(title => ({title}))} : spec.formula ? {formula:spec.formula} : null)) return false;
  return ['description','default_value','unique'].every(key => field[key] === undefined || field[key] === spec[key]);
}
export function planScope(item) {
  const p = item.plan;
  const tables = new Map();
  const spent = new Set();
  const fieldIds = new Map();
  const viewIds = new Map();
  const rows = new Map();
  const dashboards = new Map();
  const tableId = key => [...tables].find(([,t])=>t?.key===key)?.[0];
  const objectId = data => data?.id ?? data?.Id;
  const list = (data,key) => [data,data?.[key],data?.list,data?.resources,data?.data].find(Array.isArray) ?? [];
  const logical = (table,key) => table.key+':'+key;
  function rememberFields(table, fields) {
    for (const f of fields) {
      const spec=table.fields.find(s=>s.title===(f.title??f.name)) ?? p.relations.find(r=>r.title===(f.title??f.name) && r.from===table.key);
      if (spec && objectId(f)) fieldIds.set(logical(table,spec.key),objectId(f));
    }
  }
  function rememberViews(table,views) {
    const unnamed=views.filter(v=>String(v.type??v.view_type).toLowerCase()==='grid');
    for (const spec of table.views) {
      const matches=views.filter(v=>(v.title??v.name)===spec.title && String(v.type??v.view_type).toLowerCase()===spec.type);
      const v=matches.length===1 ? matches[0] : spec===table.views.find(s=>s.type==='grid' && !s.filters?.length) && unnamed.length===1 ? unnamed[0] : null;
      if (v && objectId(v)) viewIds.set(logical(table,spec.key),objectId(v));
    }
  }
  function rememberRows(table,records) {
    const primary=table.fields[0];
    for (const r of records) {
      const data=r.fields ?? r;
      const spec=table.records.find(row=>row.values[primary.key]===data[primary.title]);
      if (spec && objectId(r)!=null) rows.set(logical(table,spec.key),objectId(r));
    }
  }
  let base;
  return {
    reserve(name, a) {
      let slots;
      if (name === 'createBase' && a.workspaceId === item.workspaceId && a.title === p.name &&
          keys(a, ['title','workspaceId','description','idempotency_key'])) slots = ['base'];
      if (base && a.baseId === base) {
        const table = tables.get(a.tableId);
        if (name === 'createTable' && keys(a,['baseId','title','description','fields'])) {
          const t = p.tables.find(t => t.title === a.title);
          if (t && (a.fields ?? []).every(f => matchesField(f,t.fields.find(s=>s.title===f.title)))) slots = ['table:'+t.key,...(a.fields??[]).map(f=>'field:'+t.key+':'+f.title)];
        }
        if (table && name === 'createField' && keys(a,['baseId','tableId','field'])) {
          const f = a.field;
          const rel = p.relations.find(r=>r.from===table.key && r.title===f.title);
          const to = tables.get(f.options?.related_table_id);
          if (matchesField(f,table.fields.find(s=>s.title===f.title)) || (rel && to?.key===rel.to &&
              f.type==='LinkToAnotherRecord' && keys(f,['type','title','options']) &&
              equal(f.options,{relation_type:rel.type,related_table_id:f.options.related_table_id}))) slots = ['field:'+table.key+':'+f.title];
        }
        if (table && name==='createRecords' && p.generateSamples && keys(a,['baseId','tableId','records','returnFields'])) {
          const rows = table.records.map(r=>({key:r.key, fields:Object.fromEntries(Object.entries(r.values).map(([k,v])=>[table.fields.find(f=>f.key===k).title,v]))}));
          const matched = a.records?.map(r=>keys(r,['fields']) && rows.find(x=>equal(x.fields,r.fields)));
          if (matched?.length && matched.every(Boolean)) slots=matched.map(r=>'record:'+table.key+':'+r.key);
        }
        if (table && name==='createView' && keys(a,['baseId','tableId','type','title','options'])) {
          const view=table.views.find(v=>v.title===a.title && v.type===a.type);
          if (view && !viewIds.has(logical(table,view.key))) {
            const field=view.field && fieldIds.get(logical(table,view.field));
            const options=view.type==='kanban' ? {stack_by:field} :
              ['calendar','gantt','timeline'].includes(view.type) ? {date_ranges:[{start_date_field_id:field}]} : undefined;
            if (equal(options,a.options)) slots=['view:'+table.key+':'+view.key];
          }
        }
        if (a.viewId && ['addSort','replaceFilters'].includes(name)) {
          for (const t of tables.values()) {
            const v=t.views.find(v=>viewIds.get(logical(t,v.key))===a.viewId);
            if (name==='addSort' && v?.sort && keys(a,['baseId','viewId','direction','field_id']) &&
                a.field_id===fieldIds.get(logical(t,v.sort.field)) && a.direction===v.sort.direction) slots=['sort:'+t.key+':'+v.key];
            if (name==='replaceFilters' && v?.filters?.length && keys(a,['baseId','viewId','filter'])) {
              const filters=v.filters.map(f=>({field_id:fieldIds.get(logical(t,f.field)),operator:f.operator,value:f.value}));
              if (equal(a.filter,{group_operator:'AND',filters})) slots=['filters:'+t.key+':'+v.key];
            }
          }
        }
        if (name==='updateView' && keys(a,['baseId','viewId','title'])) {
          for (const [,t] of tables) {
            const v=t.views.find(v=>v.title===a.title && viewIds.get(logical(t,v.key))===a.viewId);
            if (v) slots=['rename:'+t.key+':'+v.key];
          }
        }
        if (name==='linkRecords' && table && keys(a,['baseId','tableId','fieldId','records'])) {
          const rel=p.relations.find(r=>r.from===table.key && fieldIds.get(logical(table,r.key))===a.fieldId);
          const target=rel && tables.get(tableId(rel.to));
          if (target && a.records?.length) {
            const links=a.records.map(row=>{
              const spec=rel.links.find(l=>rows.get(logical(table,l.from))===row.id);
              if (!spec || !keys(row,['id','links']) || !row.links?.length ||
                  !row.links.every(link=>keys(link,['id']) && spec.to.some(k=>rows.get(logical(target,k))===link.id))) return null;
              return row.links.map(link=>'link:'+rel.key+':'+row.id+':'+link.id);
            });
            if (links.every(Boolean)) slots=links.flat();
          }
        }
        if (name==='createWidget' && keys(a,['baseId','dashboardId','title','type','table_id','view_id','options','position'])) {
          const d=dashboards.get(a.dashboardId);
          const widget=d?.widgets.find(w=>w.title===a.title);
          const t=tables.get(a.table_id);
          if (widget && t?.key===widget.table && (widget.view ? viewIds.get(logical(t,widget.view))===a.view_id : !a.view_id)) {
            const metric=widget.aggregate==='count'?{type:'count',aggregation:'count'}:
              {type:'summary',field_id:fieldIds.get(logical(t,widget.field)),aggregation:widget.aggregate};
            const data_source=widget.view?'view':'table';
            const axis={field_id:fieldIds.get(logical(t,widget.group))};
            const data=['pie','donut'].includes(widget.type)?{category:axis,value:metric}:
              {x_axis:axis,y_axis:{fields:[{field_id:fieldIds.get(logical(t,widget.field??widget.group)),aggregation:widget.aggregate}]}};
            const options=widget.type==='metric'?{data_source,metric}:{chart_type:widget.type,data_source,data};
            if (a.type===(widget.type==='metric'?'metric':'chart') && equal(a.options,options)) slots=['widget:'+d.key+':'+widget.key];
          }
        }
        if (name==='createDashboard' && keys(a,['baseId','title','description']) && p.dashboards.some(d=>d.title===a.title)) slots=['dashboard:'+a.title];
      }
      if (!slots || slots.some(k=>spent.has(k)) || new Set(slots).size!==slots.length) return false;
      slots.forEach(k=>spent.add(k));
      return true;
    },
    observed(name,a,data) {
      if (name==='createBase') base=data?.id ?? data?.base?.id ?? data?.data?.id;
      if (!data || !base || a.baseId!==base) return;
      if (name==='createTable') {
        const id=data?.id ?? data?.table?.id ?? data?.data?.id;
        const t=p.tables.find(t=>t.title===a.title);
        if (id && t) {
          tables.set(id,t);
          rememberViews(t,data.views??[]);
          rememberFields(t,data.fields??[]);
        }
      }
      const table=tables.get(a.tableId);
      if (name==='getBaseSchema') for (const schema of list(data,'tables')) {
        const t=tables.get(schema.id);
        if (t) {rememberViews(t,schema.views??[]);rememberFields(t,schema.fields??[]);}
      }
      if (name==='createDashboard') {
        const id=objectId(data.dashboard ?? data);
        const d=p.dashboards.find(d=>d.title===a.title);
        if (id && d) dashboards.set(id,d);
      }
      if (table) {
        if (name==='listFields' || name==='getTableSchema') rememberFields(table,list(data,'fields'));
        if (name==='createField') rememberFields(table,[{...a.field,id:objectId(data.field ?? data)}]);
        if (name==='listViews' || name==='getTableSchema') rememberViews(table,list(data,'views'));
        if (name==='queryRecords' || name==='createRecords') rememberRows(table,list(data,'records'));
      }
    }
  };
}
