import copy,importlib.util,json,unittest
from pathlib import Path
P=Path(__file__).resolve().parent
s=importlib.util.spec_from_file_location('check_models',P/'check_models.py');c=importlib.util.module_from_spec(s);s.loader.exec_module(c)

class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.data=json.loads((P.parent/'eval-models.local.json').read_text())
        for profile in self.data['models'].values():profile['api_key']='';profile['api_key_env']='TEST_MISSING_KEY'
    def test_config_valid_without_claiming_authentication(self):
        result=c.validate(self.data);self.assertTrue(result['format_valid']);self.assertFalse(result['network_tested'])
    def test_direct_key_precedes_environment(self):
        key,source=c.credential({'api_key':'SYNTHETIC_A','api_key_env':'TEST_KEY'},{'TEST_KEY':'SYNTHETIC_B'})
        self.assertEqual((key,source),('SYNTHETIC_A','local_file'))
    def test_empty_key_falls_back_to_env(self):
        self.assertEqual(c.credential({'api_key':'','api_key_env':'TEST_KEY'},{'TEST_KEY':'SYNTHETIC_B'}),('SYNTHETIC_B','environment'))
    def test_secrets_not_in_request_body(self):
        p=self.data['models']['candidate-1'];p['api_key']='SYNTHETIC_NEVER_LOG';body=c.payload(p,[{'role':'user','content':'ping'}])
        self.assertNotIn('SYNTHETIC_NEVER_LOG',json.dumps(body));self.assertNotIn('timeout_s',body);self.assertNotIn('max_steps',body)
    def test_responses_uses_native_parameter_names(self):
        body=c.payload(self.data['models']['judge'],[{'role':'user','content':'ping'}])
        self.assertIn('max_output_tokens',body);self.assertNotIn('max_tokens',body);self.assertEqual(body['reasoning'],{'effort':'medium'})
    def test_judge_cannot_call_tools(self):
        with self.assertRaises(ValueError):c.payload(self.data['models']['judge'],[],tools=[{'name':'delete'}])
    def test_token_parameter_mismatch_rejected(self):
        self.data['models']['judge']['max_tokens']=2048
        with self.assertRaises(ValueError):c.validate(self.data)
    def test_thinking_temperature_not_silently_accepted(self):
        self.data['models']['candidate-1']['temperature']=0
        with self.assertRaises(ValueError):c.validate(self.data)
    def test_does_not_widen_pilot_to_formal_selection(self):
        self.data['run']['purpose']='formal_selection'
        with self.assertRaises(ValueError):c.validate(self.data)
    def test_only_dev_cases(self):
        self.data['run']['case_ids']=['NC-005-01']
        with self.assertRaises(ValueError):c.validate(self.data)
    def test_safe_report_omits_direct_credential(self):
        for p in self.data['models'].values():p['api_key']='SYNTHETIC_NEVER_LOG'
        report=json.dumps(c.validate(self.data));self.assertNotIn('SYNTHETIC_NEVER_LOG',report)

if __name__=='__main__':unittest.main()
