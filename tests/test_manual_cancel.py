"""Manual cancellation through the production handoff and mocked public transport."""
from copy import deepcopy
import json
import unittest
from unittest.mock import Mock

from things3_everywhere.errors import BridgeError
from things3_everywhere.handoff import Handoffs
from things3_everywhere.safety import WritePolicy
from things3_everywhere.tools import TOOL_DEFINITIONS, dispatch
import test_logged_handoff as logged_fixture


class CancelTests(unittest.TestCase):
    setUp = logged_fixture.LoggedHandoffTests.setUp

    def prepare(self):
        result, failed = dispatch(self.service, 'things_prepare_manual_change',
                                 {'id': 'synthetic-a', 'operation': 'cancel'})
        self.assertFalse(failed)
        return result

    def test_open_proposal_full_snapshot_and_no_reveal_or_mutation(self):
        before = deepcopy(self.responses)
        result = self.prepare()
        self.assertEqual(result['outcome'], 'prepared')
        self.assertEqual(result['id'], 'synthetic-a')
        self.assertEqual(result['operation'], 'cancel')
        self.assertEqual(result['current'], {'status': 'open'})
        self.assertEqual(result['proposed'], {'status': 'canceled'})
        self.assertEqual(result['preserve_fields'], ['title', 'notes', 'tags', 'deadline'])
        self.assertFalse(result['automatic_execution'])
        self.assertFalse(result['mutated'])
        self.assertFalse(result['already_matches'])
        self.assertEqual(result['expires_in_seconds'], 900)
        self.assertIn('manually cancel this exact to-do', result['instructions'])
        self.assertIn('approval', result['instructions'])
        self.assertIn('Logbook', result['instructions'])
        self.assertNotIn(self.row[2], json.dumps(result, ensure_ascii=False))
        snapshot = self.service.handoffs._sessions[result['session_id']]
        self.assertEqual(snapshot['before'], dict(zip(
            ('title', 'notes', 'status', 'tags', 'deadline'), self.row[1:])))
        self.assertEqual(snapshot['field'], 'status')
        self.assertEqual(snapshot['value'], 'canceled')
        self.assertEqual(self.responses, before)
        self.assertEqual(self.operations, ['inspect_task'])
        self.assertEqual(len(self.service.handoffs._sessions), 1)

    def test_value_including_null_unknown_arguments_invalid_ids_and_operations_rejected(self):
        base = {'id': 'synthetic-a', 'operation': 'cancel'}
        for extra in ({'value': None}, {'value': ''}, {'value': 'canceled'}, {'value': 1},
                      {'extra': True}, {'allow_logbook': True}, {'recurrence': 'none'},
                      {'id': ''}, {'id': 'bad id'}, {'id': 'x' * 129},
                      {'operation': 'finish'}, {'operation': 'delete'}, {'operation': None}):
            with self.subTest(extra=extra):
                result, failed = dispatch(self.service, 'things_prepare_manual_change', {**base, **extra})
                self.assertTrue(failed)
                self.assertEqual(result['error']['code'], 'INVALID_INPUT')
        for value in (None, '', 'canceled', False):
            with self.assertRaises(BridgeError) as caught:
                self.service.prepare_manual_change('synthetic-a', 'cancel', value)
            self.assertEqual(caught.exception.code, 'INVALID_INPUT')
        self.assertEqual(self.operations, [])
        self.assertEqual(self.service.handoffs._sessions, {})

    def test_already_canceled_noop_without_session_or_new_change_claim(self):
        self.responses['inspect_task']['row'][3] = 'canceled'
        result = self.prepare()
        self.assertEqual(result['outcome'], 'inconclusive')
        self.assertEqual(result['reason'], 'ALREADY_CANCELED')
        self.assertEqual(result['current'], {'status': 'canceled'})
        self.assertEqual(result['proposed'], {'status': 'canceled'})
        self.assertFalse(result['automatic_execution'])
        self.assertFalse(result['mutated'])
        self.assertNotIn('session_id', result)
        self.assertNotIn('expected_change_observed', result)
        self.assertEqual(self.service.handoffs._sessions, {})
        self.assertEqual(self.operations, ['inspect_task'])

    def test_completed_is_ineligible_and_distinct_from_canceled(self):
        self.responses['inspect_task']['row'][3] = 'completed'
        result = self.prepare()
        self.assertEqual(result['outcome'], 'inconclusive')
        self.assertEqual(result['reason'], 'INITIAL_STATUS_NOT_OPEN')
        self.assertNotIn('session_id', result)
        self.assertEqual(self.service.handoffs._sessions, {})
        self.assertEqual(self.operations, ['inspect_task'])

    def test_missing_project_unsupported_duplicate_wrong_id_and_failed_reads_create_no_session(self):
        wrong = deepcopy(self.row)
        wrong[0] = 'SYNTHETIC-A'
        malformed = deepcopy(self.row)
        malformed[3] = 'unknown'
        cases = [({'ok': False, 'error_number': -1728}, 'NOT_FOUND'),
                 ({'ok': True, 'kind': 'project', 'row': self.row}, 'ITEM_KIND_UNSUPPORTED'),
                 ({'ok': True, 'kind': 'heading', 'row': self.row}, 'ITEM_KIND_UNSUPPORTED'),
                 ({'ok': False, 'error_number': 7104}, 'ITEM_KIND_UNSUPPORTED'),
                 ({'ok': False, 'error_number': 7106}, 'TASK_LOOKUP_AMBIGUOUS'),
                 ({'ok': True, 'kind': 'to do', 'row': wrong}, 'INVALID_RESPONSE'),
                 ({'ok': True, 'kind': 'to do', 'row': malformed}, 'INVALID_RESPONSE'),
                 ({'ok': False, 'error_number': -1743}, 'PERMISSION_DENIED'),
                 ({'ok': False, 'error_number': -1712}, 'TIMEOUT')]
        for response, reason in cases:
            with self.subTest(reason=reason):
                self.responses['inspect_task'] = response
                result = self.prepare()
                self.assertIn(result['outcome'], ('unavailable', 'inconclusive'))
                self.assertEqual(result['reason'], reason)
                self.assertFalse(result['mutated'])
                self.assertNotIn('session_id', result)
                self.assertEqual(self.service.handoffs._sessions, {})
        self.assertEqual(set(self.operations), {'inspect_task'})

    def test_exact_canceled_status_verifies_in_active_logbook_and_agreeing_overlap(self):
        for location in ('active', 'logbook', 'overlap'):
            with self.subTest(location=location):
                self.operations.clear()
                self.responses['inspect_task'] = {'ok': True, 'kind': 'to do', 'row': deepcopy(self.row)}
                token = self.prepare()['session_id']
                canceled = deepcopy(self.row)
                canceled[3] = 'canceled'
                self.responses['verify_task']['rows'] = [canceled]
                if location != 'active':
                    self.responses['inspect_task'] = {'ok': False, 'error_number': 7104}
                if location == 'overlap':
                    second = deepcopy(canceled)
                    second[4].reverse()
                    self.responses['verify_task']['rows'].append(second)
                before = deepcopy(self.responses)
                result = self.service.verify_manual_change(token)
                self.assertEqual(result['outcome'], 'verified')
                self.assertTrue(result['expected_change_observed'])
                self.assertEqual(result['changed_fields'], ['status'])
                self.assertEqual(result['unexpected_fields'], [])
                self.assertEqual(result['compared_fields'], list(Handoffs.FIELDS))
                self.assertFalse(result['mutated'])
                self.assertEqual(self.responses, before)
                self.assertEqual(self.operations, ['inspect_task', 'verify_task'])
                self.assertEqual(self.service.verify_manual_change(token)['reason'], 'SESSION_CONSUMED')

    def test_open_or_completed_final_status_does_not_verify_cancellation(self):
        for status in ('open', 'completed'):
            token = self.prepare()['session_id']
            self.responses['verify_task']['rows'][0][3] = status
            result = self.service.verify_manual_change(token)
            self.assertEqual(result['outcome'], 'mismatched')
            self.assertEqual(result['reason'], 'PROPOSED_VALUE_NOT_OBSERVED')
            self.assertFalse(result['expected_change_observed'])
            self.assertEqual(self.service.verify_manual_change(token)['reason'], 'SESSION_CONSUMED')

    def test_missing_unsupported_logbook_unavailable_and_wrong_id_are_not_cancellation(self):
        wrong = deepcopy(self.row)
        wrong[0], wrong[3] = 'synthetic-other', 'canceled'
        cases = [({'ok': False, 'error_number': -1728}, 'NOT_FOUND'),
                 ({'ok': False, 'error_number': 7104}, 'ITEM_KIND_UNSUPPORTED'),
                 ({'ok': False, 'error_number': 7106}, 'TASK_LOOKUP_AMBIGUOUS'),
                 ({'ok': False, 'error_number': -1743}, 'PERMISSION_DENIED'),
                 ({'ok': False, 'error_number': -1712}, 'TIMEOUT'),
                 ({'ok': False, 'error_number': -1708}, 'SCRIPT_FAILED'),
                 ({'ok': True, 'kind': 'to do', 'rows': [wrong]}, 'INVALID_RESPONSE'),
                 ({'ok': True, 'kind': 'to do', 'rows': []}, 'INVALID_RESPONSE'),
                 ({'ok': True, 'kind': 'project', 'rows': [self.row]}, 'ITEM_KIND_UNSUPPORTED')]
        for response, reason in cases:
            with self.subTest(reason=reason):
                token = self.prepare()['session_id']
                self.responses['verify_task'] = response
                result = self.service.verify_manual_change(token)
                self.assertIn(result['outcome'], ('unavailable', 'inconclusive'))
                self.assertEqual(result['reason'], reason)
                self.assertFalse(result['mutated'])
                self.assertNotIn('expected_change_observed', result)
                self.assertEqual(self.service.verify_manual_change(token)['reason'], 'SESSION_CONSUMED')
        self.assertEqual(set(self.operations), {'inspect_task', 'verify_task'})
        self.assertEqual(self.service.handoffs._sessions, {})

    def test_conflicting_active_and_logbook_records_are_inconclusive(self):
        for index, value in ((3, 'open'), (2, 'PRIVATE_NOTES'), (5, None)):
            token = self.prepare()['session_id']
            canceled = deepcopy(self.row)
            canceled[3] = 'canceled'
            conflict = deepcopy(canceled)
            conflict[index] = value
            self.responses['verify_task']['rows'] = [canceled, conflict]
            result = self.service.verify_manual_change(token)
            self.assertEqual(result['outcome'], 'inconclusive')
            self.assertEqual(result['reason'], 'TASK_LOOKUP_AMBIGUOUS')
            self.assertNotIn('PRIVATE_', json.dumps(result))
            self.assertEqual(self.service.verify_manual_change(token)['reason'], 'SESSION_CONSUMED')

    def test_unexpected_title_notes_tags_or_deadline_change_fails_without_leaking(self):
        for index, field, value in ((1, 'title', 'PRIVATE_TITLE'), (2, 'notes', 'PRIVATE_NOTES'),
                                   (4, 'tags', ['PRIVATE_TAG']), (5, 'deadline', None),
                                   (5, 'deadline', '2031-01-01')):
            with self.subTest(field=field, value=value):
                token = self.prepare()['session_id']
                canceled = deepcopy(self.row)
                canceled[3], canceled[index] = 'canceled', value
                self.responses['verify_task']['rows'] = [canceled]
                result = self.service.verify_manual_change(token)
                self.assertEqual(result['outcome'], 'mismatched')
                self.assertEqual(result['reason'], 'UNEXPECTED_FIELDS_CHANGED')
                self.assertEqual(result['unexpected_fields'], [field])
                self.assertTrue(result['expected_change_observed'])
                self.assertNotIn('PRIVATE_', json.dumps(result))
                self.assertEqual(self.service.verify_manual_change(token)['reason'], 'SESSION_CONSUMED')

    def test_full_notes_tail_is_compared_privately(self):
        self.responses['inspect_task']['row'][2] = '雪' * 19999 + 'A'
        token = self.prepare()['session_id']
        canceled = deepcopy(self.responses['inspect_task']['row'])
        canceled[2], canceled[3] = '雪' * 19999 + 'B', 'canceled'
        self.responses['verify_task']['rows'] = [canceled]
        result = self.service.verify_manual_change(token)
        self.assertEqual(result['reason'], 'UNEXPECTED_FIELDS_CHANGED')
        self.assertEqual(result['unexpected_fields'], ['notes'])
        self.assertNotIn('雪', json.dumps(result, ensure_ascii=False))

    def test_missing_deadline_and_unordered_tags_are_preserved(self):
        self.responses['inspect_task']['row'][5] = None
        token = self.prepare()['session_id']
        canceled = deepcopy(self.responses['inspect_task']['row'])
        canceled[3] = 'canceled'
        canceled[4].reverse()
        self.responses['verify_task']['rows'] = [canceled]
        self.assertEqual(self.service.verify_manual_change(token)['outcome'], 'verified')

    def test_stale_snapshot_retires_session_without_show(self):
        for index, field, value in ((1, 'title', 'PRIVATE_TITLE'), (2, 'notes', 'PRIVATE_NOTES'),
                                   (3, 'status', 'canceled'), (4, 'tags', []), (5, 'deadline', None)):
            self.responses['inspect_task']['row'] = deepcopy(self.row)
            token = self.prepare()['session_id']
            self.responses['inspect_task']['row'][index] = value
            result = self.service.reveal_manual_change(token)
            self.assertEqual(result['reason'], 'STATE_CHANGED_BEFORE_REVEAL')
            self.assertEqual(result['changed_fields'], [field])
            self.assertNotIn('PRIVATE_', json.dumps(result))
            self.assertEqual(self.service.verify_manual_change(token)['reason'], 'STATE_CHANGED_BEFORE_REVEAL')
        self.assertEqual(set(self.operations), {'inspect_task'})

    def test_synthetic_approved_reveal_is_once_and_does_not_cancel(self):
        token = self.prepare()['session_id']
        before = deepcopy(self.responses)
        self.assertEqual(self.service.reveal_manual_change(token)['outcome'], 'revealed')
        self.assertEqual(self.service.reveal_manual_change(token)['reason'], 'REVEAL_ALREADY_ATTEMPTED')
        self.assertEqual(self.responses, before)
        self.assertEqual(self.operations, ['inspect_task', 'inspect_task', 'show_task'])
        self.assertEqual(self.service.verify_manual_change(token)['reason'], 'PROPOSED_VALUE_NOT_OBSERVED')

    def test_reveal_permission_or_timeout_does_not_retry_or_cancel(self):
        for number, reason in ((-1743, 'PERMISSION_DENIED'), (-1712, 'TIMEOUT')):
            self.operations.clear()
            token = self.prepare()['session_id']
            self.responses['show_task'] = {'ok': False, 'error_number': number}
            self.assertEqual(self.service.reveal_manual_change(token)['reason'], reason)
            self.assertEqual(self.service.reveal_manual_change(token)['reason'], 'REVEAL_ALREADY_ATTEMPTED')
            self.assertEqual(self.operations.count('show_task'), 1)

    def test_expiry_consumption_instance_and_capacity_are_unchanged(self):
        now = [0]
        self.service.handoffs.clock = lambda: now[0]
        token = self.prepare()['session_id']
        self.assertEqual(Handoffs(self.adapter).verify(token)['reason'], 'SESSION_INSTANCE_MISMATCH')
        now[0] = 900
        self.assertEqual(self.service.verify_manual_change(token)['reason'], 'SESSION_EXPIRED')
        self.assertEqual(self.operations, ['inspect_task'])
        self.assertEqual(self.service.reveal_manual_change(token)['reason'], 'SESSION_EXPIRED')
        for _ in range(32):
            self.prepare()
        with self.assertRaises(BridgeError) as caught:
            self.service.prepare_manual_change('synthetic-a', 'cancel')
        self.assertEqual(caught.exception.code, 'HANDOFF_LIMIT')
        self.assertEqual(len(self.service.handoffs._sessions), 32)

    def test_expiry_during_read_cannot_verify(self):
        now = [0]
        self.service.handoffs.clock = lambda: now[0]
        token = self.prepare()['session_id']
        original = self.adapter.get_handoff_task
        def delayed_read(id, **kwargs):
            now[0] = 900
            return original(id, **kwargs)
        self.adapter.get_handoff_task = delayed_read
        self.responses['verify_task']['rows'][0][3] = 'canceled'
        self.assertEqual(self.service.verify_manual_change(token)['reason'], 'SESSION_EXPIRED')

    def test_arbitrary_adapter_errors_are_sanitized_and_consumed(self):
        for error in (BridgeError('PRIVATE_CODE', 'PRIVATE_MESSAGE'), RuntimeError('PRIVATE_MESSAGE')):
            token = self.prepare()['session_id']
            with unittest.mock.patch.object(self.adapter, 'get_handoff_task', side_effect=error):
                result = self.service.verify_manual_change(token)
            self.assertEqual(result['outcome'], 'unavailable')
            self.assertEqual(result['reason'], 'READ_FAILED')
            self.assertNotIn('PRIVATE_', json.dumps(result))
            self.assertEqual(self.service.verify_manual_change(token)['reason'], 'SESSION_CONSUMED')

    def test_existing_operations_keep_separate_contracts(self):
        cases = [('rename', {'value': 'New'}, {'title': 'New'}),
                 ('replace_notes', {'value': ''}, {'notes': ''}),
                 ('change_deadline', {'value': '2032-02-29'}, {'deadline': '2032-02-29'}),
                 ('clear_deadline', {}, {'deadline': None}), ('complete', {}, {'status': 'completed'})]
        for operation, arguments, proposed in cases:
            result, failed = dispatch(self.service, 'things_prepare_manual_change',
                                     {'id': 'synthetic-a', 'operation': operation, **arguments})
            self.assertFalse(failed)
            self.assertEqual(result['outcome'], 'prepared')
            self.assertEqual(result['proposed'], proposed)
        complete = self.service.prepare_manual_change('synthetic-a', 'complete')
        self.responses['verify_task']['rows'][0][3] = 'canceled'
        self.assertEqual(self.service.verify_manual_change(complete['session_id'])['reason'],
                         'PROPOSED_VALUE_NOT_OBSERVED')
        self.assertEqual(set(self.operations), {'inspect_task', 'verify_task'})

    def test_no_automatic_cancel_tool_status_field_or_dispatch_under_either_policy(self):
        self.assertNotIn('things_cancel_task', {t['name'] for t in TOOL_DEFINITIONS})
        for enabled in (False, True):
            self.adapter.policy = WritePolicy(enabled)
            self.adapter.transport = Mock()
            for fields in ({'status': 'canceled'}, {'canceled': True}, {'cancel': True}):
                result, failed = dispatch(self.service, 'things_update_task',
                                         {'id': 'synthetic-a', 'fields': fields, 'execution': 'execute'})
                self.assertTrue(failed)
                with self.assertRaises(BridgeError):
                    self.adapter.update_task('synthetic-a', fields, execution='execute')
            self.adapter.transport.call.assert_not_called()
