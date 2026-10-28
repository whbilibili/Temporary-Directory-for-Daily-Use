import json
import tempfile
import threading
import unittest
import urllib.request
import urllib.error
from pathlib import Path
from app.core import Store,Error,STAGES
from app.server import make_server

class HarnessTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.s=Store(self.tmp.name);self.p=self.s.create('测试产品','验证产品流程与版本治理')['id']
    def tearDown(self):self.tmp.cleanup()
    def data(self):return self.s.get(self.p)
    def rev(self):return self.data()['revision']
    def draft(self,sid='discover'):
        stage=STAGES[sid];text='# '+stage['name']+'\n\n'
        for h in stage['headings']:text+='## '+h+'\n\n这段内容用于验证结构和流程，属于测试夹具，不代表真实研究或业务结论。需要人工确认每一个判断的适用范围及证据质量。\n'
        a=self.s.artifact(self.p,sid);self.s.save(self.p,sid,text,a['hash'],self.rev())
    def evidence(self,sid='discover'):
        self.s.add_evidence(self.p,sid,'已提供的测试来源','provided','https://example.com/research','测试来源定位，不声称已抓取或核实',self.rev())
    def test_empty_template_cannot_be_approved(self):
        with self.assertRaises(Error):self.s.approve(self.p,'discover','测试人','测试审阅',self.rev())
        self.assertFalse(self.data()['stages'][0]['approved'])
    def test_approval_binds_hash_and_downstream(self):
        self.draft();self.evidence();self.s.approve(self.p,'discover','测试人','仅为测试审阅',self.rev())
        self.draft('research');self.evidence('research');self.s.approve(self.p,'research','测试人','测试审阅',self.rev())
        self.assertTrue(self.data()['stages'][1]['approved'])
        a=self.s.artifact(self.p,'discover');self.s.save(self.p,'discover',a['content']+'\n上游变化',a['hash'],self.rev())
        self.assertFalse(self.data()['stages'][0]['approved']);self.assertFalse(self.data()['stages'][1]['approved'])
    def test_cannot_skip_predecessor(self):
        self.draft('define');self.evidence('define')
        with self.assertRaises(Error):self.s.approve(self.p,'define','测试人','应拒绝',self.rev())
    def test_stale_revision_and_artifact_rejected(self):
        rev=self.rev();a=self.s.artifact(self.p,'discover');self.draft()
        with self.assertRaises(Error):self.s.save(self.p,'discover','bad',a['hash'],self.rev())
        with self.assertRaises(Error):self.s.add_task(self.p,'discover','旧页面任务','应拒绝',rev)
    def test_task_evidence_and_single_active_task(self):
        for name in ('任务1','任务2'):self.s.add_task(self.p,'discover',name,'产物可检查',self.rev())
        first,second=self.data()['tasks'];self.s.task_state(self.p,first['id'],'doing','',self.rev())
        with self.assertRaises(Error):self.s.task_state(self.p,second['id'],'doing','',self.rev())
        with self.assertRaises(Error):self.s.task_state(self.p,first['id'],'done','伪造证据',self.rev())
        self.draft();self.s.task_state(self.p,first['id'],'done','artifact:discover',self.rev())
        self.assertEqual(self.data()['tasks'][0]['status'],'done')
    def test_persistence_and_context(self):
        self.s.add_task(self.p,'discover','确认问题','有来源和边界',self.rev());s2=Store(self.tmp.name)
        self.assertEqual(len(s2.get(self.p)['tasks']),1);context=s2.context(self.p)
        self.assertIn('pm-discover',context);self.assertIn('确认问题',context)
        self.assertTrue(Path(s2.handoff(self.p)['path']).is_file())
    def test_source_import_is_snapshot(self):
        src=Path(self.tmp.name)/'input.md';src.write_text('用户原始材料')
        self.s.import_document(self.p,'discover',src);ev=self.data()['evidence'][0];src.write_text('原件修改')
        self.assertIn('用户原始材料',(self.s.root/ev['locator']).read_text());self.assertEqual(ev['kind'],'provided')
    def test_all_eight_stages_round_trip(self):
        for stage in STAGES:
            self.draft(stage);self.evidence(stage)
            self.s.approve(self.p,stage,'测试主体','仅验证全流程阶段状态，不代表业务批准',self.rev())
        self.assertEqual(sum(x['approved'] for x in self.data()['stages']),8)
        restarted=Store(self.tmp.name)
        self.assertEqual(sum(x['approved'] for x in restarted.get(self.p)['stages']),8)
    def test_missing_local_source_blocks_review(self):
        self.draft();source=Path(self.tmp.name)/'source.md';source.write_text('测试来源')
        self.s.add_evidence(self.p,'discover','文件来源','provided','source.md','仅测试',self.rev())
        source.unlink()
        with self.assertRaises(Error):self.s.approve(self.p,'discover','测试人','不能批准',self.rev())
    def test_path_and_protocol_restrictions(self):
        with self.assertRaises(Error):self.s.artifact_path('../../etc','discover')
        with self.assertRaises(Error):self.s.add_evidence(self.p,'discover','bad','provided','../secret','拒绝',self.rev())
        with self.assertRaises(Error):self.s.add_evidence(self.p,'discover','bad','provided','javascript:alert(1)','拒绝',self.rev())
    def test_new_source_invalidates_review(self):
        self.draft();self.evidence();self.s.approve(self.p,'discover','测试人','测试审阅',self.rev())
        self.s.add_decision(self.p,'discover','更新范围','用户新决定','用户',self.rev())
        self.assertFalse(self.data()['stages'][0]['approved'])

class APITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.server=make_server(0,cls.tmp.name);cls.origin=f'http://127.0.0.1:{cls.server.server_port}'
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();cls.thread.join();cls.tmp.cleanup()
    def call(self,path,data=None,headers=None):
        r=urllib.request.Request(self.origin+path,data=json.dumps(data).encode() if data is not None else None,headers=headers or {})
        return urllib.request.urlopen(r,timeout=5)
    def test_same_origin_write_and_read(self):
        with self.call('/api/session') as r:token=json.load(r)['token']
        headers={'Origin':self.origin,'X-PM-Token':token,'Content-Type':'application/json'}
        with self.call('/api/projects',{'name':'接口项目','goal':'持久保存'},headers) as r:p=json.load(r)
        with self.call('/api/projects/'+p['id']) as r:self.assertEqual(json.load(r)['name'],'接口项目')
    def test_cross_origin_and_route_denied(self):
        with self.assertRaises(urllib.error.HTTPError) as e:self.call('/api/projects',{'name':'拒绝','goal':'拒绝'},{'Content-Type':'application/json','Origin':'https://evil.example'})
        self.assertEqual(e.exception.code,403)
        with self.assertRaises(urllib.error.HTTPError) as e:self.call('/workspace/workbench.sqlite3')
        self.assertEqual(e.exception.code,404)
if __name__=='__main__':unittest.main()
