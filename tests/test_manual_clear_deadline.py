"""Manual deadline removal through the production service and mocked native transport."""
from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from things3_everywhere.errors import BridgeError
from things3_everywhere.handoff import Handoffs
from things3_everywhere.safety import WritePolicy
from things3_everywhere.tools import dispatch
import test_logged_handoff as logged_fixture


class ClearDeadlineTests(unittest.TestCase):
    setUp = logged_fixture.LoggedHandoffTests.setUp

    def prepare(self):
        result, failed = dispatch(self.service, 'things_prepare_manual_change',
                                 {'id': 'synthetic-a', 'operation': 'clear_deadline'})
        self.assertFalse(failed)
        return result

    def test_preparation_snapshot_proposal_and_no_side_effects(self):
        before = deepcopy(self.responses)
        result = self.prepare()
        self.assertEqual(result['outcome'], 'prepared')
        self.assertEqual(result['operation'], 'clear_deadline')
        self.assertEqual(result['id'], 'synthetic-a')
        self.assertEqual(result['current'], {'deadline': '2030-04-05'})
        self.assertEqual(result['proposed'], {'deadline': None})
        self.assertEqual(result['preserve_fields'], ['title', 'notes', 'tags', 'status'])
        self.assertEqual(result['expires_in_seconds'], 900)
        self.assertFalse(result['automatic_execution'])
        self.assertFalse(result['mutated'])
        self.assertIn('Start/When', result['instructions'])
        self.assertNotIn(self.row[2], json.dumps(result))
        snapshot = self.service.handoffs._sessions[result['session_id']]
        self.assertEqual(snapshot['before'], dict(zip(
            ('title', 'notes', 'status', 'tags', 'deadline'), self.row[1:])))
        self.assertEqual(self.responses, before)
        self.assertEqual(self.operations, ['inspect_task'])

    def test_value_null_nonnull_unknown_arguments_and_invalid_id_rejected_before_read(self):
        base = {'id': 'synthetic-a', 'operation': 'clear_deadline'}
        for extra in ({'value': None}, {'value': ''}, {'value': '2030-04-05'},
                      {'value': 1}, {'extra': True}, {'id': 'bad id'}, {'id': ''},
                      {'recurrence': 'none'}, {'start_date': None}):
            with self.subTest(extra=extra):
                result, failed = dispatch(self.service, 'things_prepare_manual_change', {**base, **extra})
                self.assertTrue(failed)
                self.assertEqual(result['error']['code'], 'INVALID_INPUT')
        for value in (None, '', '2030-04-05'):
            with self.assertRaises(BridgeError):
                self.service.prepare_manual_change('synthetic-a', 'clear_deadline', value)
        self.assertEqual(self.operations, [])
        self.assertEqual(self.service.handoffs._sessions, {})

    def test_absent_deadline_is_inconclusive_without_session(self):
        self.responses['inspect_task']['row'][5] = None
        result = self.prepare()
        self.assertEqual(result['outcome'], 'inconclusive')
        self.assertEqual(result['reason'], 'NO_DEADLINE_TO_CLEAR')
        self.assertEqual(result['current'], {'deadline': None})
        self.assertFalse(result['automatic_execution'])
        self.assertFalse(result['mutated'])
        self.assertNotIn('session_id', result)
        self.assertEqual(self.service.handoffs._sessions, {})
        self.assertEqual(self.operations, ['inspect_task'])

    def test_failed_or_unobserved_deadline_is_not_absence(self):
        for response in ({'ok': False, 'error_number': 7120},
                         {'ok': True, 'kind': 'to do', 'row': self.row[:5]},
                         {'ok': True, 'kind': 'to do', 'row': [*self.row[:5], 'invalid']}):
            self.responses['inspect_task'] = response
            result = self.prepare()
            self.assertEqual(result['outcome'], 'unavailable')
            self.assertNotEqual(result['reason'], 'NO_DEADLINE_TO_CLEAR')
            self.assertNotIn('session_id', result)
        self.assertEqual(self.service.handoffs._sessions, {})

    def test_existing_deadline_replacement_validation_unchanged(self):
        for value in (None, '', '2031-02-29'):
            result, failed = dispatch(self.service, 'things_prepare_manual_change',
                {'id': 'synthetic-a', 'operation': 'change_deadline', 'value': value})
            self.assertTrue(failed)
        result = self.service.prepare_manual_change('synthetic-a', 'change_deadline', '2032-02-29')
        self.assertEqual(result['proposed'], {'deadline': '2032-02-29'})

    def test_explicit_reveal_once(self):
        token = self.prepare()['session_id']
        self.assertEqual(self.operations, ['inspect_task'])
        self.assertEqual(self.service.reveal_manual_change(token)['outcome'], 'revealed')
        self.assertEqual(self.service.reveal_manual_change(token)['reason'], 'REVEAL_ALREADY_ATTEMPTED')
        self.assertEqual(self.operations, ['inspect_task', 'inspect_task', 'show_task'])

    def test_conflicts_before_reveal_retire_without_show(self):
        for index, field, value in ((1, 'title', 'PRIVATE_TITLE'), (2, 'notes', 'PRIVATE_NOTES'),
                                    (3, 'status', 'completed'), (4, 'tags', ['PRIVATE_TAG']),
                                    (5, 'deadline', None), (5, 'deadline', '2031-01-01')):
            with self.subTest(field=field, value=value):
                self.responses['inspect_task']['row'] = deepcopy(self.row)
                token = self.prepare()['session_id']
                self.responses['inspect_task']['row'][index] = value
                result = self.service.reveal_manual_change(token)
                self.assertEqual(result['reason'], 'STATE_CHANGED_BEFORE_REVEAL')
                self.assertEqual(result['changed_fields'], [field])
                self.assertNotIn('PRIVATE_', json.dumps(result))
                self.assertEqual(self.service.verify_manual_change(token)['reason'], 'STATE_CHANGED_BEFORE_REVEAL')
        self.assertNotIn('show_task', self.operations)

    def test_wrong_identity_wrapper_duplicate_and_missing_at_prepare_and_reveal(self):
        other = deepcopy(self.row)
        other[0] = 'SYNTHETIC-A'
        for response, reason in (({'ok': True, 'kind': 'to do', 'row': other}, 'INVALID_RESPONSE'),
                ({'ok': True, 'kind': 'project', 'row': self.row}, 'ITEM_KIND_UNSUPPORTED'),
                ({'ok': False, 'error_number': 7104}, 'ITEM_KIND_UNSUPPORTED'),
                ({'ok': False, 'error_number': 7106}, 'TASK_LOOKUP_AMBIGUOUS'),
                ({'ok': False, 'error_number': -1728}, 'NOT_FOUND')):
            with self.subTest(reason=reason):
                self.responses['inspect_task'] = {'ok': True, 'kind': 'to do', 'row': deepcopy(self.row)}
                token = self.prepare()['session_id']
                self.responses['inspect_task'] = response
                result = self.prepare()
                self.assertEqual(result['reason'], reason)
                self.assertNotIn('session_id', result)
                self.assertEqual(self.service.reveal_manual_change(token)['reason'], reason)
                self.assertEqual(self.service.reveal_manual_change(token)['reason'], 'REVEAL_ALREADY_ATTEMPTED')
        self.assertNotIn('show_task', self.operations)

    def test_success_requires_original_present_and_same_id_null_postcondition(self):
        token = self.prepare()['session_id']
        self.responses['verify_task']['rows'][0][5] = None
        result = self.service.verify_manual_change(token)
        self.assertEqual(result['outcome'], 'verified')
        self.assertTrue(result['expected_change_observed'])
        self.assertEqual(result['changed_fields'], ['deadline'])
        self.assertEqual(result['unexpected_fields'], [])
        self.assertEqual(result['compared_fields'], list(Handoffs.FIELDS))
        self.assertFalse(result['mutated'])
        self.assertEqual(self.operations, ['inspect_task', 'verify_task'])
        self.assertEqual(self.service.verify_manual_change(token)['reason'], 'SESSION_CONSUMED')

    def test_unchanged_or_different_deadline_never_verifies(self):
        for value in ('2030-04-05', '2031-01-01'):
            token = self.prepare()['session_id']
            self.responses['verify_task']['rows'][0][5] = value
            result = self.service.verify_manual_change(token)
            self.assertEqual(result['outcome'], 'mismatched')
            self.assertEqual(result['reason'], 'PROPOSED_VALUE_NOT_OBSERVED')
            self.assertFalse(result['expected_change_observed'])
            self.assertEqual(self.service.verify_manual_change(token)['reason'], 'SESSION_CONSUMED')

    def test_unrelated_changes_mismatch_without_leaking_values(self):
        for index, field, value in ((1, 'title', 'PRIVATE_TITLE'), (2, 'notes', 'PRIVATE_NOTES'),
                                    (3, 'status', 'canceled'), (4, 'tags', ['PRIVATE_TAG'])):
            token = self.prepare()['session_id']
            changed = deepcopy(self.row)
            changed[5], changed[index] = None, value
            self.responses['verify_task']['rows'] = [changed]
            result = self.service.verify_manual_change(token)
            self.assertEqual(result['outcome'], 'mismatched')
            self.assertEqual(result['reason'], 'UNEXPECTED_FIELDS_CHANGED')
            self.assertEqual(result['unexpected_fields'], [field])
            self.assertTrue(result['expected_change_observed'])
            self.assertNotIn('PRIVATE_', json.dumps(result))
            self.assertEqual(self.service.verify_manual_change(token)['reason'], 'SESSION_CONSUMED')

    def test_full_notes_comparison_beyond_returned_preview(self):
        self.responses['inspect_task']['row'][2] = '雪' * 19999 + 'A'
        token = self.prepare()['session_id']
        changed = deepcopy(self.responses['inspect_task']['row'])
        changed[2], changed[5] = '雪' * 19999 + 'B', None
        self.responses['verify_task']['rows'] = [changed]
        result = self.service.verify_manual_change(token)
        self.assertEqual(result['unexpected_fields'], ['notes'])
        self.assertNotIn('雪', json.dumps(result, ensure_ascii=False))

    def test_verification_unavailable_ambiguous_wrong_id_consumes_without_corrective_action(self):
        other = deepcopy(self.row)
        other[0], other[5] = 'synthetic-other', None
        for response, reason in (({'ok': False, 'error_number': -1728}, 'NOT_FOUND'),
                ({'ok': False, 'error_number': -1743}, 'PERMISSION_DENIED'),
                ({'ok': False, 'error_number': 7106}, 'TASK_LOOKUP_AMBIGUOUS'),
                ({'ok': True, 'kind': 'to do', 'rows': [other]}, 'INVALID_RESPONSE'),
                ({'ok': True, 'kind': 'to do', 'rows': [self.row, other]}, 'INVALID_RESPONSE'),
                ({'ok': True, 'kind': 'project', 'rows': [self.row]}, 'ITEM_KIND_UNSUPPORTED')):
            token = self.prepare()['session_id']
            self.responses['verify_task'] = response
            result = self.service.verify_manual_change(token)
            self.assertIn(result['outcome'], ('unavailable', 'inconclusive'))
            self.assertEqual(result['reason'], reason)
            self.assertFalse(result['mutated'])
            self.assertEqual(self.service.verify_manual_change(token)['reason'], 'SESSION_CONSUMED')
        self.assertTrue(set(self.operations) <= {'inspect_task', 'verify_task'})
        self.assertEqual(self.service.handoffs._sessions, {})

    def test_expiration_capacity_and_instance_identity_unchanged(self):
        now = [0]
        self.service.handoffs.clock = lambda: now[0]
        token = self.prepare()['session_id']
        other = Handoffs(self.adapter)
        self.assertEqual(other.verify(token)['reason'], 'SESSION_INSTANCE_MISMATCH')
        now[0] = 900
        self.assertEqual(self.service.verify_manual_change(token)['reason'], 'SESSION_EXPIRED')
        self.assertEqual(self.operations, ['inspect_task'])
        for _ in range(32):
            self.prepare()
        with self.assertRaises(BridgeError) as caught:
            self.service.prepare_manual_change('synthetic-a', 'clear_deadline')
        self.assertEqual(caught.exception.code, 'HANDOFF_LIMIT')
        self.assertEqual(len(self.service.handoffs._sessions), 32)

    def test_legacy_adapter_cannot_bypass_deadline_eligibility(self):
        for enabled in (False, True):
            self.adapter.policy = WritePolicy(enabled)
            self.adapter.transport = Mock()
            with self.assertRaises(BridgeError) as caught:
                self.adapter.update_task('synthetic-a', {'deadline': '2031-01-01'}, execution='execute')
            self.assertEqual(caught.exception.code, 'RECURRENCE_UNSAFE' if enabled else 'READ_ONLY')
            self.adapter.transport.call.assert_not_called()
            result, failed = dispatch(self.service, 'things_update_task',
                {'id': 'synthetic-a', 'fields': {'deadline': None}, 'execution': 'execute'})
            self.assertTrue(failed)
            self.assertEqual(result['error']['code'], 'READ_ONLY')
            self.adapter.transport.call.assert_not_called()
