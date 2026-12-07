import {isDeepStrictEqual} from 'node:util';

export function viewConsistency(view, actual, table, readback) {
  if(!actual) return false;
  if(String(actual.type).toLowerCase()!==view.type) return false;
  const observed=readback.viewConfiguration?.[actual.id];
  if(!observed) return null;
  const fieldId=key=>table.fields.find(field=>field.key===key)?.actualId;
  const options=observed.detail?.options??actual.options;
  const checks=[];
  if(view.type==='kanban') checks.push(options&&fieldId(view.field)?
    (options.stack_by?.field_id??options.stack_by)===fieldId(view.field):null);
  if(['calendar','gantt','timeline'].includes(view.type)) checks.push(options&&fieldId(view.field)?
    options.date_ranges?.some(range=>range.start_date_field_id===fieldId(view.field))===true:null);
  if(view.sort) checks.push(Array.isArray(observed.sorts)&&fieldId(view.sort.field)?
    observed.sorts.length===1&&observed.sorts[0].field_id===fieldId(view.sort.field)&&observed.sorts[0].direction===view.sort.direction:null);
  const desired=view.filters??[];
  const simplify=filter=>[filter.field_id,filter.operator,filter.value??null];
  if(Array.isArray(observed.filters)) {
    const filters=observed.filters;
    if(!desired.length) checks.push(filters.length===0);
    else if(filters.some(filter=>filter.filters||filter.children||filter.sub_operator||filter.logical_op?.toLowerCase()==='or')) checks.push(null);
    else {
      const expected=desired.map(filter=>[fieldId(filter.field),filter.operator,filter.value??null]);
      const normalized=items=>items.map(item=>JSON.stringify(item)).sort();
      checks.push(expected.some(part=>!part[0])?null:
        isDeepStrictEqual(normalized(filters.map(simplify)),normalized(expected)));
    }
  } else checks.push(null);
  return checks.includes(false)?false:checks.includes(null)?null:true;
}
