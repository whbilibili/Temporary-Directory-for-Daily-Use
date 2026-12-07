import { connect, list, idOf, labelOf } from '../server/mcp.mjs';
import { snapshot } from '../server/modify.mjs';
import { digest, errorDetail, timestamp } from './evidence.mjs';
import { observeViews } from './capture-view-configuration.mjs';

function ordered(value) {
  if (Array.isArray(value)) return value.map(ordered);
  if (!value || typeof value !== 'object') return value;
  return Object.fromEntries(Object.keys(value).sort().map(key => [key, ordered(value[key])]));
}

export const stateDigest = value => digest(JSON.stringify(ordered(value)));

async function readRows(mcp, baseId, table) {
  const args = {baseId, tableId: table.id};
  const { count } = await mcp.call('countRecords', args);
  if (!Number.isSafeInteger(count) || count < 0 || count > 5000) throw Error('记录数未知或超出评测快照 5000 行保护值。');
  const rows = [];
  for (let page = 1; page <= Math.max(1, Math.ceil(count / 100)); page++) {
    rows.push(...list(await mcp.call('queryRecords', {...args, pageSize:100, page}), 'records'));
  }
  if (rows.length !== count || new Set(rows.map(idOf)).size !== count) throw Error('快照行数或分页 ID 不一致。');
  return rows.map(row => ({id:idOf(row),fields:Object.fromEntries(Object.entries(row.fields ?? {})
    .filter(([k]) => !['CreatedAt','UpdatedAt','CreatedBy','LastModifiedBy'].includes(k)))}))
    .sort((a,b) => String(a.id).localeCompare(String(b.id)));
}

export async function captureWorkspace(workspaceId, targetBase, {observations=true,targetOnly=false,widgetFilters=false,linkedRows=false,viewConfiguration=false}={}) {
  const state = {at:timestamp(),workspaceId,bases:[]};
  const mcp = await connect('live');
  try {
    const bases = list(await mcp.call('listBases', {workspaceId}), 'bases');
    if (targetBase && !bases.some(b => idOf(b) === targetBase)) throw Error('回读目标不在当前工作空间。');
    for (const base of bases) {
      const baseId = idOf(base);
      if (targetOnly && baseId !== targetBase) continue;
      const item = {id:baseId,title:labelOf(base)};
      state.bases.push(item);
      try {
        const data = await snapshot(mcp, baseId);
        for (const t of data.tables) {
          t.rows = await readRows(mcp, baseId, t);
          t.recordCount = t.rows.length;
        }
        item.fingerprint = stateDigest(data);
        if (baseId === targetBase) {
          item.data = data;
          if(viewConfiguration) data.viewConfiguration=await observeViews(mcp,baseId,data.tables.flatMap(table=>table.views));
          if (observations) for (const d of data.dashboards) for (const w of d.widgets) {
            try { w.observedData = await mcp.call('getWidgetData', {baseId,widgetId:w.id}); }
            catch (error) { w.observationError = errorDetail(error); }
          }
          if(widgetFilters) {
            data.widgetFilters={};
            data.widgetFilterErrors={};
            const viewIds=new Set(data.dashboards.flatMap(d=>d.widgets.map(w=>w.view_id)).filter(Boolean));
            for(const viewId of viewIds) {
              try { data.widgetFilters[viewId]=list(await mcp.call('listFilters',{baseId,viewId}),'filters'); }
              catch(error) { data.widgetFilterErrors[viewId]=errorDetail(error); }
            }
          }
          if(linkedRows) {
            data.linkedRows={};
            data.linkObservationErrors={};
            for(const table of data.tables) for(const field of table.fields) {
              const relationType=field.options?.relation_type;
              const owner=data.tables.find(candidate=>candidate.id===field.options?.related_table_id);
              if(!['Links','LinkToAnotherRecord'].includes(field.type)||
                !(relationType==='mo'&&/候选人/.test(table.title)&&/岗位|职位/.test(owner?.title??'')||
                  relationType==='om'&&/岗位|职位/.test(table.title)&&/候选人/.test(owner?.title??''))) continue;
              try {
                const rows=[];
                for(const row of table.rows) {
                  const response=await mcp.call('listLinkedRecords',{baseId,tableId:table.id,fieldId:field.id,recordId:row.id,limit:100});
                  if(response.next_offset!=null) throw Error('岗位关联回读超过单次分页，统计需要完整记录。');
                  const records=response.record!==undefined?(response.record?[response.record]:[]):list(response,'records');
                  rows.push({sourceId:row.id,targetIds:records.map(idOf)});
                }
                data.linkedRows[field.id]=rows;
              } catch(error) { data.linkObservationErrors[field.id]=errorDetail(error); }
            }
          }
        }
      } catch (error) { item.observationError = errorDetail(error); }
    }
    return state;
  } finally { await mcp.close(); }
}
