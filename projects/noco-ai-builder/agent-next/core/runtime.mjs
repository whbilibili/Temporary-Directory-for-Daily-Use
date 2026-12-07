import { createRequire } from 'node:module';
import { createAgent, createMiddleware } from 'langchain';
import { AIMessage, HumanMessage, SystemMessage, ToolMessage } from '@langchain/core/messages';
import { ChatOpenAICompletions } from '@langchain/openai';
import { connectMcp, discoveryURL, bindMcp, registerMcpTools, initialTools, directIndex, probeIdentity, operationIdentity } from './tools.mjs';
import { auditModelTools, catalogAudit } from './tool-audit.mjs';
import { planTool, revisionTool, planAssembler, connectionSignature } from './plans.mjs';
import { clarifyTool, validateClarification, clarifySystemBlock } from './clarify.mjs';
import { classifyIntent, hasCurrentTarget, routes, routerPrompt, usesMcp, escalatable, escalationRoute, environmentTool } from './intent.mjs';
import { classifyFailure, createLoopGuard, failureLimit } from './loop-guard.mjs';
import { sanitize } from './config.mjs';
import { promptOnly } from './context.mjs';

const require = createRequire(import.meta.url);
const installed = require('../package-lock.json').packages;
const version = name => installed[`node_modules/${name}`].version;
export const runtimeVersions = {
  agent: 'LangChain.js createAgent',
  langchain: version('langchain'),
  core: version('@langchain/core'),
  graph: version('@langchain/langgraph'),
  modelAdapter: version('@langchain/openai'),
  mcpSdk: version('@modelcontextprotocol/sdk'),
  node: process.version,
};

// The adapter can drop finish_reason while aggregating streamed tool calls.
function observeFinish(response, onFinish, onReasoning) {
  if (!response.ok || !response.body || !response.headers.get('content-type')?.includes('text/event-stream')) return response;
  const decoder=new TextDecoder();
  let buffer='';
  const stream=response.body.pipeThrough(new TransformStream({transform(bytes,controller) {
    controller.enqueue(bytes);
    const lines=(buffer+decoder.decode(bytes,{stream:true})).split('\n');
    buffer=lines.pop();
    for (const line of lines) {
      if (!line.startsWith('data:')) continue;
      try {
        const data=JSON.parse(line.slice(5));
        const reason=data.choices?.[0]?.finish_reason;
        if (reason) onFinish(reason);
        const thought=data.choices?.[0]?.delta?.reasoning_content;
        if (thought) onReasoning?.(thought);
      } catch { /* Comments, keepalives and [DONE] carry no completion reason. */ }
    }
  }}));
  return new Response(stream,{status:response.status,statusText:response.statusText,headers:response.headers});
}

export function makeModel(config, { definitions = [], onRequest = () => {}, onResponse = () => {}, onFinish = () => {}, thinkingOverride } = {}) {
  const { id, baseURL, thinking, reasoningEffort, maxTokens, temperature, topP } = config.model;
  const thinkingMode = thinkingOverride ?? thinking;
  let pendingReasoning = '';
  let lastSentCount = 0;
  return new ChatOpenAICompletions({
    model: id,
    apiKey: config.apiKey,
    configuration: {
      baseURL,
      fetch: async (input, init = {}) => {
        const raw = init.body ?? (input instanceof Request ? await input.clone().text() : null);
        if (typeof raw !== 'string') throw Error('无法校验模型工具请求的 JSON 请求体。');
        const body = JSON.parse(raw);
        const proof = auditModelTools(typeof definitions === 'function' ? definitions() : definitions, body);
        onRequest(proof);
        if (!proof.match) throw Error('模型请求工具与 MCP 原始定义不一致，已停止发送。');
        if (thinkingMode === 'enabled' && Array.isArray(body.messages)) {
          if (pendingReasoning && body.messages.length > lastSentCount) {
            const next = body.messages.find((message, index) => index >= lastSentCount && message.role === 'assistant');
            if (next && next.reasoning_content === undefined) next.reasoning_content = pendingReasoning;
          }
          lastSentCount = body.messages.length;
          pendingReasoning = '';
        }
        const headers = new Headers(init.headers ?? (input instanceof Request ? input.headers : undefined));
        headers.delete('content-length');
        const response = await fetch(input, {
          ...init, headers, body: JSON.stringify(body), redirect: 'error',
          signal: AbortSignal.any([AbortSignal.timeout(config.limits.requestMs), ...[init.signal].filter(Boolean)]),
        });
        onResponse(proof, response.status);
        return observeFinish(response, onFinish, chunk => { pendingReasoning += chunk; });
      },
    },
    streaming: true,
    streamUsage: true,
    maxRetries: 0,
    timeout: config.limits.requestMs,
    maxTokens,
    temperature,
    topP,
    modelKwargs: { thinking: { type: thinkingMode }, ...(thinkingMode === 'enabled' && reasoningEffort ? { reasoning_effort: reasoningEffort } : {}) },
  });
}

