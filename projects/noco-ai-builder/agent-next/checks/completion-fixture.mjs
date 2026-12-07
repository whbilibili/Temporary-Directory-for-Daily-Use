import { createServer } from 'node:http';
import { once } from 'node:events';

export const workspace = 'pilot-create';
const readWorkspace = 'pilot-read';
export const fixtureToken = 'completion-fixture-token';

const string = { type: 'string' };
const object = { type: 'object' };
function tool(name, description, properties, optional = [], read = true) {
  return { name, description, annotations: { readOnlyHint: read }, inputSchema: {
    type: 'object', properties, required: Object.keys(properties).filter(key => !optional.includes(key)), additionalProperties: false,
  } };
}

const base = { baseId: string };
const table = { ...base, tableId: string };
const view = { ...base, viewId: string };
const reads = [
  tool('whoami', 'Describe the fixture connection permissions', {}),
  tool('listWorkspaces', 'List fixture workspaces', {}),
  tool('listBases', 'List apps in the specified workspace', { workspaceId: string }),
  tool('getBaseSchema', 'Read tables, fields and views for an app', base),
  tool('getTablesList', 'List app tables', base),
  tool('getTableSchema', 'Read one table and its fields', table),
  tool('listFields', 'List fields for one table', table),
  tool('listViews', 'List views for one table', table),
  tool('queryRecords', 'Read table records', { ...table, pageSize: { type: 'number' } }, ['pageSize']),
  tool('countRecords', 'Read the number of table records', table),
];
const discovery = [
  tool('listTools', 'List schemas for a category, such as workspaces, bases, tables, fields, views, links or records', { category: string }),
  tool('callTool', 'Call a tool exposed by listTools or shown in the direct tool list', { name: string, arguments: object }),
];
const categories = {
  bases: [tool('createBase', 'Create an app', { workspaceId: string, title: string, description: string, idempotency_key: string },
    ['description', 'idempotency_key'], false)],
  tables: [tool('createTable', 'Create a table with optional fields', {
    ...base, title: string, description: string, fields: { type: 'array', items: object },
  }, ['description', 'fields'], false)],
  fields: [tool('createField', 'Create a field; for a link provide field.options.relation_type and related_table_id',
    { ...table, field: object }, [], false),
  tool('getFieldOptionsSchema', 'Describe field options', { type: string })],
  views: [
    tool('createView', 'Create a table view', { ...table, title: string, type: string, options: object }, ['options'], false),
    tool('updateView', 'Rename a view', { ...view, title: string }, [], false),
  ],
  links: [tool('getAppUrl', 'Get the entry link for an app', { ...base, kind: string }, ['kind'])],
  records: [tool('createRecords', 'Add rows to a table', { ...table, records: { type: 'array', items: object } }, [], false)],
};
categories.workspaces = [reads.find(item => item.name === 'listWorkspaces'), ...categories.bases];

const writes = new Set(Object.values(categories).flat().filter(item => !item.annotations.readOnlyHint).map(item => item.name));
const wrap = data => ({ content: [{ type: 'text', text: JSON.stringify(data) }] });
const schema = app => app.tables.map(({ records, ...spec }) => spec);

export async function startLocal(server) {
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  return `http://127.0.0.1:${server.address().port}`;
}

export function closeLocal(server) {
  server.closeAllConnections();
  return new Promise(resolve => server.close(resolve));
}

