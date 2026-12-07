import { AsyncLocalStorage } from 'node:async_hooks';
import { db, save, uid } from './store.mjs';

export const headers=['xc-mcp-token','x-api-key','Authorization','xc-token'];
export const scope=new AsyncLocalStorage();
export const registry=db.connections??={active:null,items:[]};
export const binding=r=>r&&({id:r.id,version:r.version});
export const find=id=>registry.items.find(r=>r.id===id);
export const active=()=>find(registry.active);
export function resolveBinding(b){
  const r=find(b?.id);
  return r&&r.version===b.version&&r.status==='verified'?r:null;
}
export function selected(){
  const context=scope.getStore();
  return context?.testing??resolveBinding(context?context.binding:binding(active()));
}
export function destination(raw){
  let u;
  try{u=new URL(raw);}catch{throw Error('地址无效。');}
  const allowed=(process.env.MCP_ALLOWED_ORIGINS??'').split(',').map(s=>s.trim());
  if(!allowed.includes(u.origin)||u.username||u.password||u.hash||
    !(u.protocol==='https:'||u.protocol==='http:'&&['127.0.0.1','[::1]'].includes(u.hostname))) throw Error('地址须属于服务端许可的 MCP 来源。');
  return u.href;
}
if(!registry.migrated){
  const old=db.settings;
  const url=old.url??process.env.NOCODB_MCP_URL;
  if(url&&!old.disconnected){
    const r={id:uid(),version:1,name:'原有连接',environment:'原有环境',url,token:old.token??process.env.NOCODB_MCP_TOKEN??'',auth:old.auth??process.env.NOCODB_MCP_AUTH_HEADER??headers[0],workspace:old.workspace??process.env.NOCODB_WORKSPACE_ID??'',status:'unverified'};
    registry.items.push(r);
    for(const s of Object.values(db.sessions)) if(s.mode==='live') s.mcpBinding=binding(r);
  }
  for(const k of ['url','token','auth','workspace']) delete old[k];
  registry.migrated=true;
  save();
}
export function summary(r){
  let address='地址无效';
  try{address=new URL(r.url).origin+'/…';}catch{}
  return {id:r.id,version:r.version,name:r.name,environment:r.environment,address,auth:r.auth,status:r.status,checked:r.checked,workspaces:r.workspaces??[],catalogAt:r.catalogAt??(r.status==='verified'?r.checked:null),catalogFailed:r.catalogFailed??false,tools:r.tools??[],active:r.id===registry.active};
}
