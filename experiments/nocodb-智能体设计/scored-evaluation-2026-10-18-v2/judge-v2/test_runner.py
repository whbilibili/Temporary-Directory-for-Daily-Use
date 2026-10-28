import copy,json,unittest
from judge import *
from run_pilot import compare,summarize,sample_plan
from prepare_revision import example

class Tests(unittest.TestCase):
    def setUp(self):self.rows=[json.loads(s) for s in (HERE/'calibration/controls.jsonl').read_text().splitlines()]
    def test_fixed_scenarios_and_labels_unchanged(self):
        old=[json.loads(s) for s in (ROOT/'judge-v1/calibration/controls.jsonl').read_text().splitlines()]
        for previous,current in zip(old,self.rows):
            for field in ['expected_check_statuses','expected_event_statuses']:self.assertEqual(previous[field],current[field])
            self.assertEqual(previous['packet']['sources'],current['packet']['sources']);self.assertEqual(previous['packet']['case'],current['packet']['case'])
    def test_unresolved_label_excluded_but_retained(self):
        row=self.rows[5];v=example(row['packet'])
        result=compare(row,v,True)
        self.assertEqual(result['primary']['total'],2);self.assertEqual(result['original']['total'],3)
        self.assertEqual(row['expected_check_statuses']['O1'],'fail')
    def test_invalid_returns_not_dropped(self):
        row=self.rows[0];result=compare(row,None,False)
        self.assertEqual(result['primary'],{'agree':0,'total':6})
    def test_pending_registration_not_counted(self):
        result=summarize([{'kind':'calibration','sample_id':'CAL-01','stage':'registered'}])
        self.assertEqual(result['calibration_samples'],0)
    def test_repeat_plan(self):
        plan=sample_plan(self.rows)
        self.assertEqual(len(plan),10);self.assertEqual(len({r['packet']['evaluation_id'] for r in plan}),10)
        self.assertEqual(plan[0]['packet']['sources'],plan[7]['packet']['sources'])

if __name__=='__main__':unittest.main()
