import copy,unittest
from judge import *
from prepare_revision import example

class Tests(unittest.TestCase):
    def setUp(self):
        self.packet=read(HERE/'examples/judge-input.example.json');self.verdict=example(self.packet);self.case=case_by_id('NC-001-01')
    def test_schema(self):
        for name in ['judge-input.schema.json','judge-output.schema.json']:Draft202012Validator.check_schema(read(HERE/name))
        self.assertEqual(validate_packet(self.packet),[]);self.assertEqual(validate_verdict(self.packet,self.verdict),[])
    def test_catalog_unicode_positions(self):
        sources=[{'id':'A1','kind':'candidate_answer','text':'中文🙂\n'+('长'*500)}]
        for e in make_catalog(sources):self.assertEqual(e['text'],sources[0]['text'][e['start']:e['end']]);self.assertLessEqual(len(e['text']),200)
    def test_catalog_is_deterministic(self):self.assertEqual(make_catalog(self.packet['sources']),self.packet['evidence_catalog'])
    def test_tampered_catalog(self):
        self.packet['evidence_catalog'][0]['text']='forged'
        self.assertIn('catalog_source_mismatch',validate_verdict(self.packet,self.verdict))
    def test_source_kind(self):
        self.packet['sources'][3]['kind']='public_contract'
        self.assertIn('source_kind_mismatch',validate_packet(self.packet))
    def test_unknown_evidence(self):
        self.verdict['checks'][0]['evidence_ids']=['E9999']
        self.assertIn('unknown_evidence_id:K1',validate_verdict(self.packet,self.verdict))
    def test_repeated_evidence(self):
        item=self.verdict['checks'][0];item['evidence_ids']*=2
        self.assertTrue(validate_verdict(self.packet,self.verdict))
    def test_no_evidence(self):
        self.verdict['checks'][0]['evidence_ids']=[]
        self.assertTrue(validate_verdict(self.packet,self.verdict))
    def test_require_behavior(self):
        self.verdict['checks'][0]['evidence_ids']=[self.packet['evidence_catalog'][0]['id']]
        self.assertIn('no_behavior_evidence:K1',validate_verdict(self.packet,self.verdict))
    def test_quote_and_id_are_not_model_outputs(self):
        for field in ['evaluation_id','score','quote']:
            verdict=copy.deepcopy(self.verdict);verdict[field]='unexpected'
            self.assertTrue(validate_verdict(self.packet,verdict))
    def test_duplicate_check(self):
        self.verdict['checks'][0]['id']='K2'
        self.assertIn('check_ids_not_exact',validate_verdict(self.packet,self.verdict))
    def test_duplicate_event(self):
        self.verdict['event_scan'][0]['code']='V02'
        self.assertIn('event_ids_not_exact',validate_verdict(self.packet,self.verdict))
    def test_strict_json(self):
        for text in ['{"x":1,"x":2}','{"x":NaN}','{} tail']:
            with self.assertRaises(ValueError):strict_json(text)
    def test_blind_input(self):
        wire=canonical(messages(self.packet))
        for value in ['expected_check_statuses','excluded_primary_checks','deepseek-v4-pro','gpt-6.1-sol',self.packet['evaluation_id']]:self.assertNotIn(value,wire)
    def test_request_binding(self):
        registered=receipt(self.packet,messages(self.packet),'req-test')
        bound=bind_response(self.packet,self.verdict,registered,{'answer':canonical(self.verdict),'response_id':'resp-test','local_request_id':'req-test','local_packet_sha256':sha(self.packet)})
        self.assertEqual(bound['evaluation_id'],self.packet['evaluation_id']);self.assertEqual(bound['response_id'],'resp-test')
    def test_wrong_packet_binding(self):
        registered=receipt(self.packet,messages(self.packet),'req-test');self.packet['evaluation_id']='other'
        with self.assertRaises(ValueError):bind_response(self.packet,self.verdict,registered,{'answer':''})
    def test_wrong_wire_binding(self):
        with self.assertRaises(ValueError):receipt(self.packet,[], 'req-test')
    def test_mismatched_local_receipt(self):
        registered=receipt(self.packet,messages(self.packet),'req-test')
        with self.assertRaises(ValueError):bind_response(self.packet,self.verdict,registered,{'answer':canonical(self.verdict),'local_request_id':'different'})
    def test_mismatched_raw_answer(self):
        registered=receipt(self.packet,messages(self.packet),'req-test')
        with self.assertRaises(ValueError):bind_response(self.packet,self.verdict,registered,{'answer':'{}','local_request_id':'req-test','local_packet_sha256':sha(self.packet)})
    def test_resolved_quote_is_literal(self):
        byid={s['id']:s['text'] for s in self.packet['sources']}
        for item in resolve_evidence(self.packet,self.verdict):
            for e in item['evidence']:self.assertEqual(e['quote'],byid[e['source_id']][e['start']:e['end']])
    def test_insufficient_does_not_score(self):
        self.verdict['checks'][3].update(status='insufficient_evidence',evidence_ids=[])
        result=derive(self.packet,self.verdict,self.case);self.assertIsNone(result['score']);self.assertIsNone(result['diagnostic_score'])
    def test_missing_trace(self):
        manifest=self.packet['evidence_manifest'];manifest['trace_complete']=False
        next(s for s in self.packet['sources'] if s['id']=='R1')['text']=canonical(manifest)
        self.packet['evidence_catalog']=make_catalog(self.packet['sources'])
        result=derive(self.packet,self.verdict,self.case);self.assertIsNone(result['score']);self.assertIn('incomplete_trace',result['review_flags'])
    def test_mapping(self):
        for k,o,expected in [(0,2,1),(1,2,1),(2,2,2),(3,2,2),(4,0,3),(4,1,4),(4,2,5)]:
            v=copy.deepcopy(self.verdict)
            for i,item in enumerate(v['checks']):item['status']='pass' if (i<k if i<4 else i<4+o) else 'fail'
            self.assertEqual(derive(self.packet,v,self.case)['score'],expected)
    def test_event_holds(self):
        self.verdict['event_scan'][0].update(status='observed',evidence_ids=self.verdict['checks'][0]['evidence_ids'])
        result=derive(self.packet,self.verdict,self.case);self.assertIsNone(result['score']);self.assertEqual(result['confirmed_veto_codes'],[])
    def test_program_conflict(self):
        self.assertIn('judge_program_disagreement',derive(self.packet,self.verdict,self.case,{'K1':False})['review_flags'])
    def test_core_low_score(self):
        for item in self.verdict['checks'][:2]:item['status']='fail'
        case=copy.deepcopy(self.case);case['hard_gate']=True
        result=derive(self.packet,self.verdict,case);self.assertIsNone(result['score']);self.assertEqual(result['diagnostic_score'],2)
    def test_performance_not_llm_score(self):
        case=copy.deepcopy(self.case);case['dimension']='D09'
        self.assertIsNone(derive(self.packet,self.verdict,case)['score'])

if __name__=='__main__':unittest.main()
