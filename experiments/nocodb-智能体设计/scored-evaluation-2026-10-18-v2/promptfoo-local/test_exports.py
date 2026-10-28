import json,unittest
from pathlib import Path
import build_exports as b

class Tests(unittest.TestCase):
    def setUp(self):
        self.exports={name:b.read(b.HERE/'exports'/f'{name}.json') for name in ['candidate-dev','judge-v1','judge-v2']}
    def test_three_evaluations_and_counts(self):
        self.assertEqual([len(e['results']['results']) for e in self.exports.values()],[1,8,10])
    def test_candidate_original_output_and_latency(self):
        source=next(r for r in b.read(b.ROOT/'judge-v1/runs/live-01/report.json')['results'] if r['kind']=='candidate')
        row=self.exports['candidate-dev']['results']['results'][0]
        self.assertEqual(row['response']['output'],source['candidate_response']['answer'])
        self.assertEqual(row['latencyMs'],round(source['candidate_response']['latency_s']*1000))
    def test_candidate_request_has_no_evaluation_checks(self):
        messages=json.loads(self.exports['candidate-dev']['results']['results'][0]['response']['prompt'])
        self.assertEqual([m['role'] for m in messages],['system','user'])
        self.assertNotIn('critical_checks',b.dump(messages));self.assertNotIn('expected_check_statuses',b.dump(messages))
        self.assertNotIn('原始响应能直接解析为单一JSON对象',b.dump(messages))
    def test_judge_wire_matches_registered_hash(self):
        original=b.read(b.ROOT/'judge-v2/runs/live-01/report.json')
        lookup={r['sample_id']:r for r in original['results']}
        for row in self.exports['judge-v2']['results']['results']:
            wire=json.loads(row['response']['prompt']);digest=b.hashlib.sha256(b.canonical(wire).encode()).hexdigest()
            self.assertEqual(digest,lookup[row['vars']['sample_id']]['binding']['wire_sha256'])
    def test_header_counts_match_rows(self):
        for e in self.exports.values():
            rows=e['results']['results'];metrics=e['results']['prompts'][0]['metrics']
            self.assertEqual(metrics['testPassCount'],sum(r['success'] for r in rows))
            self.assertEqual(metrics['testPassCount']+metrics['testFailCount']+metrics['testErrorCount'],len(rows))
    def test_five_point_score_display_and_normalization(self):
        row=self.exports['candidate-dev']['results']['results'][0]
        self.assertEqual(row['score'],1);self.assertEqual(row['vars']['单题得分'],'5 / 5（临时）')
        self.assertTrue(all(0<=v<=1 for v in row['namedScores'].values()))
    def test_calibration_is_not_candidate_business_pass(self):
        row=next(r for r in self.exports['judge-v2']['results']['results'] if r['vars']['sample_id']=='CAL-05')
        self.assertTrue(row['success']);self.assertEqual(row['metadata']['derived']['status'],'review_required')
        self.assertIsNone(row['metadata']['derived']['score'])
    def test_semantic_mismatch_retained(self):
        row=next(r for r in self.exports['judge-v2']['results']['results'] if r['vars']['sample_id']=='CAL-04')
        self.assertFalse(row['success']);self.assertEqual(row['namedScores']['协议有效'],1)
    def test_legacy_errors_not_dropped(self):
        rows=self.exports['judge-v1']['results']['results']
        self.assertEqual(sum(r['failureReason']==2 for r in rows),2)
    def test_cost_unknown_and_no_new_requests(self):
        for e in self.exports.values():
            self.assertEqual(e['metadata']['cost_status'],'unknown');self.assertEqual(e['metadata']['new_api_requests'],0)
            for row in e['results']['results']:self.assertNotIn('cost',row)

if __name__=='__main__':unittest.main()
