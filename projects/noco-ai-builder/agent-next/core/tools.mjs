import { acquireMcp } from './mcp-connection.mjs';
import { randomUUID } from 'node:crypto';
import { verifyPlan } from './verify-plan.mjs';
import { planScope } from './plan-scope.mjs';
import { classifyFailure } from './loop-guard.mjs';
import { fingerprint } from './tool-audit.mjs';
import Ajv2020 from 'ajv/dist/2020.js';
import { tool } from '@langchain/core/tools';

const reads = new Set([
  'listWorkspaces', 'listBases', 'getBase', 'getBaseSchema', 'getTablesList', 'listFields', 'getField',
  'listViews', 'getView', 'listSorts', 'listFilters', 'listDashboards', 'getDashboard',
  'listWidgets', 'getWidget', 'getWidgetData', 'queryRecords', 'countRecords', 'getRecord',
  'listLinkedRecords', 'getAppUrl', 'getFieldOptionsSchema', 'getWidgetConfigSchema',
  'getBaseInfo', 'getTableSchema', 'getDashboardData', 'aggregate', 'groupByRecords',
  'listComments', 'listRecordTemplates', 'getRecordTemplate', 'getDateDependency',
  'getJobStatus', 'getRowColoring', 'listViewFolders', 'listFolders', 'listInterfaces',
  'getInterface', 'listInterfacePages', 'getInterfacePage', 'getInterfacePageMeta',
  'getInterfaceWidgetData', 'getFormSchema', 'listFormLinkCandidates', 'getFormFieldConditions',
  'listDocuments', 'getDocument', 'listDocumentComments',
]);
const schemaReads = new Set(['getFieldOptionsSchema', 'getWidgetConfigSchema']);
const schemaOptions = { strict: false, validateFormats: false };

const publicDefinitions = new Set([...schemaReads, 'getScriptAuthoringInstructions', 'getWorkflowAuthoringInstructions',
  'getInterfaceAuthoringInstructions', 'getInterfacePageConfigSchema','generateSkillGuide']);
// Runtime-only tools: the environment probe never reaches the model.
const runtimeOnly = new Set(['whoami']);
export function executionAccess(t,config) {
  if (['blocked', 'scope_required'].includes(t.access) || t.blocked === true || t.enabled === false ||
      t._meta?.access === 'blocked' || t._meta?.blocked === true || t._meta?.enabled === false) return 'blocked';
  if (runtimeOnly.has(t.name)) return 'runtime';
  const props=t.inputSchema.properties??{};
  if (config.workspaceOnly && !props.baseId && !props.workspaceId && !publicDefinitions.has(t.name) &&
      !['listTools','callTool'].includes(t.name)) return 'scope_required';
  return t.name === 'createBase' ? 'create' :
    (t.annotations?.readOnlyHint ?? reads.has(t.name)) && !t.annotations?.openWorldHint ? 'read' : 'write';
}

export function discoveryURL(address) {
  const url = new URL(address);
  if (/\/mcp-discovery(?=\/|$)/.test(url.pathname)) return url.href;
  if (!/\/mcp(?=\/|$)/.test(url.pathname)) throw Error('连接地址没有标准 MCP 路径。');
  url.pathname = url.pathname.replace(/\/mcp(?=\/|$)/, '/mcp-discovery');
  return url.href;
}

export function payload(result) {
  if (result.isError) return null;
  if (result.structuredContent !== undefined) return result.structuredContent;
  try { return JSON.parse(result.content.find(block => block.type === 'text')?.text ?? 'null'); } catch { return null; }
}

function baseIds(result) {
  const value = payload(result);
  const rows = [value, value?.bases, value?.list, value?.items, value?.data, value?.resources].find(Array.isArray);
  return rows ? new Set(rows.map(row => row?.id ?? row?.Id).filter(id => typeof id === 'string')) : null;
}

