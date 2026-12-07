export const promptVariables = Object.freeze({
  workspace_name: {label:'工作空间名称', source:'当前可访问的工作空间', required:true, defaultValue:null},
  target_name: {label:'目标应用名称', source:'当前会话的应用上下文', required:false, defaultValue:'新建应用'},
});

export function inspectTemplate(template, values) {
  const references = new Map(), errors = [];
  const rendered = template.replace(/\{\{\{*[^{}]*\}\}\}*|\{\{+|\}\}+/g,(token,index)=>{
    // Adjacent JSON object closures are part of the original output examples.
    if (token==='}}' && template.slice(template.lastIndexOf('\n',index)+1,index).startsWith('- {"kind":"plan"')
      && template.slice(0,index).endsWith('"plan":{...')) return token;
    const match = /^\{\{\s*([a-z][a-z0-9_]*)\s*\}\}$/.exec(token);
    const name = match?.[1], definition = name && Object.hasOwn(promptVariables,name) ? promptVariables[name] : null;
    if (!definition) errors.push({index,message:match ? `未注册变量 ${name}` : '变量格式应为 {{variable_name}}'});
    if (name && !references.has(name)) {
      const missing = values && definition?.required && !values[name]?.trim();
      references.set(name,{name,index,token,registered:Boolean(definition),missing:Boolean(missing)});
      if (missing) errors.push({index,message:`请填写必填变量 ${name}`});
    }
    if (!definition || !values) return token;
    return values[name]?.trim() || definition.defaultValue || '';
  });
  return {references:[...references.values()],errors,rendered};
}
