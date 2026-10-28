import unittest
from run_pilot import summarize

class ReportingTests(unittest.TestCase):
    def test_invalid_output_stays_in_agreement_denominator(self):
        rows=[{'kind':'calibration','sample_id':'CAL-05','verdict':None,'derived':{'status':'evaluation_error'},'comparison':None}]
        result=summarize(rows)
        self.assertEqual(result['targeted_check_agreement']['total'],1)
        self.assertEqual(result['targeted_check_agreement']['agree'],0)

    def test_invalid_json_structure_does_not_break_reporting(self):
        rows=[{'kind':'calibration','sample_id':'CAL-01','verdict':['invalid'],'derived':{'validation_errors':['schema:/']},'comparison':None}]
        result=summarize(rows)
        self.assertIsNone(result['repeat_same_check_statuses'])
        self.assertEqual(result['schema_and_evidence_valid'],0)

if __name__=='__main__':unittest.main()