export async function inspectMcp(config) {
  if (!config.mcp.ready) return { status: 'unconfigured', tools: [] };
  const timeout = config.limits.requestMs;
  try {
    const connection = await connectMcp({...config.mcp,url:discoveryURL(config.mcp.url)}, { signal: AbortSignal.timeout(timeout), timeout, refresh: true });
    try {
      const selected = initialTools(connection.tools);
      const audit = catalogAudit(selected, registerMcpTools(selected), { catalog: connection.tools });
      return sanitize(config)({status:'connected', server:connection.server, tools:connection.tools,
        audit:{...audit, mode:'native-discovery'}});

    } finally {
      await connection.close();
    }
  } catch (error) {
    return { status: 'failed', error: sanitize(config)(error.message), tools: [] };
  }
}

export async function runAgent({ config, context, history = [], input, prepareContext, hasTarget = hasCurrentTarget(history), submitPlan, revisePlan, confirmed, priorEvents, signal: stopSignal,
  emit: publish = () => {}, snapshot = () => {}, clarifyRoundsUsed = 0, confirmedOperations = [] }) {
  const legacyHistory = history.some(message => message.type === 'ai' && !message.additional_kwargs?.reasoning_content);
  const thinkingOverride = legacyHistory ? 'disabled' : undefined;
  const clean = sanitize(config);
  if (!config.apiKey) throw Error('请配置 AGENT_NEXT_MODEL_API_KEY。');
  if (!context.prompt.ready) throw Error('请先填入该版本的 System Prompt 原文。');
  if ([input, context.system].some(value => value && clean(value) !== value)) {
    throw Error('输入、提示词或授权名称含已配置凭据。');
  }
  // 用户明确要求跳过方案审阅时，允许 tier 1（如新建应用）直接执行；
  // tier 2（删除）仍由 sandbox 规则硬控，不因这句话放行。
  const riskOverride = /直接建|直接创建|立即创建|马上创建|直接搭|直接执行|跳过方案|别出方案|不要方案|不用方案|不用确认/.test(input) &&
    !/不要直接|别直接|不用直接|不要立即|勿|不要建|别建/.test(input);
  const deadline = AbortSignal.timeout(config.limits.runMs);
  const signal = stopSignal ? AbortSignal.any([stopSignal, deadline]) : deadline;
  const usage = { callsReported: 0, input: 0, output: 0, total: 0, cacheRead: 0 };
  let modelCalls = 0;
  let modelBudgetReached = false;
  let connection;
  let bound;
  let capability = null;
  let inheritedCount = 0;
  let strategy = 'none';
  let catalogIndex = '';
  let requestDefinitions = [];
  let route;
  const accountUsage = tokens => {
    if (!tokens) return;
    usage.callsReported++;
    usage.input += tokens.input_tokens ?? 0;
    usage.output += tokens.output_tokens ?? 0;
    usage.total += tokens.total_tokens ?? 0;
    usage.cacheRead += tokens.input_token_details?.cache_read ?? 0;
  };
  const assemble=planAssembler();
  let binding = [];
  let registry;
  let finalMessages;
  let status = 'completed';
  let errorMessage;
  let stopReason;
  let verification;
  let discovered = [];
  const modelRequests = [];
  const clarifications = [];
  const confirmedOperationKeys = new Set(confirmedOperations.map(operation => operationIdentity(operation.name, operation.args)));
  const guard = createLoopGuard();
  const emit = (type, event) => { guard.observe(type, event); publish(type, event); };
  const discoveryIds = new Set(history.flatMap(message => (message.tool_calls ?? [])
    .filter(call => call.name === 'listTools').map(call => call.id)));
  const messages = history.flatMap(message => {
    if (message.type === 'tool' && discoveryIds.has(message.tool_call_id)) {
      return [new ToolMessage({tool_call_id:message.tool_call_id, name:'listTools', content:'上一轮分类查询已结束。'})];
    }
    return [message];
  });
  try {
    if (confirmed && (!confirmed.confirmation || confirmed.confirmation.id !== confirmed.id ||
        confirmed.confirmation.version !== confirmed.version || confirmed.workspaceId !== config.mcp.workspaceId ||
        confirmed.signature !== connectionSignature(config.mcp))) throw Error('无效的方案版本或连接授权。');
    const previousReply = history.findLast(m => m.type === 'ai' && !m.tool_calls?.length && !m.additional_kwargs?.interruption)?.text;
    route = confirmed ? 'execute' : confirmedOperations.length ? 'operate' : classifyIntent(input, { hasTarget, previousReply });
    if (!route) {
      const step = ++modelCalls;
      const start = performance.now();
      const recent = history.filter(m => m.type === 'human').slice(-2).map(m => m.text.slice(-350));
      const router = makeModel(config, {
        thinkingOverride: 'disabled',
        onRequest(proof) {
          const row = {...proof, step, purpose:'routing', mcpCount:0, strategy:'none', providerStatus:null};
          modelRequests.push(row);
          emit('model_request', row);
        },
        onResponse(_, providerStatus) {
          modelRequests.at(-1).providerStatus = providerStatus;
          emit('model_response', {step, count:0, providerStatus});
        }
      });
      emit('model_start', {step, purpose:'routing'});
      try {
        const decision = await router.invoke([new SystemMessage(routerPrompt),
          new HumanMessage(JSON.stringify({previousInputs:recent, previousReply:previousReply?.slice(-700), hasTarget, input}))], {signal});
        accountUsage(decision.usage_metadata);
        route = decision.text.trim();
        if (!routes.includes(route)) {
          // 路由标签只是准备建议，判不出就落到最保守的澄清轮：
          // 可读可规划，且写操作仍受风险策略约束，而不是整轮报错。
          emit('route_fallback', { invalid: route, to: 'clarify' });
          route = 'clarify';
        }
        emit('model_end', {step, purpose:'routing', status:'ok', usage:decision.usage_metadata, ms:Math.round(performance.now()-start)});
      } catch (error) {
        emit('model_end', {step, purpose:'routing', status:'error', ms:Math.round(performance.now()-start)});
        throw error;
      }
    }
    let needsMcp = usesMcp(route);
    strategy = needsMcp ? 'discovery' : 'none';
    emit('intent_routed', {route, strategy});
    if (prepareContext) context = prepareContext(route);
    if (route === 'none') context = promptOnly(context.prompt);
    if (['clarify','plan','plan_read'].includes(route)) context = { ...context, system: context.system + clarifySystemBlock };
    if (confirmedOperations.length) {
      const authorized = clean(confirmedOperations.map(({ name, args }) => ({ name, args })));
      context = { ...context, system: context.system +
        `\n\n## 本轮已授权操作（用户已二次确认）\n以下删除操作已获得用户在界面上的二次确认，请按原参数执行，无需再次询问：\n${JSON.stringify(authorized)}\n执行后回读核实结果，并按「结果—变更—异常」三段式汇报。` };
    }
    if (clean(context.system) !== context.system) throw Error('上下文含已配置凭据。');
    // 路由只决定是否把方案/澄清工具的 Schema 挂给模型（广告位）；
    // submitPlan / revisePlan 回调本身始终保留，模型经 callTool 包一层提交时也能被拦截处理。
    const advertisePlan = ['plan','plan_read','clarify','operate'].includes(route);
    const advertiseClarify = ['clarify','plan','plan_read'].includes(route) && clarifyRoundsUsed < (config.clarifyBudget ?? 2);
    const connectEnvironment = async () => {
      if (connection) return;
      if (!config.mcp.ready) throw Error('本轮需要已配置的测试空间 MCP。');
      const started = performance.now();
      emit('mcp_discovery_start', {});
      try {
        const mcp = { ...config.mcp, url: discoveryURL(config.mcp.url) };
        for (let attempt = 1; ; attempt++) {
          try {
            connection = await connectMcp(mcp, { signal, timeout: config.limits.requestMs });
            break;
          } catch (error) {
            if (signal.aborted || classifyFailure(error) !== 'service_unavailable') throw error;
            if (attempt >= failureLimit) {
              stopReason = { code: 'service_unavailable', tool: 'MCP 连接', attempts: attempt, successfulWrites: 0, unknownWrites: 0 };
              throw error;
            }
            emit('mcp_discovery_retry', { attempt, failureKind: 'service_unavailable', error: clean(error.message) });
          }
        }
        discovered = initialTools(connection.tools);
        if (JSON.stringify(clean(discovered)) !== JSON.stringify(discovered)) throw Error('MCP 定义含有凭据。');
        // 直连工具不在发现入口里，靠轻量索引告知模型；仍校验不含凭据。
        const indexText = directIndex(connection.tools);
        if (clean(indexText) !== indexText) throw Error('工具目录索引含有凭据。');
        catalogIndex = `\n\n## 本连接可直接调用的工具（按名字调用即可，不必先 listTools）\n\n${indexText}`;
        // 只采一次身份，只保留派生能力，原始身份不进入对话或证据。
        capability = await probeIdentity(connection, { signal, emit, clean });
        bound = bindMcp(connection, config.mcp, { signal, emit, clean, confirmed, priorEvents, native:connection,
          visible:discovered, limit:config.limits.toolCalls, capability, sandbox: config.sandbox, riskOverride, confirmedOperations: confirmedOperationKeys });
        const audit = catalogAudit(discovered, registerMcpTools(discovered), { catalog: connection.tools });
        audit.mode = 'native-discovery';
        snapshot({ server:connection.server, catalog:discovered, endpointCount:connection.tools.length, audit, identity:capability, timings:connection.timings });
        emit('mcp_discovery_end', {status:'ok', available:connection.tools.length, direct:audit.direct,
          modelInitial:audit.modelInitial, blocked:audit.blocked, scopeRequired:audit.scopeRequired,
          ...connection.timings, ms:Math.round(performance.now()-started)});
      } catch (error) {
        emit('mcp_discovery_end', {status:'failed', error:clean(error.message), ms:Math.round(performance.now()-started)});
        throw error;
      }
    };
    let escalateRequested = false;
    let escalatedOnce = false;
    let escalatedAt = 0;
    let turnMessages = [...messages];
    for (let pass = 1; ; pass++) {
      if (needsMcp) await connectEnvironment();
      binding = [...discovered, ...(advertisePlan && submitPlan ? [planTool] : []), ...(advertisePlan && revisePlan ? [revisionTool] : []),
        ...(advertiseClarify ? [clarifyTool] : []),
        ...(escalatable(route) && !escalatedOnce ? [environmentTool] : [])];
      if (new Set(binding.map(t=>t.name)).size !== binding.length) throw Error('协议工具与 MCP 工具重名。');
      registry = registerMcpTools(binding);
      if (registry.issues.length) throw Error('模型绑定失败：'+registry.issues.map(t=>t.name).join('、'));
      snapshot({route, strategy, exposed:discovered.map(t=>t.name), resident:binding.map(t=>t.name), protocolTools:binding.filter(t=>t===planTool || t===revisionTool || t===environmentTool)});
      const middleware = createMiddleware({
        name: 'LabExecution',
        async wrapModelCall(request, handler) {
          signal.throwIfAborted();
          stopReason = guard.report();
          if (stopReason) throw Error('已达到异常操作重试上限。');
          if (modelCalls >= config.limits.modelCalls) {
            modelBudgetReached = true;
            throw Error('已达到模型调用预算。');
          }
          const step = ++modelCalls;
          const started = performance.now();
          emit('model_start', { step });
          try {
            requestDefinitions = binding;
            const names = new Set(requestDefinitions.map(t => t.name));
            const result = await handler({...request, tools:request.tools.filter(t => names.has(t.name))});
            const tokens = result.usage_metadata;
            accountUsage(tokens);
            const finishReason = modelRequests.at(-1)?.finishReason ?? result.response_metadata?.finish_reason;
            emit('model_end', {
              step, status: 'ok', finishReason, ms: Math.round(performance.now() - started), usage: tokens ?? null,
              responseMetadata: clean(result.response_metadata),
              content: clean(result.text),
              toolCalls: clean(result.tool_calls ?? []),
              providerToolCalls:clean(result.additional_kwargs?.tool_calls),
              invalidToolCalls: clean(result.invalid_tool_calls ?? []),
            });
            if (['length', 'content_filter', 'insufficient_system_resource'].includes(finishReason)) {
              throw Object.assign(Error(`模型响应结束原因为 ${finishReason}。`), { code: 'MODEL_FINISH' });
            }
            return result;
          } catch (error) {
            if (error.code !== 'MODEL_FINISH') {
              emit('model_end', { step, status: 'error', error: clean(error.message), ms: Math.round(performance.now() - started) });
            }
            throw error;
          }
        },
        async wrapToolCall(request) {
          // 方案提交既可以直接调用，也可能经 callTool{name:'submit_application_plan'} 包一层。
          // 两种形式都拦截到本地协议，避免在 MCP 发现层被当成「还没展开」拦掉。
          const planCall = (() => {
            if ([planTool.name, revisionTool.name].includes(request.toolCall.name)) {
              return { name: request.toolCall.name, args: request.toolCall.args ?? {} };
            }
            if (request.toolCall.name === 'callTool') {
              const inner = request.toolCall.args?.name;
              if ([planTool.name, revisionTool.name].includes(inner)) {
                return { name: inner, args: request.toolCall.args?.arguments ?? {} };
              }
            }
            return null;
          })();
          const planAvailable = planCall && ((planCall.name === planTool.name && submitPlan) || (planCall.name === revisionTool.name && revisePlan));
          if (planAvailable) {
            const { id } = request.toolCall;
            const { name, args } = planCall;
            emit('tool_start',{id,name,args,source:'model',discoverySource:'protocol'});
            const started=performance.now();
            try {
              signal.throwIfAborted();
              if (confirmed) throw Error('当前版本正在执行，新设计请另起一轮审阅。');
              if (JSON.stringify(clean(args)) !== JSON.stringify(args)) throw Error('方案包含凭据。');
              const part=name===planTool.name ? assemble(args) : null;
              if (part?.summary) {
                emit('tool_end',{id,name,status:'ok',result:part.summary,ms:Math.round(performance.now()-started)});
                return new ToolMessage({name,tool_call_id:id,content:JSON.stringify(part.summary)});
              }
              const item=part ? submitPlan(part.plan) : revisePlan(args);
              emit('plan_proposed',{item});
              const result={id:item.id,version:item.version,workspaceId:item.workspaceId,counts:item.counts,status:'awaiting_confirmation'};
              emit('tool_end',{id,name,status:'ok',result,ms:Math.round(performance.now()-started)});
              return new ToolMessage({name,tool_call_id:id,content:JSON.stringify(result)});
            } catch (e) {
              emit('tool_end',{id,name,status:'blocked',stage:'plan_validation',error:clean(e.message),ms:Math.round(performance.now()-started)});
              return new ToolMessage({name,tool_call_id:id,content:clean(e.message),status:'error'});
            }
          }
          // 澄清问题同样支持直接调用与 callTool 信封两种形式，统一落到本地协议。
          const clarifyCall = (() => {
            if (request.toolCall.name === clarifyTool.name) return { name: clarifyTool.name, args: request.toolCall.args ?? {} };
            if (request.toolCall.name === 'callTool' && request.toolCall.args?.name === clarifyTool.name) {
              return { name: clarifyTool.name, args: request.toolCall.args?.arguments ?? {} };
            }
            return null;
          })();
          if (clarifyCall) {
            const { id } = request.toolCall;
            const { args } = clarifyCall;
            emit('tool_start', { id, name: clarifyTool.name, args, source: 'model', discoverySource: 'protocol' });
            const started = performance.now();
            try {
              signal.throwIfAborted();
              if (confirmed) throw Error('当前版本正在执行，不能再发起澄清。');
              if (JSON.stringify(clean(args)) !== JSON.stringify(args)) throw Error('澄清问题包含凭据。');
              const item = validateClarification(args);
              clarifications.push(item);
              emit('clarification_proposed', { item });
              emit('tool_end', { id, name: clarifyTool.name, status: 'ok', result: { status: 'awaiting_answers', questions: item.questions }, ms: Math.round(performance.now() - started) });
              return new ToolMessage({ name: clarifyTool.name, tool_call_id: id, content: JSON.stringify({ status: 'awaiting_answers', questions: item.questions }) });
            } catch (e) {
              emit('tool_end', { id, name: clarifyTool.name, status: 'blocked', stage: 'clarify_validation', error: clean(e.message), ms: Math.round(performance.now() - started) });
              return new ToolMessage({ name: clarifyTool.name, tool_call_id: id, content: clean(e.message), status: 'error' });
            }
          }
          if (request.toolCall.name === environmentTool.name) {
            const { id, name, args } = request.toolCall;
            emit('tool_start', { id, name, args, source: 'model', discoverySource: 'protocol' });
            if (escalatedOnce) {
              const error = '本轮环境已接通，请直接使用可见工具继续。';
              emit('tool_end', { id, name, status: 'blocked', stage: 'environment', error });
              return new ToolMessage({ name, tool_call_id: id, content: error, status: 'error' });
            }
            escalateRequested = true;
            escalatedAt = performance.now();
            emit('tool_end', { id, name, status: 'ok', source: 'model', discoverySource: 'protocol', result: { status: 'environment_requested' } });
            return new ToolMessage({ name, tool_call_id: id, content: '{"status":"environment_requested","note":"真实环境将在同一轮接通，请直接继续处理用户目标。"}' });
          }
          if (!bound) {
            const { id, name, args } = request.toolCall;
            const error = '当前轮次没有绑定 MCP 工具。' + (escalatable(route) && !escalatedOnce
              ? '需要真实环境时请调用 request_environment。'
              : '请说明需要查询的真实资源或当前可完成的事项。');
            emit('tool_start', { id, name, args, source: 'model' });
            emit('tool_end', { id, name, actualArgs: args, source: 'model', sent: false, status: 'blocked',
              stage: 'model_binding', failureKind: 'tool_unavailable', error });
            return new ToolMessage({ name, tool_call_id: id, content: error, status: 'error' });
          }
          const { toolCall } = request;
          return new ToolMessage({ ...await bound.execute(toolCall), name: toolCall.name, tool_call_id: toolCall.id });
        },
      });
      const model = makeModel(config, {
        thinkingOverride,
        definitions: () => requestDefinitions,
        onRequest(proof) {
          const evidence = { ...proof, strategy, mcpCount:proof.names.filter(n=>n!==planTool.name && n!==revisionTool.name && n!==environmentTool.name).length, step: modelCalls, providerStatus: null, at: new Date().toISOString() };
          modelRequests.push(evidence);
          snapshot({ modelRequests });
          emit('model_request', evidence);
        },
        onFinish(reason) {modelRequests.at(-1).finishReason=reason;},
        onResponse(proof, providerStatus) {
          modelRequests.at(-1).providerStatus = providerStatus;
          snapshot({ modelRequests });
          emit('model_response', { step: modelCalls, providerStatus, count: proof.count });
        },
      });
      const agent = createAgent({
        model, tools: registry.tools,
        systemPrompt: new SystemMessage(context.system + catalogIndex), middleware: [middleware],
      });
      // Discovery responses belong to one turn and cannot grant a capability in later turns.

      const contextMessages = route === 'none' ? turnMessages.filter(m => m.type !== 'tool' && !m.tool_calls?.length) : turnMessages;
      inheritedCount = contextMessages.length;
      // 首轮追加本轮输入；升级后的轮次已从上一轮消息里带着输入继续。
      const stream = await agent.stream({ messages: [...contextMessages, ...(pass === 1 ? [new HumanMessage(input)] : [])] }, {
        signal, recursionLimit: 2 * config.limits.modelCalls + 5, streamMode: ['messages', 'values'],
      });
      for await (const [mode, value] of stream) {
        signal.throwIfAborted();
        if (mode === 'values') finalMessages = value.messages;
        if (mode === 'messages') {
          const [message, metadata] = value;
          if (message.type === 'ai' && message.text) emit('delta', { step: metadata.langgraph_step, text: clean(message.text) });
        }
      }
      signal.throwIfAborted();
      if (escalateRequested) {
        // 模型在缺少环境的轮次内要求真实环境：重新绑定工具并在同一轮继续。
        if (pass > 1) throw Error('环境升级后仍未完成本轮。');
        const from = route;
        turnMessages = finalMessages ?? turnMessages;
        escalateRequested = false;
        escalatedOnce = true;
        route = escalationRoute(from);
        needsMcp = true;
        strategy = 'discovery';
        emit('route_escalated', { from, to: route, step: modelCalls, ms: Math.round(performance.now() - escalatedAt) });
        if (prepareContext) context = prepareContext(route);
        if (clean(context.system) !== context.system) throw Error('上下文含已配置凭据。');
        finalMessages = undefined;
        continue;
      }
      if (finalMessages?.at(-1)?.type !== 'ai' || finalMessages.at(-1).tool_calls?.length) {
        throw Error('运行结束时未收到最终模型回复。');
      }
      break;
    }
    if (confirmed && bound) {
      verification=await bound.verify();
      emit('plan_readback',{verification});
      signal.throwIfAborted();
    }
  } catch (error) {
    status = stopSignal?.aborted ? 'stopped' : deadline.aborted ? 'timeout' :
      stopReason ? 'stalled' : modelBudgetReached ? 'budget_exceeded' : 'failed';
    if (status === 'stalled') emit('loop_stopped', stopReason);
    else errorMessage = status === 'stopped' ? '用户已停止运行。' :
      status === 'timeout' ? '已达到运行总时限。' :
      status === 'budget_exceeded' ? '已达到模型调用预算。' : clean(error.message);
  } finally {
    if (confirmed && bound && !verification && !signal.aborted && stopReason?.code !== 'service_unavailable') {
      verification=await bound.verify();
      emit('plan_readback',{verification});
    }
    if (modelRequests.length) snapshot({modelRequests});

    await bound?.settle();
    await connection?.close();
  }
  let accepted = history;
  let answer = '';
  if (status === 'completed') {
    answer = clean(finalMessages?.at(-1)?.text ?? '');
    accepted = [...history, ...finalMessages.slice(inheritedCount)];
  } else if (status === 'stalled') {
    const { code, tool, attempts, successfulWrites, unknownWrites } = stopReason;
    const summary = code === 'service_unavailable' ? `服务连续异常 ${attempts} 次，已停止本轮。最后涉及的工具为 ${tool}。` :
      `${tool} 已重复失败 ${attempts} 次，本轮停在这一步。`;
    const progress = successfulWrites ? `有 ${successfulWrites} 次写入已收到成功响应，可在运行轨迹中查看明细。` : '';
    const pending = unknownWrites ? `有 ${unknownWrites} 次写入可能已生效。恢复后先查看目标资源，再决定是否补做。` : '';
    answer = clean([summary, progress, pending].filter(Boolean).join('\n\n'));
    accepted = [...history, new HumanMessage(input), new AIMessage(answer)];
  } else {
    // 中断轮次也要保留已经发生的消息，否则下一轮会以为什么都没做过。
    const partial = finalMessages ? finalMessages.slice(inheritedCount) : [];
    const lastAi = partial.findLast(message => message.type === 'ai' && message.tool_calls?.length);
    const answered = new Set(partial.filter(message => message.type === 'tool').map(message => message.tool_call_id));
    if (lastAi) {
      for (const call of lastAi.tool_calls) {
        if (answered.has(call.id)) continue;
        partial.push(new ToolMessage({
          tool_call_id: call.id, name: call.name, status: 'error',
          content: JSON.stringify({ status: 'unknown', note: '本轮在工具执行期间中断，结果未知；继续前先只读核对实际资源状态。' }),
        }));
      }
    }
    const label = { timeout: '运行超时', stopped: '用户停止', budget_exceeded: '预算耗尽', failed: '执行失败' }[status] ?? '中断';
    const note = new AIMessage({ content: `本轮因${label}中断，已保留中断前的工具调用与结果。继续前请先只读核对实际资源状态，再决定补做或继续。`, additional_kwargs: { interruption: true } });
    accepted = partial.length ? [...history, ...partial, note] : [...history, new HumanMessage(input), note];
  }
  return { status, verification, ...(status === 'stalled' && { stopReason }), error: errorMessage, answer, history: accepted, modelCalls,
    usage: usage.callsReported ? usage : null, clarifications, pendingConfirmations: bound?.pendingConfirmations ?? [] };
}
