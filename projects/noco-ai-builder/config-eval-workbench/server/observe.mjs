// Telemetry is scoped to this async operation. Its failures never authorize or interrupt work.
import { AsyncLocalStorage } from 'node:async_hooks';
export const observers = new AsyncLocalStorage();
export function observe(event, value) {
  try { observers.getStore()?.(event, value); }
  catch { console.warn('配置观测未完成。'); }
}
