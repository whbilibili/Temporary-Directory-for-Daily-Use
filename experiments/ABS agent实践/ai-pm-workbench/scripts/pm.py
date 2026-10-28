#!/usr/bin/env python3
"""PM harness CLI. Human stage approval intentionally lives in the web UI."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.core import Store, Error, ROOT, WORKFLOW


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--workspace')
    sub=p.add_subparsers(dest='cmd',required=True)
    sub.add_parser('list');sub.add_parser('doctor')
    q=sub.add_parser('new');q.add_argument('--name',required=True);q.add_argument('--goal',required=True)
    for name in ('show','context','check','handoff'):
        q=sub.add_parser(name);q.add_argument('project');
        if name in ('context','check'):q.add_argument('--stage')
    q=sub.add_parser('import');q.add_argument('project');q.add_argument('--stage',required=True);q.add_argument('--source',required=True);q.add_argument('--stage-copy',action='store_true')
    q=sub.add_parser('task');q.add_argument('project');q.add_argument('--stage',required=True);q.add_argument('--title',required=True);q.add_argument('--done-when',required=True)
    q=sub.add_parser('task-state');q.add_argument('project');q.add_argument('task');q.add_argument('--status',required=True);q.add_argument('--proof',default='')
    q=sub.add_parser('decision');q.add_argument('project');q.add_argument('--stage',required=True);q.add_argument('--title',required=True);q.add_argument('--rationale',required=True);q.add_argument('--actor',required=True)
    q=sub.add_parser('artifact');q.add_argument('project');q.add_argument('--stage',required=True);q.add_argument('--source',required=True);q.add_argument('--expected-hash',required=True)
    a=p.parse_args();store=Store(a.workspace)
    try:
        if a.cmd=='doctor':
            missing=[]
            for s in WORKFLOW:
                for file in (ROOT/'templates'/s['filename'],ROOT/'.agents/skills'/s['skill']/'SKILL.md'):
                    if not file.is_file():missing.append(str(file))
            result=dict(ok=not missing,missing=missing,workspace=str(store.root),python=sys.version.split()[0],model_backend='Codex session; no background model API')
            if missing: print(json.dumps(result,ensure_ascii=False,indent=2));return 2
        elif a.cmd=='list':result=store.list()
        elif a.cmd=='new':result=store.create(a.name,a.goal)
        else:
            data=store.get(a.project);rev=data['revision']
            if a.cmd=='show':result=data
            elif a.cmd=='context':result=store.context(a.project,a.stage)
            elif a.cmd=='check':result=[s['check'] for s in data['stages'] if not a.stage or s['id']==a.stage]
            elif a.cmd=='handoff':result=store.handoff(a.project)
            elif a.cmd=='import':result=store.import_document(a.project,a.stage,a.source,a.stage_copy)
            elif a.cmd=='task':result=store.add_task(a.project,a.stage,a.title,a.done_when,rev)
            elif a.cmd=='task-state':result=store.task_state(a.project,a.task,a.status,a.proof,rev)
            elif a.cmd=='decision':result=store.add_decision(a.project,a.stage,a.title,a.rationale,a.actor,rev)
            elif a.cmd=='artifact':result=store.save(a.project,a.stage,Path(a.source).read_text(),a.expected_hash,rev)
        print(result if isinstance(result,str) else json.dumps(result,ensure_ascii=False,indent=2));return 0
    except (Error,OSError,ValueError) as e:
        print(json.dumps(dict(error=e.message if isinstance(e,Error) else str(e)),ensure_ascii=False),file=sys.stderr);return 2

if __name__=='__main__':sys.exit(main())