function mcpResultFailure(result, outer, inner) {
  const texts = [outer?.content, result.content].filter(Array.isArray).flatMap(blocks => blocks.map(block => block?.text));
  return [inner?.error, inner, outer?.error, outer, ...texts].map(classifyFailure).find(Boolean) ?? 'tool_error';
}

export async function connectMcp(config, options) {
  const lease = await acquireMcp(config, options);
  try {
    const tools = lease.tools.map(definition => ({ ...definition, access: executionAccess(definition, config) }));
    return { ...lease, tools };
  } catch (error) {
    await lease.close();
    throw error;
  }
}

export function registerMcpTools(definitions) {
  const ajv = new Ajv2020(schemaOptions);
  const tools = [];
  const policies = new Map();
  const issues = [];
  for (const definition of definitions) {
    const { name, description, inputSchema } = definition;
    try {
      if (!/^[\w-]{1,128}$/.test(name) || inputSchema.type !== 'object') {
        throw Error('名称或参数 Schema 与模型工具协议不兼容。');
      }
      const validate = ajv.compile(inputSchema);
      tools.push(tool(() => { throw Error('MCP 工具须通过 Runtime 调度入口调用。'); },
        { name, description: description ?? '', schema: inputSchema }));
      policies.set(name, { definition, validate });
    } catch (error) {
      issues.push({ name, reason: error.message });
    }
  }
  return { tools, policies, issues };
}

const writeScope = /write|create|update|delete|manage|admin|all/i;
const adminScope = /admin|manage|all/i;

export function normalizeIdentity(data) {
  if (!data || typeof data !== 'object') return null;
  const scopes = [data.scopes, data.scope, data.grantedScopes, data.tokenScopes]
    .find(Array.isArray)?.filter(item => typeof item === 'string') ?? [];
  const permissions = data.permissions ?? data.token?.permissions;
  let write = null;
  if (scopes.length) write = scopes.some(scope => writeScope.test(scope));
  else if (permissions && typeof permissions === 'object' && typeof permissions.write === 'boolean') write = permissions.write;
  else if (typeof data.readOnly === 'boolean') write = !data.readOnly;
  return { write, admin: scopes.length ? scopes.some(scope => adminScope.test(scope)) : null, scopeCount: scopes.length };
}

// One sample per connection. Only the derived capability is kept; the payload is discarded.
export async function probeIdentity(connection, { signal, emit = () => {}, clean = value => value } = {}) {
  if (!connection.tools?.some(definition => definition.name === 'whoami')) {
    emit('identity_probe', { status: 'absent' });
    return null;
  }
  const started = performance.now();
  try {
    signal?.throwIfAborted();
    const result = await connection.call('whoami', {});
    const capability = normalizeIdentity(payload(result));
    emit('identity_probe', { status: capability ? 'ok' : 'unparsed', capability, ms: Math.round(performance.now() - started) });
    return capability;
  } catch (error) {
    emit('identity_probe', { status: 'error', error: clean(error.message), failureKind: classifyFailure(error), ms: Math.round(performance.now() - started) });
    return null;
  }
}

export function initialTools(definitions) {
  const available = definitions.filter(t => !['blocked', 'runtime'].includes(t.access));
  const listTools = available.find(t => t.name === 'listTools');
  const callTool = available.find(t => t.name === 'callTool');
  // 只常驻两个发现入口，避免把整套工具 Schema 塞进每轮请求。
  // 工具表里的直连工具（读工具、记录增删改）改由 directIndex 生成的轻量索引告诉模型，
  // 模型按名字调用后，Runtime 再直连转发；类别工具照旧先 listTools 展开再 callTool。
  if (listTools?.inputSchema.properties?.category && callTool?.inputSchema.properties?.arguments) return [listTools, callTool];
  return available.filter(t => !['listTools', 'callTool'].includes(t.name));
}

