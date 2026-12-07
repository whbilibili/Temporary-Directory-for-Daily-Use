import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {readFileSync} from 'node:fs';
import {errorDetail,isolateRuntime,startAttempt} from './evidence.mjs';

export async function observeViews(mcp,baseId,views) {
  const {list,idOf}=await import('../server/mcp.mjs');
  const observations={};
  for(const view of views) {
    const entry={};
    observations[view.id]=entry;
    const args={baseId,viewId:view.id};
    for(const [key,tool] of [['detail','getView'],['filters','listFilters'],['sorts','listSorts']]) {
      try {
        const result=await mcp.call(tool,args);
        if(key==='detail') {
          const detail=result.view??result;
          if(idOf(detail)!==view.id) throw Error('视图明细返回了不同 ID。');
          entry.detail={id:view.id,options:detail.options};
        } else {
          // This connector omits the empty filters member rather than returning an array.
          if(key==='filters'&&result&&Object.keys(result).length===0) entry.filters=[];
          else entry[key]=list(result,key);
        }
      } catch(error) {
        entry.errors??={};
        entry.errors[key]=errorDetail(error);
      }
    }
  }
  return observations;
}

async function capture(dirs) {
  if(!dirs.length) throw Error('用法：capture-view-configuration.mjs <真实 build 目录 ...>');
  const read=file=>JSON.parse(readFileSync(file,'utf8'));
  const attempt=startAttempt('view_configuration_readback');
  let mcp;
  const entries=[];
  try {
    isolateRuntime(join('.data/evaluation',attempt.id));
    const {connect,list,idOf}=await import('../server/mcp.mjs');
    mcp=await connect('live');
    for(const dir of dirs) {
      const report=read(join(dir,'report.json')), state=read(join(dir,'readback.json'));
      if(report.action!=='build'||report.mode!=='live'||report.cohort!=='seed'||state.workspaceId!==report.workspaceId||
        !report.attempt||!state.baseId) throw Error('需要真实搭建证据。');
      const bases=list(await mcp.call('listBases',{workspaceId:state.workspaceId}),'bases');
      if(!bases.some(base=>idOf(base)===state.baseId)) throw Error('原测试应用未在指定空间回读。');
      const plan=read(join(dir,'confirmed-plan.json')).plan;
      const targetTitles=new Set(plan.tables.map(table=>table.title));
      const views=state.tables.filter(table=>targetTitles.has(table.title)).flatMap(table=>table.views);
      const viewConfiguration=await observeViews(mcp,state.baseId,views);
      const entry={runId:report.attempt,workspaceId:state.workspaceId,baseId:state.baseId,viewConfiguration};
      entries.push(entry);
      attempt.event('view_configuration_observed',{runId:entry.runId,viewCount:views.length});
    }
  } catch(error) {
    process.exitCode=1;
    attempt.event('error',errorDetail(error));
  } finally {
    await mcp?.close().catch(error=>attempt.event('close_error',errorDetail(error)));
    attempt.json('view-configuration.json',{observedAt:new Date().toISOString(),source:'supplementary_live_readback',entries});
    attempt.event('finished',{status:process.exitCode?'error':'observed',observations:entries.length});
  }
}

if(process.argv[1]&&import.meta.url===pathToFileURL(resolve(process.argv[1])).href) {
  await capture(process.argv.slice(2));
}
