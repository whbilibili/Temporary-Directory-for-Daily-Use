"""Isolated, resumable MCP validation. Raw responses are private local artifacts."""
import json
import sys
import time
from pathlib import Path
from mcp_client import Client, decode

ROOT = Path(__file__).resolve().parent
OUT = ROOT / '.local/full-test'
OUT.mkdir(parents=True, exist_ok=True)
OUT.chmod(0o700)
CATEGORIES = ['workspaces','members','links','tables','fields','filters','sorts','views',
 'shared-views','data-io','record-templates','date-dependencies','duplicates','audits',
 'dashboards','comments','records','attachments','trash','permissions','row-colors',
 'scripts','hooks','view-sections','base-sections','automation-sections','workflows',
 'workflow-nodes','rls','interfaces','docs','form-fields']

def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2))
    path.chmod(0o600)

class Suite:
    def __init__(self):
        self.client = Client()
        self.catalog = json.loads((OUT/'catalog.json').read_text()) if (OUT/'catalog.json').exists() else {}
        self.native = set(json.loads((OUT/'native.json').read_text())) if (OUT/'native.json').exists() else set()
        self.state = json.loads((OUT/'state.json').read_text()) if (OUT/'state.json').exists() else {}

    def store(self, key, value):
        self.state[key] = value
        save(OUT/'state.json', self.state)

    def call(self, label, name, args=None, read=True, expected_error=False):
        args = args or {}
        p = OUT/(label+'.json')
        intent = OUT/(label+'.intent.json')
        if p.exists():
            old = json.loads(p.read_text())
            return old.get('data') if old.get('status') == 'RETURNED' else None
        if not read:
            if intent.exists():
                print(label, 'UNKNOWN prior write intent; skipped', flush=True)
                return None
            save(intent, {'tool':name,'arguments':args})
        started = time.monotonic()
        try:
            result = self.client.call(name,args,read,indirect=name not in self.native)
            data = decode(result)
            if result.get('isError'):
                message = str(data)
                status = 'DENIED' if any(w in message.lower() for w in ['forbidden','license','upgrade','plan','permission','not available']) else 'REJECTED'
            else:
                status = 'RETURNED'
            rec = {'tool':name,'arguments':args,'status':status,'expected_error':expected_error,
                   'elapsed_seconds':round(time.monotonic()-started,3),'result':result,'data':data}
        except Exception as e:
            rec = {'tool':name,'arguments':args,'status':'UNKNOWN','error':type(e).__name__+': '+str(e),
                   'elapsed_seconds':round(time.monotonic()-started,3)}
        save(p, rec)
        print(label, name, rec['status'], flush=True)
        return rec.get('data') if rec['status']=='RETURNED' else None

    def check(self,label,condition,detail):
        checks=self.state.setdefault('checks',{})
        checks[label]={'passed':bool(condition),'detail':detail}
        save(OUT/'state.json',self.state)
        print('CHECK',label,'PASS' if condition else 'FAIL',flush=True)

    def discover(self):
        res=self.client.rpc('tools/list',{},True)['result']
        tools=res['tools']
        self.native={t['name'] for t in tools}
        self.catalog={t['name']:t for t in tools}
        save(OUT/'native.json',sorted(self.native))
        self.call('001-whoami','whoami')
        for cat in CATEGORIES:
            label='discover-'+cat
            previous=OUT/(label+'.json')
            if previous.exists() and json.loads(previous.read_text()).get('status')=='UNKNOWN':
                label += '-retry1'
            d=self.call(label,'listTools',{'category':cat})
            if isinstance(d,dict):
                for t in d.get('tools',[]):
                    t['category']=cat
                    self.catalog[t['name']]=t
        save(OUT/'catalog.json',self.catalog)
        print('CATALOG',len(self.catalog),'tools',flush=True)

if __name__=='__main__':
    suite=Suite()
    phase=sys.argv[1]
    if phase=='discover':suite.discover()
    elif phase=='job':
        for step in json.loads(Path(sys.argv[2]).read_text()):
            suite.call(step['label'],step['name'],step.get('arguments',{}),step.get('read',True),step.get('expected_error',False))
