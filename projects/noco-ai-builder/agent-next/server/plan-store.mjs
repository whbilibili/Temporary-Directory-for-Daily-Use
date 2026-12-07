import { existsSync, linkSync, unlinkSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { randomUUID } from 'node:crypto';
import { join } from 'node:path';
import { proposal } from '../core/plans.mjs';

export function planStore(root, sessionId, target) {
  const dir = join(root, '.plans', sessionId);
  mkdirSync(dir, { recursive: true, mode: 0o700 });
  const path = (v, type) => join(dir, v + '.' + type + '.json');
  const read = (v, type) => JSON.parse(readFileSync(path(v, type), 'utf8'));
  function write(v,type,value) {
    const tmp=join(dir,randomUUID()+'.tmp');
    writeFileSync(tmp,JSON.stringify(value),{flag:'wx',mode:0o600});
    try { linkSync(tmp,path(v,type)); }
    finally { unlinkSync(tmp); }
  }
  function latestVersion() {
    let v = 0;
    while (existsSync(path(v + 1, 'plan'))) v++;
    return v;
  }
  function current() {
    for (let v = latestVersion(); v > 0; v--) {
      const item = read(v, 'plan');
      if (item.workspaceId === target.workspaceId) {
        return { ...item, confirmation: existsSync(path(v, 'confirmation')) ? read(v, 'confirmation') : null };
      }
    }
    return null;
  }
  return {
    current,
    submit(args, runId) {
      const item = proposal(args, current(), { ...target, sessionId, runId });
      item.version = latestVersion() + 1;
      write(item.version, 'plan', item);
      return item;
    },
    confirm(ref, runId) {
      const item = current();
      if (!item || item.id !== ref.id || item.version !== ref.version || item.workspaceId !== ref.workspaceId ||
          item.signature !== target.signature || item.confirmation) {
        throw Object.assign(Error('方案版本、授权状态或目标连接已变更，请刷新后核对。'), { status: 409 });
      }
      const confirmation = { id: item.id, version: item.version, workspaceId: item.workspaceId, runId, at: new Date().toISOString() };
      write(item.version, 'confirmation', confirmation);
      return { ...item, confirmation };
    },
  };
}
