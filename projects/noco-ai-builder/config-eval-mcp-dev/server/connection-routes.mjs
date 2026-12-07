import { catalogEntry } from './tool-catalog.mjs';
import express from 'express';
import { z } from 'zod';
import { operator } from './prompt-registry.mjs';
import { db, save, uid, stamp } from './store.mjs';
import { destination,find,headers,registry,scope,summary } from './connections.mjs';
import { connect,readWorkspace,redact,toolAccess } from './mcp.mjs';

export const connections=express.Router();
connections.use((req,res,next)=>{operator(req,true);next();});
connections.get('/',(_req,res)=>res.json(registry.items.map(summary)));
const fields=z.object({name:z.string().trim().min(1).max(80),environment:z.string().trim().min(1).max(80),auth:z.enum(headers),url:z.string().max(4096).optional(),token:z.string().max(8000).optional()}).strict();
function record(id){const r=find(id);if(!r)throw Error('连接不存在。');return r;}
function edit(req,res){
  const data=fields.parse(req.body);
  const creating=!req.params.id;
  const r=creating?{id:uid(),version:0}:record(req.params.id);
  const url=destination(data.url||r.url);
  const token=data.token??(url===r.url&&r.auth===data.auth?r.token:'');
  if(creating||r.url!==url||r.token!==token||r.auth!==data.auth){
    Object.assign(r,{version:r.version+1,status:'unverified',checked:null,catalogAt:null,catalogFailed:false,catalogId:null,tools:[],workspaces:[],testId:null});
    if(registry.active===r.id)registry.active=null;
  }
  Object.assign(r,{...data,url,token});
  if(creating) registry.items.push(r);
  save();res.json(summary(r));
}
connections.post('/',edit);
connections.put('/:id',edit);
async function discover(req,res){
  const verifying=req.path.endsWith('/test');
  const r=record(req.params.id),testId=uid(),snapshot={...r};
  if(!verifying&&r.status!=='verified')return res.status(409).json({error:'请先验证连接。'});
  r.catalogId=testId;
  if(verifying)r.testId=testId;
  let adapter,tools=[],workspaces=[],ok=false;
  try{
    destination(snapshot.url);
    await scope.run({testing:snapshot},async()=>{
      adapter=await connect('live',{refreshTools:true});
      tools=adapter.tools.map(catalogEntry);
      if(verifying&&adapter.tools.some(t=>t.name==='listWorkspaces'))workspaces=redact((await readWorkspace(adapter)).workspaces);
      ok=true;
    });
  }catch{}finally{await adapter?.close().catch(()=>{});}
  if(r.version!==snapshot.version||(verifying?r.testId:r.catalogId)!==testId)return res.status(409).json({error:'配置或测试已更新。'});
  if(r.catalogId===testId){
    r.catalogFailed=!ok;
    if(ok)Object.assign(r,{tools,catalogAt:stamp()});
  }
  if(verifying){
    Object.assign(r,{status:ok?'verified':'failed',checked:stamp(),workspaces});
    if(!ok&&registry.active===r.id)registry.active=null;
  }
  save();res.json(summary(r));
}
connections.post('/:id/test',discover);
connections.post('/:id/catalog/refresh',discover);
connections.post('/:id/activate',(req,res)=>{
  const r=record(req.params.id);
  if(r.status!=='verified')return res.status(409).json({error:'请先验证当前配置。'});
  destination(r.url);registry.active=r.id;save();res.json(summary(r));
});
