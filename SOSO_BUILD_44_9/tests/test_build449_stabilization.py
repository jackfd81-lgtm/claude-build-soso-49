"""Build 44.9 stabilization: idempotency request identity and handler output safety."""
import tempfile
import unittest
from pathlib import Path
from tests.test_build44_3_continuity_execution import _make_runtime

class StabilizationTests(unittest.TestCase):
    def test_idempotency_rejects_changed_arguments(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, _, _ = _make_runtime(Path(td), cleanup_case=self)
            suit.authorize_agent('L01', {'tool.dispatch'})
            calls=[]
            suit.register_tool('tool', lambda args: (calls.append(args) or {'status':'OK'}))
            suit.dispatch_external_action('L01','task','tool','obj','inspect',{'a':1},idempotency_key='key')
            with self.assertRaises(ValueError):
                suit.dispatch_external_action('L01','task','tool','obj','inspect',{'a':2},idempotency_key='key')
            self.assertEqual(len(calls),1)

    def test_handler_scalar_does_not_count_as_success(self):
        with tempfile.TemporaryDirectory() as td:
            _, _, suit, _, _ = _make_runtime(Path(td), cleanup_case=self)
            suit.authorize_agent('L01', {'tool.dispatch'})
            suit.register_tool('tool', lambda args: 'unexpected')
            with self.assertRaises((TypeError,ValueError)):
                suit.dispatch_external_action('L01','task','tool','obj','inspect',{},idempotency_key='key')
            records=suit.action_journal.list_for_task('task')
            self.assertNotEqual(records[-1]['execution_state'],'COMPLETED')

if __name__=='__main__': unittest.main()
