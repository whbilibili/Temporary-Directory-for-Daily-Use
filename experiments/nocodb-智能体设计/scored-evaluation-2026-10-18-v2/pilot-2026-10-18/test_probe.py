import json,unittest
from probe_models import consume,redact

class ProbeTests(unittest.TestCase):
    def event(self,event):return ('data: '+json.dumps(event)+'\n').encode()
    def test_chat_collects_final_content_and_usage_without_thoughts(self):
        lines=[self.event({'choices':[{'delta':{'reasoning_content':'PRIVATE_REASONING'}}]}),self.event({'model':'test','choices':[{'delta':{'content':'{"ok":true}'}}]}),self.event({'choices':[{'delta':{},'finish_reason':'stop'}],'usage':{'completion_tokens':12}}),b'data: [DONE]\n']
        r=consume(lines,'chat_completions',0,clock=lambda:1)
        self.assertEqual(r['answer'],'{"ok":true}');self.assertNotIn('PRIVATE_REASONING',json.dumps(r));self.assertEqual(r['usage']['completion_tokens'],12)
    def test_responses_protocol(self):
        lines=[self.event({'type':'response.output_text.delta','delta':'{"ok":true}'}),self.event({'type':'response.completed','response':{'status':'completed','model':'test','usage':{'output_tokens':3}}})]
        r=consume(lines,'responses',0,clock=lambda:1);self.assertEqual(r['answer'],'{"ok":true}')
    def test_incomplete_not_reported_success(self):
        lines=[self.event({'choices':[{'delta':{'content':'{'},'finish_reason':'length'}]}),b'data: [DONE]\n']
        with self.assertRaises(ValueError):consume(lines,'chat_completions',0,clock=lambda:1)
    def test_stream_error_body_not_exposed(self):
        with self.assertRaisesRegex(ValueError,'^provider_stream_error$'):consume([self.event({'error':{'message':'REFLECTED_SECRET'}})],'responses',0,clock=lambda:1)
    def test_redacts_exact_credentials(self):
        self.assertEqual(redact({'answer':'x SYNTHETIC_KEY'},['SYNTHETIC_KEY']),{'answer':'x [REDACTED]'})

if __name__=='__main__':unittest.main()