// 直连工具的轻量索引：只放名字、一句话说明和必填参数，不进工具 Schema，控制每轮 token。
export function directIndex(definitions) {
  const lines = [];
  for (const t of definitions) {
    if (['listTools', 'callTool'].includes(t.name)) continue;
    if (['blocked', 'runtime'].includes(t.access)) continue;
    const required = t.inputSchema?.required ?? [];
    const props = t.inputSchema?.properties ?? {};
    const req = required.length ? `（必填：${required.join('、')}）` : '';
    const desc = String(t.description ?? '').replace(/\s+/g, ' ').trim().slice(0, 180);
    lines.push(`- ${t.name}：${desc || '无描述'}${req}`);
  }
  return lines.join('\n');
}

const permissionHint = '当前连接没有该操作的权限。请提示用户重新授权，或改用有相应权限的连接后再试。';

// 风险分级：0 直接执行；1 需方案确认或用户明确跳过；2 高危，非测试空间须二次确认。
function riskTier(name, write) {
  if (!write) return 0;
  if (/^delete/i.test(name)) return 2;
  if (name === 'createBase') return 1;
  return 0;
}

// 用工具名 + 资源标识字段构成稳定身份，用于「二次确认」跨轮匹配：
// 模型续跑时参数措辞可能有细微变化，但删除对象不变即可命中同一确认。
export function operationIdentity(name, args) {
  const ids = [];
  const push = (key, value) => {
    if (typeof value === 'string') ids.push(`${key}:${value}`);
    else if (Array.isArray(value)) for (const item of value) if (typeof item === 'string') ids.push(`${key}:${item}`);
  };
  for (const [key, value] of Object.entries(args ?? {})) {
    if (value == null) continue;
    if (/(^|[-_])(id|key|ids)$/i.test(key) ||
        ['workspaceId','baseId','tableId','viewId','fieldId','recordId','dashboardId','widgetId','folderId','interfaceId','pageId'].includes(key)) {
      push(key, value);
    }
  }
  if (!ids.length) return fingerprint([name, JSON.stringify(args ?? {})]);
  ids.sort();
  return [name, ...ids].join('|');
}

