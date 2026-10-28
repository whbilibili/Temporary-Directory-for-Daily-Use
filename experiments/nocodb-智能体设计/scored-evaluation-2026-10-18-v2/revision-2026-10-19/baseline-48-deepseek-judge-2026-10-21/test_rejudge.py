import unittest
import rejudge as r


class RejudgeTests(unittest.TestCase):
    def test_all_48_cached_inputs_match_original_judge_inputs(self):
        ids,cases,inputs=r.b.items()
        self.assertEqual(len(ids),48)
        self.assertEqual({d:sum(c['dimension']==d for c in cases.values()) for d in r.b.old.WEIGHTS},{f'D{i}':8 for i in range(1,7)})
        for cid in ids:
            old=r.b.load(r.ORIGIN/'private/runs'/f'{cid}.json')
            packet=r.b.packet_for(cases[cid],inputs[cid],old['candidate'])
            self.assertEqual(packet,old['judge']['packet'])
            self.assertNotIn('deepseek',r.b.canonical(packet).lower())

    def test_chat_judge_has_no_business_tools(self):
        cfg=r.config()
        from check_models import payload
        body=payload(cfg['models']['judge'],[{'role':'user','content':'只返回JSON'}],[])
        self.assertNotIn('tools',body)
        self.assertNotIn('max_output_tokens',body)
        self.assertNotIn('reasoning',body)
        self.assertEqual(body['thinking'],{'type':'enabled'})

    def test_invalid_protocol_never_becomes_score(self):
        ids,cases,inputs=r.b.items();cid=ids[0]
        candidate=r.b.load(r.ORIGIN/'private/runs'/f'{cid}.json')['candidate']
        packet=r.b.packet_for(cases[cid],inputs[cid],candidate)
        for text in ['{"score":5}', '```json\n{"score":5}\n```', '{"score":NaN}']:
            result=r.validate_response(packet,r.b.judge_messages(packet),{'status':'ok','answer':text},'test',1)
            self.assertEqual(result['status'],'invalid_protocol')
            self.assertFalse(r.retryable(result))

    def test_access_denial_not_retried(self):
        for status in [401,403]:
            self.assertFalse(r.retryable({'status':'collection_error','response':{'status':'http_error','http_status':status}}))
        self.assertTrue(r.retryable({'status':'collection_error','response':{'status':'http_error','http_status':429}}))
        self.assertFalse(r.retryable({'status':'valid','verdict':{'score':1}}))


if __name__=='__main__':unittest.main()
