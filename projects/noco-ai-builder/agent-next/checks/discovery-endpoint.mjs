import { readConfig } from '../core/config.mjs';
import { connectMcp } from '../core/tools.mjs';
const { mcp } = readConfig();
const url = new URL(mcp.url);
url.pathname = url.pathname.replace(/\/mcp(?=\/|$)/, '/mcp-discovery');
try {
  const client = await connectMcp({ ...mcp, url: url.href }, { signal: AbortSignal.timeout(45000), timeout: 45000 });
  try { console.log(JSON.stringify({ server: client.server, count: client.tools.length, entrypoints: client.tools.filter(t => ['listTools','callTool'].includes(t.name)) })); }
  finally { await client.close(); }
} catch (error) { console.error(error.code ?? error.cause?.code ?? error.name, String(error.message).match(/\b[45]\d\d\b/)?.[0] ?? 'connection failed'); process.exitCode = 1; }
