// Read back only a confirmed, locally created base. Verification is independent of the model's final text.
import { isDeepStrictEqual as equal } from 'node:util';
const list=(data,key)=>[data,data?.[key],data?.list,data?.items,data?.data].find(Array.isArray) ?? [];
const title=x=>x?.title ?? x?.name;
const id=x=>x?.id ?? x?.Id;
export async function verifyPlan(item,baseId,read,deletedTableTitles=new Set()) {
  const checks=[];
  const result={status:'unverified',checks,baseId};
  const check=(type,name,match)=>checks.push({type,name,match:Boolean(match)});
  const p=item.plan;
  const planTableByKey=new Map((p.tables??[]).map(t=>[t.key,t]));
  try {
    if (!baseId) throw Error('没有已确认方案创建的新应用 ID。');
    const bases=list(await read('listBases',{workspaceId:item.workspaceId}),'bases');
    if (!bases.some(b=>id(b)===baseId && title(b)===p.name)) throw Error('只读查询未证实目标应用名称和工作空间。');
    const schema=await read('getBaseSchema',{baseId});
    const tables=new Map(), records=new Map();
    for (const t of p.tables) {
      const actual=list(schema,'tables').find(x=>title(x)===t.title);
      // 删除场景：Agent 按指令删除了该表（deleteTable 返回 title），最终不存在属预期，不判缺失。
      check('table',t.title,Boolean(actual)||deletedTableTitles.has(t.title));
      if (!actual) continue;
      tables.set(t.key,actual);
      for (const f of t.fields) {
        const field=actual.fields?.find(x=>title(x)===f.title);
        const options=field?.options ?? {};
        const choices=options.choices?.map(title);
        check('field',t.title+'/'+f.title,field?.type===f.type &&
          (!f.choices || equal(choices,f.choices)) && (!f.formula || options.formula===f.formula) &&
          (f.default_value===undefined || equal(field?.default_value,f.default_value)) &&
          (f.unique===undefined || field?.unique===f.unique));
        if (['Rollup','Lookup'].includes(f.type)) check('computed_config',f.title,false);
      }
      for (const v of t.views) {
        const actualView = actual.views?.find(x => title(x) === v.title);
        check('view', t.title+'/'+v.title, actualView && actualView.type === v.type);
        if (!actualView || !(v.filters?.length || v.sort || v.field)) continue;
        const viewId = id(actualView);
        if (!viewId) { check('view_config_unreadable', v.title, false); continue; }
        // 计划字段 key → 实际字段 id，用于视图排序/筛选/目标字段的回读比对。
        const keyToFieldId = new Map();
        for (const f of t.fields) {
          const field = actual.fields?.find(x => title(x) === f.title);
          if (field) keyToFieldId.set(f.key, id(field));
        }
        try {
          let ok = true;
          if (v.sort) {
            const sorts = list(await read('listSorts', { baseId, viewId }), 'sorts');
            ok &&= sorts.some(s => s.field_id === keyToFieldId.get(v.sort.field) && s.direction === v.sort.direction);
          }
          if (v.filters?.length) {
            const filters = list(await read('listFilters', { baseId, viewId }), 'filters');
            ok &&= v.filters.every(pf => filters.some(f => f.field_id === keyToFieldId.get(pf.field) &&
              String(f.operator ?? '').toLowerCase() === String(pf.operator).toLowerCase()));
          }
          if (v.field) {
            // 看板/日历/画廊的目标字段在本平台接口中未稳定暴露，按不可观察处理，不判失败。
            check('view_config_unreadable', v.title, false);
            continue;
          }
          check('view_config', v.title, ok);
        } catch {
          check('view_config_unreadable', v.title, false);
        }
      }
      if (!t.records.length) continue;
      const data=list(await read('queryRecords',{baseId,tableId:id(actual),pageSize:100}),'records');
      for (const row of t.records) {
        const primary=t.fields[0];
        const matches=data.filter(r=>(r.fields??r)[primary.title]===row.values[primary.key]);
        const found=matches.length===1 && matches[0];
        check('record',t.title+'/'+row.key,found && Object.entries(row.values).every(([k,v])=>{
          const f=t.fields.find(f=>f.key===k);
          return equal((found.fields??found)[f.title],v);
        }));
        if (found) records.set(t.key+':'+row.key,id(found));
      }
    }
    for (const rel of p.relations) {
      const from=tables.get(rel.from),to=tables.get(rel.to);
      const f=from?.fields.find(f=>title(f)===rel.title);
      // 删除场景：关联任一端表已被按指令删除，则该关联不再存在属预期，不判缺失。
      if (deletedTableTitles.has(planTableByKey.get(rel.from)?.title) || deletedTableTitles.has(planTableByKey.get(rel.to)?.title)) {
        check('relation',rel.from+'/'+rel.title,true);
        continue;
      }
      const match=f && to && ['Links','LinkToAnotherRecord'].includes(f.type) && f.options?.relation_type===rel.type && f.options?.related_table_id===id(to);
      check('relation',rel.from+'/'+rel.title,match);
      if (!match) continue;
      for (const link of rel.links) {
        const recordId=records.get(rel.from+':'+link.from);
        let linked=[];
        if (recordId!=null) {
          const data=await read('listLinkedRecords',{baseId,tableId:id(from),fieldId:id(f),recordId,limit:100});
          linked=data?.record ? [data.record] : list(data,'records');
        }
        check('link',rel.from+'/'+link.from,link.to.every(k=>linked.some(row=>String(id(row))===String(records.get(rel.to+':'+k)))));
      }
    }
    if (p.dashboards.length) {
      const data=list(await read('listDashboards',{baseId}),'dashboards');
      for (const d of p.dashboards) {
        const dashboard=data.find(x=>title(x)===d.title);
        check('dashboard',d.title,dashboard);
        if (dashboard && d.widgets.length) {
          const ws=list(await read('listWidgets',{baseId,dashboardId:id(dashboard)}),'widgets');
          for (const w of d.widgets) {
            check('widget',w.title,ws.some(x=>title(x)===w.title));
            check('widget_config',w.title,false);
          }
        }
      }
    }
    result.status=checks.every(c=>c.match)?'verified':'partial';
    try {
      const data=await read('getAppUrl',{baseId,kind:'base'});
      if (typeof data?.url==='string' && /^https?:\/\//.test(data.url)) result.url=data.url;
    } catch { /* Resource verification is independent of its navigation URL. */ }
  } catch(error) {result.error=error.message;}
  return result;
}
