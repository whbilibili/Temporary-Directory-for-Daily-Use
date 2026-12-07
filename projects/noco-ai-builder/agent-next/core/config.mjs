const prefix = 'AGENT_NEXT_';
const authHeaders = ['xc-mcp-token', 'x-api-key', 'Authorization', 'xc-token'];

function endpoint(value, label) {
  try {
    const url = new URL(value);
    const loopback = ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname);
    if ((url.protocol === 'https:' || (loopback && url.protocol === 'http:')) &&
        !url.username && !url.password && !url.hash) return url;
  } catch {
    // Configuration errors must not echo the URL.
  }
  throw Error(`${label} 需要 HTTPS 或本机 HTTP 地址。`);
}

export function readConfig(env = process.env) {
  const get = (key, fallback = '') => env[prefix + key]?.trim() || fallback;
  const number = (key, fallback, min, max, integer = true) => {
    const raw = get(key);
    if (!raw) return fallback;
    const value = Number(raw);
    if (!Number.isFinite(value) || value < min || value > max || (integer && !Number.isInteger(value))) {
      throw Error(`${prefix + key} 超出支持范围。`);
    }
    return value;
  };
  const flag = (key, fallback = 'false') => {
    const value = get(key, fallback);
    if (!['true', 'false'].includes(value)) throw Error(`${prefix + key} 只接受 true 或 false。`);
    return value === 'true';
  };
  const baseURL = endpoint(get('MODEL_BASE_URL', 'https://api.deepseek.com'), '模型 API');
  if (baseURL.search) throw Error('模型 API Base URL 不接受查询参数。');
  const model = {
    baseURL: baseURL.href.replace(/\/$/, ''),
    id: get('MODEL_ID', 'deepseek-flash'),
    thinking: flag('MODEL_THINKING', 'true') ? 'enabled' : 'disabled',
    reasoningEffort: get('REASONING_EFFORT', 'high'),
    maxTokens: number('MAX_TOKENS', 8192, 1, 393216),
    temperature: number('TEMPERATURE', undefined, 0, 2, false),
    topP: number('TOP_P', undefined, Number.MIN_VALUE, 1, false),
  };
  if (!['low', 'high', 'max'].includes(model.reasoningEffort)) throw Error('AGENT_NEXT_REASONING_EFFORT 只接受 low、high 或 max。');
  if (model.temperature !== undefined && model.topP !== undefined) throw Error('请只设置 temperature 或 top_p 之一。');
  const mcpURL = get('MCP_URL');
  const authHeader = get('MCP_AUTH_HEADER', 'xc-mcp-token');
  if (!authHeaders.includes(authHeader)) throw Error('MCP 认证头无效。');
  const mcp = {
    url: mcpURL ? endpoint(mcpURL, 'NocoDB MCP').href : '',
    token: get('MCP_TOKEN'),
    authHeader,
    workspaceId: get('TEST_WORKSPACE_ID'),
    sandboxConfirmed: flag('MCP_SANDBOX_CONFIRMED'),
    workspaceOnly: flag('MCP_WORKSPACE_ONLY'),
  };
  mcp.ready = Boolean(mcp.url && mcp.token && mcp.workspaceId && (mcp.sandboxConfirmed || mcp.workspaceOnly));
  return {
    port: number('PORT', 4390, 1, 65535),
    model,
    apiKey: get('MODEL_API_KEY'),
    mcp,
    limits: {
      modelCalls: number('MAX_MODEL_CALLS', 32, 1, 64),
      toolCalls: number('MAX_TOOL_CALLS', 48, 1, 100),
      requestMs: number('REQUEST_TIMEOUT_MS', 60000, 100, 180000),
      runMs: number('RUN_TIMEOUT_MS', 120000, 100, 600000),
    },
    buildLimits:{
      modelCalls:number('BUILD_MAX_MODEL_CALLS',64,1,64),
      toolCalls:number('BUILD_MAX_TOOL_CALLS',100,1,100),
      requestMs:number('REQUEST_TIMEOUT_MS',30000,100,180000),
      runMs:number('BUILD_RUN_TIMEOUT_MS',600000,100,600000),
    },
    promptVersion: get('PROMPT_VERSION', 'v1.3'),
    clarifyBudget: number('CLARIFY_BUDGET', 2, 0, 6),
    skillEnabled: flag('SKILL_ENABLED', 'true'),
    skillMode: (() => {
      const value = get('SKILL_MODE', 'routed');
      if (!['routed', 'full'].includes(value)) throw Error(`${prefix}SKILL_MODE 只接受 routed 或 full。`);
      return value;
    })(),
  };
}

export function sanitize(config) {
  const secrets = [config.apiKey, config.mcp.url, config.mcp.token].filter(Boolean)
    .flatMap(value => [value, encodeURIComponent(value), JSON.stringify(value).slice(1, -1)]);
  const clean = value => {
    if (typeof value === 'string') {
      const text=secrets.reduce((str,secret)=>str.replaceAll(secret,'[已隐藏]'),value)
        .replace(/(?:Bearer\s+|sk-)[\w.-]{16,}/gi,'[已隐藏]');
      if (/^\s*[\[{]/.test(text) && /password|access[_-]?token|secret|api[_-]?key|authorization|credential/i.test(text)) {
        try {
          const parsed=JSON.parse(text);
          const redacted=clean(parsed);
          if (JSON.stringify(redacted)!==JSON.stringify(parsed)) return JSON.stringify(redacted);
        } catch { /* Some provider messages contain prose after a JSON fragment. */ }
      }
      return text;
    }
    if (Array.isArray(value)) return value.map(clean);
    if (value && typeof value === 'object') {
      return Object.fromEntries(Object.entries(value).map(([key, item]) => [clean(key), typeof item==='string' && /^(?:password|secret|client_secret|token|access_token|refresh_token|api[_-]?key|authorization|credential)$/i.test(key) ? '[已隐藏]' : clean(item)]));
    }
    return value;
  };
  return clean;
}
