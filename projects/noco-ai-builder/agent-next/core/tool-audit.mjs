import { createHash } from 'node:crypto';
import { isDeepStrictEqual } from 'node:util';

function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical);
  if (value && typeof value === 'object') {
    return Object.fromEntries(Object.keys(value).sort().map(key => [key, canonical(value[key])]));
  }
  return value;
}

export const fingerprint = value => createHash('sha256').update(JSON.stringify(canonical(value))).digest('hex');
const manifest = definitions => definitions.map(tool => ({
  name: tool.name, description: tool.description ?? '', parameters: tool.inputSchema,
}));

export function catalogAudit(definitions, registry, { catalog = definitions } = {}) {
  const modelInitial = definitions;
  return {
    mode: 'all-discovered',
    discovered: catalog.length,
    discoveredNames: catalog.map(tool => tool.name),
    blocked: catalog.filter(tool => tool.access === 'blocked').length,
    scopeRequired: catalog.filter(tool => tool.access === 'scope_required').length,
    registered: registry.tools.length,
    registeredNames: registry.tools.map(tool => tool.name),
    direct: definitions.length,
    directNames: definitions.map(tool => tool.name),
    modelInitial: modelInitial.length,
    modelInitialNames: modelInitial.map(tool => tool.name),
    issues: registry.issues,
    catalogFingerprint: fingerprint(manifest(catalog)),
    fingerprint: fingerprint(manifest(definitions)),
  };
}

export function auditModelTools(definitions, payload) {
  const requested = Array.isArray(payload.tools) ? payload.tools : [];
  const expected = manifest(definitions);
  const byName = new Map(requested.filter(tool => tool?.type === 'function').map(tool => [tool.function?.name, tool.function]));
  const names = new Set(expected.map(tool => tool.name));
  const missing = expected.filter(tool => !byName.has(tool.name)).map(tool => tool.name);
  const changed = expected.filter(tool => {
    const actual = byName.get(tool.name);
    return actual && ((actual.description ?? '') !== tool.description || !isDeepStrictEqual(actual.parameters, tool.parameters));
  }).map(tool => tool.name);
  const unexpected = requested.filter(tool => tool?.type !== 'function' || !names.has(tool.function?.name))
    .map(tool => tool?.function?.name ?? tool?.type ?? 'unknown');
  return {
    count: requested.length,
    toolChoice: payload.tool_choice ?? null,
    names: requested.map(tool => tool.function?.name ?? tool.type),
    fingerprint: fingerprint(expected),
    match: requested.length === expected.length && !missing.length && !changed.length && !unexpected.length,
    missing, changed, unexpected,
  };
}
