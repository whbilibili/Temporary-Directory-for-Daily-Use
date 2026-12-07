import {readFile,writeFile} from 'node:fs/promises';
import {Client} from '@modelcontextprotocol/sdk/client/index.js';
import {StreamableHTTPClientTransport} from '@modelcontextprotocol/sdk/client/streamableHttp.js';
const state=JSON.parse(await readFile('.data-preview/state.json','utf8'));
const reg=state.connections,r=reg?.items.find(c=>c.id===reg.active&&c.status==='verified');
const facts={at:new Date().toISOString(),registered:Boolean(r),handshake:false,discovery:false,reads:[],writeCalls:0};
const client=new Client({name:'abs-stage5-readonly-discovery',version:'0.1'});
try{
  if(!r)throw Error('NO_ACTIVE');
  const url=new URL(r.url);
  if(url.protocol!=='https:'||url.username||url.password)throw Error('UNSAFE_ENDPOINT');
  if(!['Authorization','xc-token','x-api-key','xc-mcp-token'].includes(r.auth))throw Error('UNSUPPORTED_AUTH');
  const headers=r.token?{[r.auth]:r.auth==='Authorization'?'Bearer '+r.token:r.token}:{};
  const transport=new StreamableHTTPClientTransport(url,{requestInit:{headers,redirect:'error'},fetch:(u,o)=>fetch(u,{...o,signal:AbortSignal.any([...(o.signal?[o.signal]:[]),AbortSignal.timeout(120000)])})});
  await client.connect(transport,{timeout:25000});facts.handshake=true;
  const names=[];let cursor;
  do{const page=await client.listTools(cursor?{cursor}:undefined,{timeout:120000});names.push(...page.tools.map(t=>t.name));cursor=page.nextCursor;}while(cursor);
  facts.discovery=true;facts.toolCount=names.length;facts.advertised=Object.fromEntries(['listWorkspaces','listBases','createBase','createTable','createField','listFields','getTablesList','getAppUrl'].map(n=>[n,names.includes(n)]));
  if(names.includes('listWorkspaces')){
    const response=await client.callTool({name:'listWorkspaces',arguments:{}},undefined,{timeout:25000});
    facts.reads.push({name:'listWorkspaces',success:!response.isError});
    if(!response.isError){const data=response.structuredContent??JSON.parse(response.content.find(x=>x.type==='text').text);const rows=Array.isArray(data)?data:data.workspaces??data.list??data.items??data.data;
    if(Array.isArray(rows))facts.visibleWorkspaceCount=rows.length;}
  }
}catch(e){facts.failureStage=!facts.handshake?'握手':!facts.discovery?'工具发现':'只读检查';facts.errorType=e.name;facts.statusCode=Number.isInteger(e.code)?e.code:null;}
finally{await client.close().catch(()=>{});}
console.log(JSON.stringify(facts));
await writeFile('evaluation/abs-v0.1/real-discovery-'+Date.now()+'.json',JSON.stringify(facts,null,2)+'\n',{flag:'wx'});
