import {list,idOf,labelOf} from './mcp.mjs';
import {classifyFieldAbsence,readFailure} from './react-readback.mjs';
import {observe} from './observe.mjs';

export async function verifyTaskDelivery(mcp,session,options){
  const {run,current}=session,plan=current.plan,map=run.mapping,checks=[];
  let failure;
  function check(key,expected,actual,absent){
    const comparison=actual==null||(Array.isArray(actual)&&actual.some(v=>v==null))?'missing':JSON.stringify(expected)===JSON.stringify(actual)?'match':'mismatch';
    const category=comparison==='match'?'match':comparison==='mismatch'?'conflict':absent??'insufficient';
    const fact=options?{taskId:key,category,comparison:category==='conflict'||category==='confirmed-missing'?'mismatch':comparison,status:category==='match'?'success':'failed'}:
      {taskId:key,comparison,expected,actual:actual??null,status:comparison==='match'?'success':'failed'};
    checks.push(fact);observe('readback',fact);
  }
  try{
    const bases=list(await mcp.call('listBases',{workspaceId:session.workspaceId}),'bases');
    const base=bases.find(b=>idOf(b)===map.base);
    check('delivery/base',current.baseId?current.target.application:plan.name,base&&labelOf(base));
    if(base){
      const tables=list(await mcp.call('getTablesList',{baseId:map.base}),'tables');
      for(const t of plan.tables){
        const tableId=map['table:'+t.key],row=tables.find(r=>idOf(r)===tableId);
        check('delivery/table/'+t.key,t.title,row&&labelOf(row));
        if(!row)continue;
        const result=await mcp.call('listFields',{baseId:map.base,tableId});
        const fields=list(result,'fields');
        for(const f of t.fields){
          const actual=fields.find(r=>idOf(r)===map['field:'+t.key+':'+f.key]);
          check('delivery/field/'+t.key+'/'+f.key,[f.title,f.type,...(f.choices??[])],actual&&[labelOf(actual),actual.type??actual.uidt,...(f.choices?(actual.options?.choices?.map(c=>c.title)??[null]):[])],options&&!actual?classifyFieldAbsence(result,fields,f):undefined);
        }
        for(const rel of plan.relations.filter(r=>r.from===t.key)){
          const actual=fields.find(r=>idOf(r)===map['relation:'+rel.key]);
          check('delivery/relation/'+rel.key,[rel.title,'LinkToAnotherRecord',rel.type,map['table:'+rel.to]],actual?.options&&[labelOf(actual),actual.type==='Links'?'LinkToAnotherRecord':actual.type,actual.options.relation_type,actual.options.related_table_id]);
        }
      }
    }
  }catch(error){failure=readFailure(error);check('delivery/read','结构读取完成',null);}
  run.deliveryCheck={...(options&&failure?{failure}:{}),status:checks.some(c=>c.comparison==='mismatch')?'mismatch':checks.some(c=>c.comparison==='missing')?'unverified':'verified',checks};
}
