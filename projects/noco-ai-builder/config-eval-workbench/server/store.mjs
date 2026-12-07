import { mkdirSync, readFileSync, writeFileSync, renameSync, chmodSync } from 'node:fs';
import { randomUUID } from 'node:crypto';

const dir=process.env.DATA_DIR || '.data';
mkdirSync(dir,{recursive:true,mode:0o700});
const path=`${dir}/state.json`;
let state;
try { state=JSON.parse(readFileSync(path,'utf8')); }
catch(error) { if(error.code!=='ENOENT') throw error; state={sessions:{},mock:{bases:[]},settings:{}}; }
export const db=state;
export const uid=()=>randomUUID();
export function save() {
  writeFileSync(path+'.new', JSON.stringify(db), {mode:0o600});
  chmodSync(path+'.new',0o600);
  renameSync(path+'.new',path);
}
export const stamp=()=>new Date().toISOString();
for(const s of Object.values(db.sessions)) {
  if(s.current) {
    const index=s.versions.findIndex(v=>v.version===s.current.version);
    if(index>=0) s.versions[index]=s.current;
  }
  if(!Object.hasOwn(s,'baseTitle')&&s.baseId) {
    s.baseTitle=s.baseline?.title??s.current?.plan.name??s.title;
  }
  const legacyTarget=s.current?s.current.baseId:s.baseId;
  for(const m of s.messages) {
    if(Object.hasOwn(m,'baseId')) continue;
    const version=m.version!==undefined?s.versions.find(v=>v.version===m.version):null;
    m.baseId=(version?version.baseId:legacyTarget)??null;
  }
  if(s.run?.status==='running') {
    s.run.status='stopped';
    s.run.finished=stamp();
    for(const t of s.run.tasks) if(['waiting','running','retrying'].includes(t.status)) {
      if(t.requestStarted&&t.status!=='waiting') t.uncertain=true;
      t.status='stopped';
    }
    if(s.run.readback==='running') s.run.readback='unverified';
  }
  s.thinking=false;
}
save();
