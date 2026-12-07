import { connectMcp, discoveryURL, executionAccess, payload, registerMcpTools } from '../core/tools.mjs';

const catalogTools = new Set(['listWorkspaces', 'listBases', 'getBaseSchema', 'getTablesList', 'listDashboards']);
const categories = { listWorkspaces: 'workspaces', listDashboards: 'dashboards' };
const fail = (status, message) => { throw Object.assign(Error(message), { status }); };

function list(data, key) {
  const items = [data, data?.[key], data?.list, data?.items, data?.results, data?.data, data?.resources].find(Array.isArray);
  if (!items) fail(502, 'MCP 返回了无法识别的资源列表。');
  return items;
}

function resource(item) {
  const id = item?.id ?? item?.Id;
  const title = item?.title ?? item?.name;
  return { id, title: typeof title === 'string' && title.trim() ? title : id };
}

function resources(items) {
  return [...new Map(items.map(resource).filter(item => typeof item.id === 'string' && item.id)
    .map(item => [item.id, item])).values()];
}

export function createWorkspaceBrowser(config) {
  const { mcp } = config;
  // Catalog reads are background work: reuse the discovery connection and its
  // tool catalog instead of paying a fresh handshake on each browse.
  const cache = { catalogTtlMs: 10 * 60_000, idleMs: 10 * 60_000 };
  const verifiedTtlMs = 10 * 60_000;
  const verified = new Map();
  const markVerified = items => {
    const expiresAt = Date.now() + verifiedTtlMs;
    for (const { id } of items) if (typeof id === 'string' && id) verified.set(id, expiresAt);
  };
  const isVerified = id => (verified.get(id) ?? 0) > Date.now();
  let registered = null;

  async function withCatalog(action, signal) {
    if (!mcp.ready) fail(409, '请配置 NocoDB MCP 连接。');
    let connection;
    try {
      const catalogConfig = { ...mcp, url: discoveryURL(mcp.url), workspaceOnly: false };
      connection = await connectMcp(catalogConfig, { timeout: config.limits.requestMs, signal, cache });
      const fingerprint = connection.timings?.catalogFingerprint;
      const definitions = connection.tools.filter(tool =>
        (catalogTools.has(tool.name) && tool.access === 'read') ||
        (['listTools', 'callTool'].includes(tool.name) && tool.access !== 'blocked'));
      if (!registered || registered.fingerprint !== fingerprint || registered.count !== definitions.length) {
        registered = { fingerprint, count: definitions.length, policies: registerMcpTools(definitions).policies };
      }
      const policies = registered.policies;
      const discovered = new Map();
      async function call(name, args) {
        const data = payload(await connection.call(name, args));
        if (!data || data.isError || data.error) fail(502, `MCP 未能完成 ${name} 查询。`);
        return data;
      }
      async function resolve(name) {
        if (policies.has(name)) return policies.get(name);
        if (discovered.has(name)) return discovered.get(name);
        const category = categories[name];
        if (!category || !policies.has('callTool') || !policies.get('listTools')?.validate({ category })) return;
        const data = await call('listTools', { category });
        const definition = data.category === category && Array.isArray(data.tools) &&
          data.tools.find(tool => tool?.name === name && tool.inputSchema?.type === 'object');
        const policy = definition && executionAccess(definition, catalogConfig) === 'read' ?
          registerMcpTools([definition]).policies.get(name) : undefined;
        discovered.set(name, policy);
        return policy;
      }
      async function read(name, args) {
        if (!(await resolve(name))?.validate(args)) fail(502, `当前连接不支持 ${name} 查询。`);
        if (policies.has(name)) return call(name, args);
        const wrapped = { name, arguments: args };
        if (!policies.get('callTool')?.validate(wrapped)) fail(502, `当前连接不支持 ${name} 查询。`);
        const value = await call('callTool', wrapped);
        const data = Array.isArray(value.content) ? payload(value) : value;
        if (!data || data.isError || data.error) fail(502, `MCP 未能完成 ${name} 查询。`);
        return data;
      }
      return await action({ has: async name => Boolean(await resolve(name)), read });
    } catch (error) {
      if (error.status) throw error;
      fail(502, 'NocoDB MCP 暂不可用，请重试。');
    } finally {
      await connection?.close();
    }
  }

  async function workspaces({ has, read }) {
    if (!await has('listWorkspaces')) return [{ id: mcp.workspaceId, title: mcp.workspaceId }];
    return resources(list(await read('listWorkspaces', {}), 'workspaces'));
  }

  function assertListed(items, workspaceId) {
    if (!items.some(item => item.id === workspaceId)) fail(404, '当前连接无法访问该工作空间。');
  }

  async function loadWorkspaces(signal) {
    if (!mcp.ready) return mcp.workspaceId ? [{ id: mcp.workspaceId, title: mcp.workspaceId }] : [];
    return withCatalog(async catalog => {
      const items = await workspaces(catalog);
      markVerified(items);
      return items;
    }, signal);
  }

  return {
    list: loadWorkspaces,
    async assertSelectable(workspaceId, signal) {
      if (workspaceId === mcp.workspaceId) return;
      if (typeof workspaceId !== 'string' || !workspaceId.trim() || workspaceId.length > 160) fail(400, '工作空间 ID 无效。');
      // The chat page loads the workspace list before it can create a session,
      // so a session bound to a listed workspace needs no second live check.
      if (isVerified(workspaceId)) return;
      await withCatalog(async catalog => {
        const items = await workspaces(catalog);
        assertListed(items, workspaceId);
        markVerified(items);
      }, signal);
    },
    browse(workspaceId, baseId, signal) {
      return withCatalog(async catalog => {
        const { has, read } = catalog;
        if (workspaceId !== mcp.workspaceId && !isVerified(workspaceId)) {
          const items = await workspaces(catalog);
          assertListed(items, workspaceId);
          markVerified(items);
        }
        const args = { workspaceId };
        const bases = resources(list(await read('listBases', args), 'bases'));
        if (baseId === undefined) return { bases };
        if (!bases.some(base => base.id === baseId)) fail(404, '应用不属于当前工作空间，或已不可访问。');
        const baseArgs = { baseId };
        const tableTool = await has('getBaseSchema') ? 'getBaseSchema' : 'getTablesList';
        const results = await Promise.allSettled([
          read(tableTool, baseArgs).then(data => list(data, 'tables').flatMap(table => {
            const item = resource(table);
            return typeof item.id === 'string' && item.id ? [{ ...item, views: resources(Array.isArray(table.views) ? table.views : []) }] : [];
          })),
          read('listDashboards', baseArgs).then(data => resources(list(data, 'dashboards'))),
        ]);
        const [tables, dashboards] = results.map(result => result.status === 'fulfilled' ? result.value : null);
        return { tables, dashboards };
      }, signal);
    },
  };
}