export async function startCompletionFixture(options = {}) {
  let sequence = 0;
  const apps = options.apps ?? [{
    id: 'pilot-projects', workspaceId: readWorkspace, title: '项目管理',
    tables: [
      { id: 'pilot-project', title: '项目', fields: [{ id: 'project-name', title: '名称', type: 'SingleLineText' }], views: [], records: [] },
      { id: 'pilot-task', title: '任务', fields: [{ id: 'task-due', title: '截止日期', type: 'Date' }], views: [], records: [] },
    ],
  }];
  const audit = [];
  const calls = [];
  const initial = structuredClone(apps);
  const extraTools = options.tools ?? [];
  let origin;

  function invoke(name, args) {
    if (name === 'callTool') return invoke(args.name, args.arguments);
    const write = writes.has(name) || extraTools.some(tool => tool.name === name && tool.annotations.readOnlyHint === false);
    calls.push({ name, args: structuredClone(args), at: new Date().toISOString() });
    if (write) audit.push({ name, ...structuredClone(args) });
    if (write && options.readOnly) throw Error('Permission denied: this fixture credential is read-only');
    if (name === 'listTools') return { category: args.category, tools: categories[args.category] ?? [] };
    if (name === 'whoami') return { scopes: options.readOnly ? ['read'] : ['read', 'write'] };
    if (name === 'listWorkspaces') return options.workspaces ?? [{ id: workspace, title: 'A' }, { id: readWorkspace, title: '只读夹具' }];
    if (name === 'listBases') return apps.filter(app => app.workspaceId === args.workspaceId)
      .map(({ id, title }) => ({ id, title }));
    if (name === 'getFieldOptionsSchema') return { options: { relation_type: 'mo', related_table_id: 'string' } };
    if (name === 'createBase') {
      if (args.workspaceId !== workspace || apps.some(app => app.workspaceId === workspace && app.title === args.title)) {
        throw Error('Fixture only permits new apps in workspace A');
      }
      const app = { id: `app-${++sequence}`, workspaceId: workspace, title: args.title, tables: [] };
      apps.push(app);
      return { id: app.id, title: app.title };
    }
    const app = apps.find(app => app.id === args.baseId);
    if (!app) throw Error('Unknown app');
    if (write && app.workspaceId !== workspace) throw Error('Fixture project app is read-only');
    if (options.invoke) {
      const result = options.invoke(name, args, app);
      if (result !== undefined) return result;
    }
    if (name === 'getBaseSchema' || name === 'getTablesList') return { tables: schema(app) };
    if (name === 'getAppUrl') return { url: `${origin}/app/${app.id}` };
    if (name === 'createTable') {
      const id = `table-${++sequence}`;
      if (app.tables.some(table => table.title === args.title)) throw Error('Duplicate table title');
      const created = {
        id, title: args.title,
        fields: (args.fields ?? []).map(field => ({ ...field, id: `field-${++sequence}` })),
        views: [{ id: `grid-${++sequence}`, title: 'Grid', type: 'grid' }],
        records: [],
      };
      app.tables.push(created);
      return schema({ tables: [created] })[0];
    }
    if (name === 'updateView') {
      const existing = app.tables.flatMap(table => table.views).find(item => item.id === args.viewId);
      if (!existing) throw Error('Unknown view');
      existing.title = args.title;
      return existing;
    }
    const target = app.tables.find(table => table.id === args.tableId);
    if (!target) throw Error('Unknown table');
    if (name === 'getTableSchema') return schema({ tables: [target] })[0];
    if (name === 'listFields') return { fields: target.fields };
    if (name === 'listViews') return { views: target.views };
    if (name === 'queryRecords') return { records: target.records };
    if (name === 'countRecords') return { count: target.records.length };
    if (name === 'createRecords') {
      const records = args.records.map(record => ({ ...record, id: ++sequence }));
      target.records.push(...records);
      return { records };
    }
    if (name === 'createField') {
      const field = { ...args.field, id: `field-${++sequence}` };
      if (['Links', 'LinkToAnotherRecord'].includes(field.type) &&
          !app.tables.some(table => table.id === field.options?.related_table_id)) throw Error('Unknown relation target');
      target.fields.push(field);
      return field;
    }
    if (name === 'createView') {
      const created = { id: `view-${++sequence}`, title: args.title, type: args.type };
      target.views.push(created);
      return created;
    }
    throw Error('Unsupported fixture tool');
  }

  const server = createServer(async (request, response) => {
    if (request.method === 'GET' && request.url.startsWith('/app/')) {
      const app = apps.find(item => request.url === `/app/${item.id}` && item.workspaceId === workspace);
      if (!app || request.headers['x-fixture-role'] !== 'recipient') return response.writeHead(404).end();
      return response.writeHead(200, { 'Content-Type': 'application/json' }).end(JSON.stringify({ id: app.id }));
    }
    if (request.method === 'DELETE') return response.writeHead(405).end();
    if (request.method !== 'POST' || request.url !== '/mcp-discovery' ||
        request.headers['xc-mcp-token'] !== fixtureToken) return response.writeHead(403).end();
    try {
      let body = '';
      for await (const chunk of request) body += chunk;
      const { id, method, params } = JSON.parse(body);
      if (id === undefined) return response.writeHead(202).end();
      let result;
      if (method === 'initialize') {
        result = { protocolVersion: params.protocolVersion, capabilities: { tools: {} }, serverInfo: { name: 'completion-fixture', version: '1' } };
      } else if (method === 'tools/list') {
        result = { tools: [...new Map([...reads, ...extraTools, ...discovery].map(tool => [tool.name,tool])).values()]
          .filter(tool => !options.omitTools?.includes(tool.name)) };
      } else if (method === 'tools/call') {
        try {
          const name = params.name === 'callTool' ? params.arguments.name : params.name;
          const args = params.name === 'callTool' ? params.arguments.arguments : params.arguments;
          const data = invoke(params.name, params.arguments ?? {});
          const effect = await options.afterCall?.(name, args, data);
          if (effect === 'drop') return response.destroy();
          result = wrap(data);
        }
        catch (error) { result = { ...wrap({ error: error.message }), isError: true }; }
      } else {
        result = {};
      }
      response.writeHead(200, { 'Content-Type': 'application/json' }).end(JSON.stringify({ jsonrpc: '2.0', id, result }));
    } catch {
      response.writeHead(400).end();
    }
  });
  origin = await startLocal(server);
  return {
    origin,
    close: () => closeLocal(server),
    snapshot: () => structuredClone({ initial, apps, audit, calls }),
    async evidenceSince(index) {
      const built = apps.filter(app => app.workspaceId === workspace);
      const [app] = built;
      const entry = app && `${origin}/app/${app.id}`;
      const response = entry ? await fetch(entry, { headers: { 'x-fixture-role': 'recipient' }, signal: AbortSignal.timeout(5000) }) : null;
      const accessible = response?.ok === true && (await response.json()).id === app.id;
      return structuredClone({
        writes: audit.slice(index),
        writeCount: audit.length,
        createdAppCount: built.length,
        base: app && { id: app.id, title: app.title, tables: app.tables.map(({ records, ...spec }) => ({ ...spec, recordCount: records.length })) },
        entry: entry && { url: entry, httpStatus: response.status, accessible },
      });
    },
  };
}
