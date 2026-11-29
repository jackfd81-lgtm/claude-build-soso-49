"""Regression contracts for action identity and exact experience provenance."""
import unittest
from build040_runtime.experience_reconciliation import ExperienceReconciler


class ReconciliationIdentityTests(unittest.TestCase):
    def test_same_operation_different_object_never_matches(self):
        step = {'step_no': 1, 'name': 'Remove pump', 'operation': 'remove', 'object_id': 'pump'}
        actions = [{'action_id': 'a1', 'requested_operation': 'remove', 'object_id': 'filter', 'execution_state': 'COMPLETED', 'verification_result': 'VERIFIED'}]
        self.assertIsNone(ExperienceReconciler._match_action(step, actions))

    def test_multiple_same_object_operations_are_ambiguous_without_action_id(self):
        step = {'step_no': 1, 'name': 'Remove pump', 'operation': 'remove', 'object_id': 'pump'}
        actions = [
            {'action_id': 'a1', 'requested_operation': 'remove', 'object_id': 'pump'},
            {'action_id': 'a2', 'requested_operation': 'remove', 'object_id': 'pump'},
        ]
        with self.assertRaisesRegex(ValueError, 'AMBIGUOUS_ACTION_MATCH'):
            ExperienceReconciler._match_action(step, actions)

    def test_explicit_action_id_disambiguates(self):
        step = {'step_no': 1, 'name': 'Remove pump', 'operation': 'remove', 'object_id': 'pump', 'action_id': 'a2'}
        actions = [
            {'action_id': 'a1', 'requested_operation': 'remove', 'object_id': 'pump'},
            {'action_id': 'a2', 'requested_operation': 'remove', 'object_id': 'pump'},
        ]
        self.assertEqual(ExperienceReconciler._match_action(step, actions)['action_id'], 'a2')

    def test_explicit_action_id_with_wrong_object_rejected(self):
        step = {'step_no': 1, 'name': 'Remove pump', 'operation': 'remove', 'object_id': 'pump', 'action_id': 'a2'}
        actions = [{'action_id': 'a2', 'requested_operation': 'remove', 'object_id': 'filter'}]
        self.assertIsNone(ExperienceReconciler._match_action(step, actions))

    def test_duplicate_procedure_steps_do_not_reuse_one_action(self):
        steps = [
            {'step_no': 1, 'name': 'First check', 'operation': 'check', 'object_id': 'pump'},
            {'step_no': 2, 'name': 'Second check', 'operation': 'check', 'object_id': 'pump'},
        ]
        actions = [{'action_id': 'a1', 'requested_operation': 'check', 'object_id': 'pump'}]
        matched = ExperienceReconciler._match_action(steps[0], actions)
        self.assertIsNotNone(matched)
        self.assertIsNone(ExperienceReconciler._match_action(steps[1], actions, used_action_ids={'a1'}))

    def test_experience_reference_is_exact(self):
        ref = {'record_id': 'exp-9', 'family': 'BIG49', 'local_index': 12}
        self.assertEqual(ExperienceReconciler._experience_source_ref(ref), 'BIG49:12:exp-9')


if __name__ == '__main__':
    unittest.main()
