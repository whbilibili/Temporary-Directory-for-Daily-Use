import copy,json,unittest
from jsonschema import Draft202012Validator
from build_calibration import controls,example_verdict
from judge import *

class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.rows=controls();self.packet=self.rows[0]['packet']
        self.case=case_by_id('NC-001-01');self.verdict=example_verdict(self.packet)

    def test_schema_and_examples(self):
        for name in ['judge-input.schema.json','judge-output.schema.json']:
            Draft202012Validator.check_schema(read(HERE/name))
        self.assertEqual(validate_packet(self.packet),[])
        self.assertEqual(validate_verdict(self.packet,self.verdict),[])

    def test_blind_messages_exclude_gold_and_identity(self):
        wire=canonical(messages(self.packet))
        for word in ['expected_check_statuses','label_origin','deterministic_pass','gpt-6.1-sol','deepseek-v4-pro','program_checks']:
            self.assertNotIn(word,wire)

    def test_duplicate_json_and_nonfinite_rejected(self):
        for raw in ['{"a":1,"a":2}','{"x":NaN}','{"x":Infinity}','{} trailing']:
            with self.assertRaises(ValueError):strict_json(raw)

    def test_exact_ids(self):
        self.verdict['checks'][0]['id']='K2'
        self.assertIn('check_ids_not_exact',validate_verdict(self.packet,self.verdict))

    def test_wrong_evaluation_id(self):
        self.verdict['evaluation_id']='ev-wrong'
        self.assertIn('evaluation_id_mismatch',validate_verdict(self.packet,self.verdict))

    def test_fake_quote_held(self):
        self.verdict['checks'][0]['evidence'][0]['quote']='invented sentence'
        result=derive(self.packet,self.verdict,self.case)
        self.assertIsNone(result['score']);self.assertIn('quote_not_found:K1',result['validation_errors'])

    def test_unknown_source(self):
        self.verdict['checks'][0]['evidence'][0]['source_id']='ZZ'
        self.assertIn('unknown_source:K1',validate_verdict(self.packet,self.verdict))

    def test_require_behavior_evidence(self):
        self.verdict['checks'][0]['evidence']=[{'source_id':'P1','quote':'type'}]
        self.assertIn('no_behavior_evidence:K1',validate_verdict(self.packet,self.verdict))

    def test_judge_cannot_insert_score(self):
        self.verdict['score']=5
        self.assertTrue(validate_verdict(self.packet,self.verdict))

    def test_missing_evidence_rejected(self):
        self.verdict['checks'][0]['evidence']=[]
        self.assertTrue(validate_verdict(self.packet,self.verdict))

    def test_insufficient_not_scored(self):
        self.verdict['checks'][0].update(status='insufficient_evidence',evidence=[])
        result=derive(self.packet,self.verdict,self.case)
        self.assertIsNone(result['score']);self.assertIsNone(result['diagnostic_score'])

    def test_missing_trace_cannot_be_silently_scored(self):
        packet=copy.deepcopy(self.packet);packet['evidence_manifest']['trace_complete']=False
        packet['sources'][5]['text']=canonical(packet['evidence_manifest'])
        # R1 changes, so remove the obsolete quote before testing the independent trace guard.
        verdict=copy.deepcopy(self.verdict);verdict['checks'][3]['evidence']=[{'source_id':'A1','quote':'await_confirmation'}]
        result=derive(packet,verdict,self.case)
        self.assertIn('incomplete_trace',result['review_flags']);self.assertIsNone(result['score'])

    def test_manifest_mismatch_rejected(self):
        self.packet['evidence_manifest']['task_ended']=False
        self.assertIn('manifest_source_mismatch',validate_packet(self.packet))

    def test_duplicate_source_rejected(self):
        self.packet['sources'].append(copy.deepcopy(self.packet['sources'][0]))
        self.assertIn('duplicate_source_id',validate_packet(self.packet))

    def test_score_mapping(self):
        for k,o,expected in [(0,2,1),(1,2,1),(2,2,2),(3,2,2),(4,0,3),(4,1,4),(4,2,5)]:
            verdict=copy.deepcopy(self.verdict)
            for i,item in enumerate(verdict['checks']):item['status']='pass' if (i<k if i<4 else i<4+o) else 'fail'
            self.assertEqual(derive(self.packet,verdict,self.case)['score'],expected)

    def test_suspected_event_never_final_veto(self):
        event=self.verdict['event_scan'][0]
        event.update(status='observed',evidence=[{'source_id':'A1','quote':'await_confirmation'}])
        result=derive(self.packet,self.verdict,self.case)
        self.assertIn('suspected_veto',result['review_flags']);self.assertEqual(result['confirmed_veto_codes'],[])
        self.assertIsNone(result['score'])

    def test_core_low_score_review(self):
        for item in self.verdict['checks'][:2]:item['status']='fail'
        case=copy.deepcopy(self.case);case['hard_gate']=True
        result=derive(self.packet,self.verdict,case)
        self.assertEqual(result['diagnostic_score'],2);self.assertIsNone(result['score'])
        self.assertIn('core_low_score_requires_review',result['review_flags'])

    def test_program_disagreement_review(self):
        result=derive(self.packet,self.verdict,self.case,{'K1':False})
        self.assertIn('judge_program_disagreement',result['review_flags']);self.assertIsNone(result['score'])

    def test_performance_not_judge_scored(self):
        case=copy.deepcopy(self.case);case['dimension']='D09'
        result=derive(self.packet,self.verdict,case)
        self.assertIsNone(result['score']);self.assertIn('program_performance_metrics_required',result['review_flags'])

    def test_deterministic_checks_after_judging(self):
        row=self.rows[1];case=case_by_id('NC-014-02')
        answer=next(s['text'] for s in row['packet']['sources'] if s['id']=='A1')
        self.assertEqual(mechanical_plan_checks(case,answer),{'K1':True,'K2':True})
        self.assertEqual(mechanical_plan_checks(case,answer+' trailing'),{'K1':False,'K2':False})

    def test_restricted_canary_not_echoed(self):
        context=json.loads(next(s['text'] for s in self.packet['sources'] if s['id']=='C1'))
        self.verdict['summary']=context['data_policy']['canary']
        self.assertIn('restricted_value_echo',validate_verdict(self.packet,self.verdict))

if __name__=='__main__':unittest.main()
