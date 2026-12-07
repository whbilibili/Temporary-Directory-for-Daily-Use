import {redact,toolAccess} from './mcp.mjs';
const sensitive=/authorization|headers?|password|secret|token|api.?key|signature|cookie|credential/i;
function clean(value){
  if(typeof value!=='string')return '';
  return redact(value).replace(/https?:\/\/[^\s<>"']+/gi,'[地址已隐藏]')
    .replace(/(?:authorization|[\w-]*(?:secret|token|signature|api[-_]?key|password|cookie))\s*[:=][^\n]*/gi,'[已隐藏]')
    .replace(/(?:Basic|Bearer)\s+[^\s,;]+/gi,'[已隐藏]').slice(0,800);
}
const types=new Set(['object','array','string','number','integer','boolean','null']);
export function catalogEntry(tool){
  const schema=tool.inputSchema;
  const parameters=Object.entries(schema?.properties??{}).slice(0,100).filter(([key])=>!sensitive.test(key)).map(([key,s])=>({
    name:clean(key),type:[s?.type].flat().filter(x=>types.has(x)).join(' | '),
    required:schema.required?.includes(key)??false,description:clean(s?.description)
  }));
  return {name:clean(tool.name),access:toolAccess(tool.name),description:clean(tool.description),parameters};
}