export function bindMcp(connection, config, { signal, emit, clean, limit, confirmed, native, visible = native?.tools, priorEvents = [], capability = null, sandbox = true, riskOverride = false, confirmedOperations = new Set() }) {
  let dispatched = 0;
  let creationSent = false;
  let createdBaseId;
  const deletedTableTitles = new Set();
  let scope;
  let existingNames = new Set();
  let beforeCreate;
  const reviewed = confirmed && planScope(confirmed);
  const ajv = new Ajv2020(schemaOptions);
  const resident = native && new Map(visible.map(t => [t.name,t]));
  const dynamic = new Map();
  const categorySchema = resident?.get('listTools')?.inputSchema;
  const validateCategory = categorySchema && ajv.compile(categorySchema);
  const inFlight = new Set();
  const activeOperations = new Set();
  const unknownWrites = new Set();
  const deniedOperations = new Set();
  const pendingConfirmations = [];
  const { tools, issues, policies } = registerMcpTools(connection.tools);
  // Restore only server-recorded dispatches from this confirmation. An unknown
  // outcome consumes the same reservation as a successful write.
  const requests=new Map();
  for (const event of priorEvents) {
    if (event.type==='tool_dispatch' && event.source==='model') {
      requests.set(event.id,event);
      if (event.name==='createBase') creationSent=true;
      reviewed?.reserve(event.name,event.actualArgs);
    }
    const dispatched=requests.get(event.id);
    if (!dispatched || event.type!=='tool_end') continue;
    requests.delete(event.id);
    if (event.status!=='ok' || !event.result) continue;
    const data=payload(event.result);
    reviewed?.observed(event.name,dispatched.actualArgs,data);
    if (event.name==='createBase') {
      createdBaseId=data?.id ?? data?.base?.id ?? data?.data?.id;
      creationSent=true;
    }
  }
  const discoveryTimeoutMs = 20_000;
  function dispatch(client, name, args) {
    signal.throwIfAborted();
    if (dispatched >= limit) throw Error('已达到 MCP 调用预算。');
    dispatched++;
    // 目录读取只是加速器，个别类别慢或挂住时不该拖住整轮。
    return client.call(name, args, name === 'listTools' ? { timeout: discoveryTimeoutMs } : undefined);
  }
  function reveal(result, category) {
    const data = payload(result);
    // 服务端可能把 tools 包在数组里、按类别命名，或省略 category 字段。
    const list = Array.isArray(data?.tools) ? data.tools
      : Array.isArray(data?.[category]) ? data[category]
      : Array.isArray(data?.tools?.items) ? data.tools.items : null;
    if (!list) throw Error('该类目没有返回可用的工具定义，可换一个类别或直接按已知参数调用。');
    const allowed = [];
    const additions = new Map();
    for (const item of list) {
      if (!item || !/^[\w-]{1,128}$/.test(item.name) || item.inputSchema?.type !== 'object' ||
          ['callTool', 'listTools'].includes(item.name)) continue;
      const definition = { ...item, access: executionAccess(item, config) };
      if (['blocked','runtime'].includes(definition.access)) continue;
      try { additions.set(item.name, { definition, validate: ajv.compile(item.inputSchema) }); }
      catch { continue; }
      allowed.push(item);
    }
    for (const [name, policy] of additions) dynamic.set(name, policy);
    const filtered = { category, tools: allowed };
    return { structuredContent: filtered, content: [{ type: 'text', text: JSON.stringify(filtered) }] };
  }
  async function lookupScope() {
    const args = { workspaceId: config.workspaceId };
    const started = performance.now();
    emit('scope_check_start', { name:'listBases', source:'runtime', args });
    try {
      const listing = policies.get('listBases');
      if (listing?.definition.access !== 'read' || !listing.validate(args)) throw Error('无法核验空间归属。');
      const result = clean(await dispatch(connection, 'listBases', args));
      const data=payload(result);
      if (result.isError || data?.isError || data?.error) {
        throw Object.assign(Error('MCP 未能读取空间应用清单。'), { failureKind: mcpResultFailure(result, data) });
      }
      const ids = baseIds(result);
      if (!ids) throw Error('MCP 未返回可核验的工作空间应用清单。');
      const rows=[data,data?.bases,data?.list,data?.resources,data?.items,data?.data].find(Array.isArray);
      existingNames=new Set(rows.map(row=>String(row.title ?? row.name ?? '').trim().toLowerCase()));
      emit('scope_check_end', {name:'listBases',source:'runtime',actualArgs:args,result,status:'ok',count:ids.size,ms:Math.round(performance.now()-started)});
      return ids;
    } catch (error) {
      emit('scope_check_end',{name:'listBases',source:'runtime',actualArgs:args,status:'error',error:clean(error.message),
        failureKind:error.failureKind ?? classifyFailure(error),ms:Math.round(performance.now()-started)});
      throw error;
    }
  }
  async function execute(call) {
    const viaCallTool = Boolean(native && call.name === 'callTool');
    const category = Boolean(native && call.name === 'listTools');
    const name = viaCallTool ? call.args?.name : call.name;
    const args = viaCallTool ? call.args?.arguments ?? {} : call.args;
    // 直连：工具表里本来就有的工具，按名字直接调用（经 callTool 转发会被服务端拒绝）。
    // 展开类：只在 listTools 结果里出现的工具，经 callTool 调用；模型直接写它的名字也照常转过去。
    const direct = Boolean(native && !category && policies.has(name));
    const wrapped = Boolean(native && !category && !direct);
    const known = direct || Boolean(native && !category && dynamic.has(name));
    const { id } = call;
    const source = 'model';
    const discoverySource = native ? (category || direct ? 'native-direct' : 'native-discovered') : 'full';
    const start = performance.now();
    const common = { id, name, source, discoverySource, ...(viaCallTool ? {entrypoint:call.name} : {}) };
    emit('tool_start',{...common, args, rawArgs:call.args});
    let sent = false;
    let write = false;
    let operationKey;
    let ownsOperation = false;
    let stage = 'schema';
    try {
      signal.throwIfAborted();
      if (resident && !resident.has(call.name) && !known) {
        stage='model_binding';
        throw Object.assign(Error(`本轮没有 ${call.name} 这个工具。可以用 listTools 按类别查看可用能力。`),
          { code:'tool_unavailable' });
      }
      const policy = category ? policies.get('listTools') : direct ? policies.get(name) : dynamic.get(name);
      stage = 'policy';
      if (viaCallTool && !policies.get('callTool')?.validate(call.args)) throw Error('callTool 参数无效。');
      const definition = policy?.definition;
      if (!definition || (!category && ['callTool','listTools'].includes(name))) {
        throw Object.assign(Error(`${name} 还没有展开。可以先用 listTools 查看它所在类别的工具与参数，再调用；工具表里已有的工具则直接按名字调用。`),
          { code:'tool_not_found' });
      }
      if (!category && ['blocked', 'scope_required', 'runtime'].includes(definition.access)) {
        throw Error(definition.access === 'blocked'
          ? '该工具已被 MCP 或 Runtime 安全策略禁用。'
          : definition.access === 'runtime' ? '该工具仅供运行时预检使用。'
            : '该工具缺少可核验的工作空间或应用范围。');
      }
      stage = 'schema';
      const validate = category ? validateCategory : policy.validate;
      if (!validate(args)) {
        const detail = ajv.errorsText(validate.errors);
        throw Error(category
          ? `类别不合法：${detail}。可用类别见 listTools 定义里的 category 列表。`
          : `参数不符合工具定义：${detail}。可先用 listTools 查看该类别的参数定义。`);
      }
      stage = 'workspace';
      write = !category && definition.access !== 'read';
      if (write && capability?.write === false) {
        throw Object.assign(Error('当前连接只有读取权限，无法执行该操作。'), { code: 'insufficient_scope' });
      }
      common.tier = riskTier(name, write);
      operationKey = fingerprint([name, args]);
      const identity = operationIdentity(name, args);
      if (write && common.tier === 1 && !confirmed && !riskOverride) {
        throw Object.assign(Error('新建应用须先提交方案并获得确认；若用户已明确要求「直接建」，可跳过方案，但建议先给一句影响说明。'), { code: 'plan_confirmation_required' });
      }
      if (write && common.tier === 2 && !sandbox && !confirmedOperations.has(identity)) {
        // 删除不硬拦：把具体操作定格成「待确认」，交给用户二次确认后再放行。
        const confirmation = { id: randomUUID(), name, args, identity, entrypoint: call.name, viaCallTool, at: new Date().toISOString() };
        pendingConfirmations.push(confirmation);
        const message = '该操作会删除已有资源，需要用户在界面二次确认。请先用一句话说明将删除的对象和影响，然后结束本轮等待确认，不要在本轮重复尝试该删除。';
        emit('confirmation_required', { ...common, confirmationId: confirmation.id, args, identity, entrypoint: call.name, viaCallTool });
        emit('tool_end', { ...common, sent: false, status: 'blocked', stage: 'confirmation', failureKind: 'delete_confirmation_required', error: message });
        return { content: JSON.stringify({ error: message, failureKind: 'delete_confirmation_required', confirmationRequired: true, confirmationId: confirmation.id }), status: 'error' };
      }
      if (deniedOperations.has(operationKey)) {
        throw Object.assign(Error('MCP 已明确拒绝相同操作，请先确认当前凭据权限。'), { code:'permission_denied' });
      }
      if (write && unknownWrites.has(operationKey)) {
        throw Object.assign(Error('同一写入可能已生效。请先用只读工具查看目标资源。'), { code:'write_outcome_unknown' });
      }
      if (activeOperations.has(operationKey)) {
        throw Object.assign(Error('相同操作仍在进行。请使用它返回的结果。'), { code:'duplicate_in_flight' });
      }
      activeOperations.add(operationKey);
      ownsOperation = true;
      if (!category) {
        const scoped = typeof args.baseId === 'string' || args.workspaceId === config.workspaceId;
        if (('workspaceId' in args && args.workspaceId !== config.workspaceId) ||
            ('workspaceId' in (definition.inputSchema.properties ?? {}) && !args.workspaceId)) throw Error('须指定当前测试工作空间。');
        if (config.workspaceOnly && !scoped && !publicDefinitions.has(name)) throw Error('当前凭据覆盖多个空间，该调用缺少可核验的空间或应用。请使用隔离的测试凭据。');
        const checkTargets = obj => {
          if (!obj || typeof obj !== 'object') return;
          for (const [k,v] of Object.entries(obj)) {
            if (/^(?:(?:fk|target|source|dest|destination)[_-]?)?workspace[_-]?id$/i.test(k) && v !== config.workspaceId) throw Error('参数中含不同工作空间。');
            if (/^(?:(?:fk|target|source|dest|destination)[_-]?)?base[_-]?id$/i.test(k) && v !== args.baseId) throw Error('参数中含不同应用。');
            checkTargets(v);
          }
        };
        checkTargets(args);
        if (args.baseId && config.workspaceOnly) {
          if (!scope) {
            const pending = lookupScope();
            scope = pending;
            void pending.catch(() => { if (scope === pending) scope = undefined; });
          }
          if (!(await scope).has(args.baseId)) throw Error('未能证实目标应用属于测试空间。');
        }
        if (write) {
          reviewed?.reserve(name,args);
          if (name==='createBase' && creationSent) throw Error('本轮已派发创建应用，须先查看现有应用。');
        }
      }
      if (name==='createBase') {
        beforeCreate=await lookupScope();
        if (existingNames.has(args.title.trim().toLowerCase())) throw Error('工作空间已有同名应用，请审阅新的方案名称。');
      }
      stage='dispatch';
      const wireName = wrapped ? 'callTool' : name;
      // 直连工具即使模型用了 callTool，也要把它「展开」成业务参数直发；
      // 只有经 listTools 展开出来的工具才原样带 callTool 信封转发。
      const wireArgs = wrapped ? (viaCallTool ? call.args : { name, arguments: args }) : args;
      const pending = dispatch(native ?? connection,wireName,wireArgs);
      sent=true;
      emit('tool_dispatch',{...common,actualArgs:args,wireName,wireArgs,write});
      let result = clean(await pending);
      const outerData = payload(result);
      const data = viaCallTool && outerData?.content ? payload(outerData) : outerData;
      const error = Boolean(result.isError || outerData?.isError || outerData?.error || data?.isError || data?.error);
      if (name==='listBases' && !error) {
        const ids=baseIds(result);
        if (ids) scope=Promise.resolve(ids);
      }
      if (!category && !error) {
        if (name==='createBase' && beforeCreate?.has(data?.id ?? data?.base?.id ?? data?.data?.id)) throw Error('MCP 返回已有应用 ID，未授权后续操作。');
        reviewed?.observed(name,args,data);
        if (name==='createBase') {
          createdBaseId=data?.id ?? data?.base?.id;
          creationSent=true;
          scope=undefined;
        }
        if (name==='deleteTable' && typeof data?.title === 'string') deletedTableTitles.add(data.title);
      }
      if (category && !error) {
        result = reveal(result, args.category);
      }
      const failureKind = error ? mcpResultFailure(result, outerData, data) : undefined;
      if (failureKind === 'permission_denied') deniedOperations.add(operationKey);
      const writeOutcome = write && error && failureKind !== 'permission_denied' ? 'unknown' : undefined;
      if (writeOutcome) unknownWrites.add(operationKey);
      emit('tool_end',{...common,sent,status:error?'tool_error':'ok',stage:error&&(outerData?.error||data?.error)?'business_result':'mcp_result',actualArgs:args,result,
        failureKind,writeOutcome,ms:Math.round(performance.now()-start)});
      const hint = failureKind === 'permission_denied' ? permissionHint : undefined;
      return {content:JSON.stringify(error ? { failureKind, writeOutcome, hint, result } : result),status:error?'error':'success'};
    } catch (e) {
      let error=clean(e.message);
      if (category && /timeout|aborted|超时/i.test(error)) {
        error = `读取「${args?.category ?? ''}」类目超时。可以换一个类别，或直接按已知参数调用具体工具。`;
      }
      if (e.code === 'MCP_CONNECTION_INVALID') sent=false;
      // A failed scope check already records the service result for all dependent tools.
      const failureKind = (!sent && stage === 'workspace' ? undefined : classifyFailure(e)) ??
        (typeof e.code === 'string' && /^[a-z_]+$/.test(e.code) ? e.code : undefined);
      if (sent && failureKind === 'permission_denied') deniedOperations.add(operationKey);
      const writeOutcome = write && sent && failureKind !== 'permission_denied' ? 'unknown' : undefined;
      if (writeOutcome) unknownWrites.add(operationKey);
      emit('tool_end',{...common,sent,status:sent?(failureKind==='permission_denied'?'tool_error':'transport_error'):'blocked',stage,error,
        failureKind,writeOutcome,ms:Math.round(performance.now()-start)});
      const hint = failureKind === 'permission_denied' || e.code === 'insufficient_scope' ? permissionHint : undefined;
      return {content:JSON.stringify({error,failureKind,writeOutcome,hint}),status:'error'};
    } finally {
      if (ownsOperation) activeOperations.delete(operationKey);
    }
  }
  async function verify() {
    return verifyPlan(confirmed,createdBaseId,async(name,args)=>{
      const id=randomUUID(), started=performance.now();
      emit('tool_start',{id,name,args,source:'runtime',discoverySource:'plan-readback'});
      let sent=false;
      try {
        const direct = policies.get(name);
        let policy = direct ?? dynamic.get(name);
        // The discovery endpoint keeps some verification reads behind category lookup.
        const category = {listWidgets:'dashboards', getAppUrl:'links'}[name];
        if (!policy && native && category) {
          const categoryArgs = {category};
          if (!validateCategory?.(categoryArgs)) throw Error('只读类别不可用。');
          const lookupId = randomUUID();
          const start = performance.now();
          emit('tool_start',{id:lookupId,name:'listTools',args:categoryArgs,source:'runtime',discoverySource:'plan-readback'});
          try {
            const result = reveal(clean(await dispatch(native,'listTools',categoryArgs)),category);
            emit('tool_end',{id:lookupId,name:'listTools',status:'ok',result,ms:Math.round(performance.now()-start)});
          } catch (error) {
            emit('tool_end',{id:lookupId,name:'listTools',status:'error',error:clean(error.message),ms:Math.round(performance.now()-start)});
            throw error;
          }
          policy=dynamic.get(name);
        }
        if (!policy || policy.definition.access!=='read' || !policy.validate(args)) throw Error('只读工具缺失或参数不兼容。');
        const wireName=direct ? name : 'callTool';
        const wireArgs=direct ? args : {name,arguments:args};
        const pending=dispatch(connection,wireName,wireArgs);
        sent=true;
        emit('tool_dispatch',{id,name,source:'runtime',actualArgs:args,wireName,wireArgs});
        const result=clean(await pending);
        if (result.isError) throw Error('MCP 只读查询失败：'+JSON.stringify(result));
        emit('tool_end',{id,name,result,sent,status:'ok',ms:Math.round(performance.now()-started)});
        const data=payload(result);
        return !direct && data?.content ? payload(data) : data;
      } catch(error) {
        emit('tool_end',{id,name,sent,status:sent?'tool_error':'blocked',error:clean(error.message),ms:Math.round(performance.now()-started)});
        throw error;
      }
    },deletedTableTitles);
  }
  return {tools,issues,verify, async execute(call) {
    const pending=execute(call); inFlight.add(pending);
    try {return await pending;} finally {inFlight.delete(pending);}
  },get pendingConfirmations() { return pendingConfirmations; },
  settle:()=>Promise.allSettled([...inFlight])};
}
