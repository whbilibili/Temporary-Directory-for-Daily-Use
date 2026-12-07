import {isolateRuntime, startAttempt, errorDetail} from './evidence.mjs';
import {join} from 'node:path';

const [workspaceId, baseId] = process.argv.slice(2);
if (!workspaceId || !baseId) throw Error('请提供测试空间及测试应用 ID。');
const run = startAttempt('snapshot-repeatability');
try {
  isolateRuntime(join('.data/evaluation',run.id));
  const {captureWorkspace} = await import('./platform-state.mjs');
  const snapshots = [];
  for (const i of [1,2,3]) {
    const value = await captureWorkspace(workspaceId,baseId,{observations:false,targetOnly:true});
    run.json('snapshot-'+i+'.json',value);
    snapshots.push(value.bases.find(b=>b.id===baseId)?.fingerprint);
  }
  run.json('report.json',{workspaceId,baseId,fingerprints:snapshots,stable:new Set(snapshots).size===1 && snapshots.every(Boolean)});
} catch(error) {
  run.event('error',errorDetail(error));
  process.exitCode = 1;
}
