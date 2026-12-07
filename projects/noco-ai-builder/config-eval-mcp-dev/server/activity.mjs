import {z} from 'zod';
import {all,get,put} from './desk-storage.mjs';
const shape=z.object({id:z.string().uuid(),event:z.enum(['send','plan','confirm','diff','delivery','open','cancel']),version:z.number().int().positive().nullable(),at:z.string().datetime()}).strict();
export function recordActivity(session,body){
  const event=shape.parse(body);
  try{return get('activity',event.id);}catch(e){if(e.status!==404)throw e;}
  return put('activity',event.id,{...event,sessionId:session.id,taskId:session.run?.version===event.version?session.run.id:null,mode:session.mode,source:'workbench'},{trusted:true});
}
export function activityRows(sessionId){
  const traces=all('traces');
  return all('activity').filter(e=>!sessionId||e.sessionId===sessionId).sort((a,b)=>b.at.localeCompare(a.at)).map(e=>({...e,
    traces:traces.filter(t=>t.sessionId===e.sessionId&&(e.version==null||t.planVersion===e.version)).map(t=>({id:t.id,phase:t.phase}))}));
}
