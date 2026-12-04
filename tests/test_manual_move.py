"""Manual movement using synthetic public-interface observations; no live UI or writes."""
from copy import deepcopy
import json
import subprocess
import sys
import unittest
from unittest.mock import Mock

from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.errors import BridgeError
from things3_everywhere.handoff import Handoffs
from things3_everywhere.safety import WritePolicy
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import TOOL_DEFINITIONS, dispatch
from things3_everywhere.transport import AppleScriptTransport, SCRIPT


DESTINATION = {'kind': 'project', 'id': 'destination-a'}
PARENT = {'project_id': 'source-a', 'area_id': None}
PROJECT = {**DESTINATION, 'name': 'Synthetic destination', 'status': 'open',
           'area_id': 'area-parent', 'tags': ['Project tag'], 'deadline': None}
ROW = ['task-a', 'Synthetic task', 'PRIVATE_FULL_NOTES', 'open', ['One', 'Two'], '2031-01-02']


class MoveTests(unittest.TestCase):
    def setUp(self):
        self.response = {'ok': True, 'kind': 'to do', 'row': deepcopy(ROW),
                         'parent_context': deepcopy(PARENT), 'collection': deepcopy(PROJECT),
                         'destination_matches': 0}
        self.calls = []
        self.hook = None
        self.now = 0

        def run(args, **kwargs):
            self.assertEqual(args, ['/usr/bin/osascript', str(SCRIPT)])
            self.assertEqual(kwargs['env']['THINGS_ALLOW_WRITES'], 'false')
            self.assertEqual(kwargs['timeout'], 20)
            request = json.loads(kwargs['input'])
            self.calls.append(request)
            if self.hook:
                self.hook(request)
            if request['operation'] == 'inspect_move':
                self.assertEqual(request, {'operation': 'inspect_move', 'id': 'task-a',
                                           'destination': DESTINATION})
                response = deepcopy(self.response)
            elif request['operation'] == 'show_task':
                response = {'ok': True, 'kind': 'to do', 'id': 'task-a'}
            else:
                self.fail('Unexpected action: ' + request['operation'])
            return subprocess.CompletedProcess(args, 0, json.dumps(response).encode(), b'PRIVATE_STDERR')

        self.runner = Mock(side_effect=run)
        self.adapter = ThingsAppleScriptAdapter(WritePolicy(False), transport=AppleScriptTransport(
            run=self.runner, preflight=lambda: None))
        self.service = ThingsService(self.adapter, WritePolicy(False))
        self.service.handoffs.clock = lambda: self.now

    def prepare(self, **changes):
        result, error = dispatch(self.service, 'things_prepare_manual_change',
                                 {'id': 'task-a', 'operation': 'move',
                                  'destination': deepcopy(DESTINATION), **changes})
        self.assertFalse(error)
        return result

    def token(self):
        proposal = self.prepare()
        self.assertEqual(proposal['outcome'], 'prepared', proposal)
        return proposal['session_id']

    def moved(self):
        self.response['parent_context'] = {'project_id': 'destination-a', 'area_id': None}
        self.response['destination_matches'] = 1

    def assert_consumed(self, token):
        count = len(self.calls)
        self.assertEqual(self.service.verify_manual_change(token)['reason'], 'SESSION_CONSUMED')
        self.assertEqual(len(self.calls), count)

    def test_project_movement_full_private_snapshot_no_ui_or_mutation(self):
        original = deepcopy(self.response)
        result = self.prepare()
        self.assertEqual(result['current'], PARENT)
        self.assertEqual(result['source_parent'], PARENT)
        self.assertEqual(result['proposed'], {'project_id': 'destination-a', 'area_id': None})
        self.assertEqual(result['destination']['id'], 'destination-a')
        self.assertEqual(result['destination']['kind'], 'project')
        self.assertEqual(result['destination']['membership'], 'application_projects')
        self.assertEqual(result['preserve_fields'], list(Handoffs.FIELDS))
        self.assertEqual(result['expires_in_seconds'], 900)
        self.assertFalse(result['automatic_execution'])
        self.assertFalse(result['mutated'])
        self.assertIn('separate reveal approval', result['instructions'])
        self.assertIn('not atomic', result['limitations'])
        self.assertNotIn('PRIVATE_', json.dumps(result))
        session = self.service.handoffs._sessions[result['session_id']]
        self.assertEqual(session['before']['notes'], ROW[2])
        self.assertEqual(session['movement']['parent'], PARENT)
        self.assertEqual(self.response, original)
        self.assertEqual([c['operation'] for c in self.calls], ['inspect_move', 'inspect_move'])

    def test_unfiled_task(self):
        self.response['parent_context'] = {'project_id': None, 'area_id': None}
        self.assertEqual(self.prepare()['current'], {'project_id': None, 'area_id': None})

    def test_direct_area_task_preserves_source_context(self):
        self.response['parent_context'] = {'project_id': None, 'area_id': 'area-source'}
        self.assertEqual(self.prepare()['source_parent'], self.response['parent_context'])

    def test_already_in_destination_creates_no_session(self):
        self.moved()
        result = self.prepare()
        self.assertEqual(result['outcome'], 'inconclusive')
        self.assertEqual(result['reason'], 'ALREADY_IN_DESTINATION')
        self.assertEqual(result['current'], result['proposed'])
        self.assertNotIn('session_id', result)
        self.assertFalse(result['automatic_execution'])
        self.assertEqual(self.service.handoffs._sessions, {})

    def test_missing_destination(self):
        result, error = dispatch(self.service, 'things_prepare_manual_change', {'id': 'task-a', 'operation': 'move'})
        self.assertTrue(error)
        self.assertEqual(result['error']['code'], 'INVALID_INPUT')
        self.runner.assert_not_called()

    def test_invalid_destination_shapes_kinds_ids_and_null(self):
        for destination in (None, {}, [], 'destination-a', {'kind': 'project'},
                            {'kind': 'area', 'id': 'area-a'}, {'kind': 'builtin', 'id': 'Inbox'},
                            {'kind': 'project', 'id': None}, {'kind': 'project', 'id': ''},
                            {'kind': 'project', 'id': 'bad id'}, {'kind': 'project', 'id': 'things:///show'},
                            {'kind': 'project', 'id': 'x' * 129}, {**DESTINATION, 'title': 'ignored'}):
            with self.subTest(destination=destination):
                result, error = dispatch(self.service, 'things_prepare_manual_change', {
                    'id': 'task-a', 'operation': 'move', 'destination': destination})
                self.assertTrue(error)
                self.assertEqual(result['error']['code'], 'INVALID_INPUT')
                with self.assertRaises(BridgeError):
                    self.service.prepare_manual_change('task-a', 'move', destination=destination)
        self.runner.assert_not_called()

    def test_invalid_task_ids(self):
        for id in (None, '', 1, 'bad id', 'things:///show', 'x' * 129):
            self.assertTrue(dispatch(self.service, 'things_prepare_manual_change', {
                'id': id, 'operation': 'move', 'destination': DESTINATION})[1])
        self.runner.assert_not_called()

    def test_value_including_explicit_null_is_rejected(self):
        for value in (None, '', 'destination-a', {}, False):
            result, error = dispatch(self.service, 'things_prepare_manual_change', {
                'id': 'task-a', 'operation': 'move', 'destination': DESTINATION, 'value': value})
            self.assertTrue(error)
            self.assertEqual(result['error']['code'], 'INVALID_INPUT')
            with self.assertRaises(BridgeError):
                self.service.prepare_manual_change('task-a', 'move', value, destination=DESTINATION)
        self.runner.assert_not_called()

    def test_unknown_arguments_are_rejected(self):
        for extra in ({'execution': 'execute'}, {'script': 'move'}, {'url': 'things:///move'},
                      {'source': PARENT}, {'project_id': 'destination-a'}):
            self.assertTrue(dispatch(self.service, 'things_prepare_manual_change', {
                'id': 'task-a', 'operation': 'move', 'destination': DESTINATION, **extra})[1])
        self.runner.assert_not_called()

    def test_other_operations_reject_destination_in_schema_and_service(self):
        for operation in ('rename', 'replace_notes', 'change_deadline', 'clear_deadline', 'complete', 'cancel'):
            for destination in (DESTINATION, None):
                args = {'id': 'task-a', 'operation': operation, 'destination': destination}
                self.assertTrue(dispatch(self.service, 'things_prepare_manual_change', args)[1])
                with self.assertRaises(BridgeError):
                    self.service.prepare_manual_change('task-a', operation, destination=destination)
        self.runner.assert_not_called()

    def test_service_missing_destination_rejected_before_read(self):
        with self.assertRaises(BridgeError):
            self.service.prepare_manual_change('task-a', 'move')
        self.runner.assert_not_called()

    def test_closed_destination_projects(self):
        for status in ('completed', 'canceled'):
            self.response['collection']['status'] = status
            result = self.prepare()
            self.assertEqual(result['reason'], 'DESTINATION_INELIGIBLE')
            self.assertNotIn('session_id', result)
        self.assertEqual(self.service.handoffs._sessions, {})

    def test_completed_or_canceled_source(self):
        for status in ('completed', 'canceled'):
            self.response['row'][3] = status
            result = self.prepare()
            self.assertEqual(result['reason'], 'INITIAL_STATUS_NOT_OPEN')
            self.assertNotIn('session_id', result)

    def test_missing_destination_or_task_and_wrong_kind_or_ambiguous_identity(self):
        for number, code in ((7115, 'NOT_FOUND'), (7118, 'NOT_FOUND'),
                             (7104, 'ITEM_KIND_UNSUPPORTED'), (7106, 'TASK_LOOKUP_AMBIGUOUS'),
                             (7112, 'IDENTITY_CONFLICT')):
            self.response = {'ok': False, 'error_number': number, 'message': 'PRIVATE_FAILURE'}
            result = self.prepare()
            self.assertEqual(result['reason'], code)
            self.assertNotIn('session_id', result)
            self.assertNotIn('PRIVATE_', json.dumps(result))
        self.assertEqual(self.service.handoffs._sessions, {})

    def test_wrong_destination_typed_identity(self):
        for change in ({'kind': 'area'}, {'kind': 'to do'}, {'id': 'DESTINATION-A'}):
            self.response['collection'] = {**deepcopy(PROJECT), **change}
            result = self.prepare()
            self.assertEqual(result['reason'], 'INVALID_RESPONSE')
            self.assertNotIn('session_id', result)

    def test_wrong_task_identity_or_project_wrapper(self):
        for changes in ({'row': ['TASK-A', *ROW[1:]]}, {'kind': 'project'}):
            original = deepcopy(self.response)
            self.response.update(changes)
            self.assertEqual(self.prepare()['reason'], 'INVALID_RESPONSE')
            self.assertEqual(self.service.handoffs._sessions, {})
            self.response = original

    def test_contradictory_direct_parents_rejected(self):
        self.response['parent_context']['area_id'] = 'area-source'
        self.assertEqual(self.prepare()['reason'], 'INVALID_RESPONSE')

    def test_parent_and_destination_membership_conflict(self):
        for parent, matches in ((PARENT, 1), ({'project_id': 'destination-a', 'area_id': None}, 0),
                                (PARENT, True), (PARENT, 2)):
            self.response.update(parent_context=deepcopy(parent), destination_matches=matches)
            self.assertIn(self.prepare()['reason'], ('IDENTITY_CONFLICT', 'INVALID_RESPONSE'))
            self.assertEqual(self.service.handoffs._sessions, {})

    def test_nonatomic_task_notes_change_rejected_at_preparation(self):
        self.hook = lambda request: self.response['row'].__setitem__(2, str(len(self.calls)))
        result = self.prepare()
        self.assertEqual(result['reason'], 'MOVEMENT_READ_CONFLICT')
        self.assertEqual(result['outcome'], 'inconclusive')
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.service.handoffs._sessions, {})

    def test_nonatomic_parent_change_rejected_at_preparation(self):
        self.hook = lambda request: self.response['parent_context'].__setitem__('project_id', 'source-' + str(len(self.calls)))
        self.assertEqual(self.prepare()['reason'], 'MOVEMENT_READ_CONFLICT')

    def test_nonatomic_destination_change_rejected_at_preparation(self):
        self.hook = lambda request: self.response['collection'].__setitem__('name', 'Name ' + str(len(self.calls)))
        self.assertEqual(self.prepare()['reason'], 'MOVEMENT_READ_CONFLICT')

    def test_reveal_uses_same_identity_once_after_revalidation(self):
        token = self.token()
        self.assertEqual(self.service.reveal_manual_change(token)['outcome'], 'revealed')
        self.assertEqual([c['operation'] for c in self.calls], ['inspect_move'] * 4 + ['show_task'])
        self.assertTrue(all(c['id'] == 'task-a' for c in self.calls))
        count = len(self.calls)
        self.assertEqual(self.service.reveal_manual_change(token)['reason'], 'REVEAL_ALREADY_ATTEMPTED')
        self.assertEqual(len(self.calls), count)

    def test_notes_change_before_reveal_retires(self):
        token = self.token()
        self.response['row'][2] = 'PRIVATE_CHANGED_NOTES'
        result = self.service.reveal_manual_change(token)
        self.assertEqual(result['reason'], 'STATE_CHANGED_BEFORE_REVEAL')
        self.assertEqual(result['changed_fields'], ['notes'])
        self.assertNotIn('PRIVATE_', json.dumps(result))
        self.assertEqual(self.service.verify_manual_change(token)['reason'], 'STATE_CHANGED_BEFORE_REVEAL')
        self.assertNotIn('show_task', [c['operation'] for c in self.calls])

    def test_parent_change_before_reveal_retires(self):
        token = self.token()
        self.response['parent_context']['project_id'] = 'source-other'
        result = self.service.reveal_manual_change(token)
        self.assertEqual(result['changed_fields'], ['parent_context'])
        self.assertEqual(result['reason'], 'STATE_CHANGED_BEFORE_REVEAL')
        self.assertNotIn(token, self.service.handoffs._sessions)

    def test_destination_change_before_reveal_retires(self):
        for field, value in (('name', 'New name'), ('tags', ['New tag']), ('area_id', None),
                             ('deadline', '2031-02-03')):
            self.response['collection'] = deepcopy(PROJECT)
            token = self.token()
            self.response['collection'][field] = value
            result = self.service.reveal_manual_change(token)
            self.assertEqual(result['changed_fields'], ['destination'])
            self.assertEqual(result['reason'], 'STATE_CHANGED_BEFORE_REVEAL')
            self.assertNotIn(token, self.service.handoffs._sessions)

    def test_destination_closes_before_reveal_retires(self):
        token = self.token()
        self.response['collection']['status'] = 'completed'
        self.assertEqual(self.service.reveal_manual_change(token)['reason'], 'DESTINATION_INELIGIBLE')
        self.assertNotIn(token, self.service.handoffs._sessions)
        self.assertNotIn('show_task', [c['operation'] for c in self.calls])

    def test_expired_session_never_reveals_or_reads(self):
        token = self.token()
        self.now = 900
        self.assertEqual(self.service.reveal_manual_change(token)['reason'], 'SESSION_EXPIRED')
        self.assertEqual(self.service.verify_manual_change(token)['reason'], 'SESSION_EXPIRED')
        self.assertEqual(len(self.calls), 2)

    def test_expiration_during_reveal_read_blocks_navigation(self):
        token = self.token()
        self.hook = lambda request: setattr(self, 'now', 901)
        self.assertEqual(self.service.reveal_manual_change(token)['reason'], 'SESSION_EXPIRED')
        self.assertNotIn('show_task', [c['operation'] for c in self.calls])

    def test_reveal_permission_timeout_and_identity_errors_do_not_retry(self):
        original = deepcopy(self.response)
        for number, code in ((-1743, 'PERMISSION_DENIED'), (-1712, 'TIMEOUT'),
                             (7105, 'INVALID_RESPONSE'), (7112, 'IDENTITY_CONFLICT')):
            self.response = deepcopy(original)
            token = self.token()
            self.response = {'ok': False, 'error_number': number}
            count = len(self.calls)
            self.assertEqual(self.service.reveal_manual_change(token)['reason'], code)
            self.assertEqual(len(self.calls), count + 1)
            self.assertNotIn(token, self.service.handoffs._sessions)
            self.assertEqual(self.service.reveal_manual_change(token)['reason'], 'REVEAL_FAILED')

    def test_uncertain_reveal_dispatch_retires_without_retry_or_compensation(self):
        token = self.token()
        def timeout_on_show(request):
            if request['operation'] == 'show_task':
                raise subprocess.TimeoutExpired(['PRIVATE_COMMAND'], 20)
        self.hook = timeout_on_show
        result = self.service.reveal_manual_change(token)
        self.assertEqual(result['reason'], 'TIMEOUT')
        self.assertNotIn('PRIVATE_', json.dumps(result))
        self.assertEqual([c['operation'] for c in self.calls].count('show_task'), 1)
        count = len(self.calls)
        self.assertEqual(self.service.reveal_manual_change(token)['reason'], 'REVEAL_FAILED')
        self.assertEqual(self.service.verify_manual_change(token)['reason'], 'REVEAL_FAILED')
        self.assertEqual(len(self.calls), count)

    def test_correct_move_verifies_same_id_open_parent_and_all_supported_fields(self):
        token = self.token()
        self.moved()
        original = deepcopy(self.response)
        result = self.service.verify_manual_change(token)
        self.assertEqual(result['outcome'], 'verified')
        self.assertEqual(result['overall_verification'], 'verified')
        self.assertTrue(result['placement_verified'])
        self.assertTrue(result['content_fields_preserved'])
        self.assertFalse(result['observed_tags_changed'])
        self.assertEqual(result['observed_tag_difference'], {'added': [], 'removed': []})
        self.assertFalse(result['mutated'])
        self.assertEqual(self.response, original)
        self.assertEqual([c['operation'] for c in self.calls], ['inspect_move'] * 4)
        self.assert_consumed(token)

    def test_wrong_project_is_not_success(self):
        token = self.token()
        self.response['parent_context']['project_id'] = 'wrong-project'
        result = self.service.verify_manual_change(token)
        self.assertEqual(result['reason'], 'PROPOSED_PLACEMENT_NOT_OBSERVED')
        self.assertFalse(result['placement_verified'])
        self.assert_consumed(token)

    def test_disappears_from_old_project_without_destination_is_not_success(self):
        token = self.token()
        self.response['parent_context'] = {'project_id': None, 'area_id': None}
        self.assertFalse(self.service.verify_manual_change(token)['placement_verified'])
        self.assert_consumed(token)

    def test_destination_membership_conflict_consumes(self):
        token = self.token()
        self.moved()
        self.response['destination_matches'] = 0
        result = self.service.verify_manual_change(token)
        self.assertEqual(result['reason'], 'IDENTITY_CONFLICT')
        self.assertIsNone(result['placement_verified'])
        self.assertEqual(result['overall_verification'], 'inconclusive')
        self.assert_consumed(token)

    def test_changed_task_id_never_verifies(self):
        token = self.token()
        self.moved()
        self.response['row'][0] = 'different-task'
        self.assertEqual(self.service.verify_manual_change(token)['reason'], 'INVALID_RESPONSE')
        self.assert_consumed(token)

    def test_completed_or_canceled_post_move_never_verifies(self):
        for status in ('completed', 'canceled'):
            self.setUp()
            token = self.token()
            self.moved()
            self.response['row'][3] = status
            result = self.service.verify_manual_change(token)
            self.assertFalse(result['placement_verified'])
            self.assertEqual(result['outcome'], 'mismatched')
            self.assertIn('status', result['unexpected_fields'])
            self.assert_consumed(token)

    def test_changed_title_notes_or_deadline_blocks_full_verification(self):
        for index, field, value in ((1, 'title', 'PRIVATE_NEW_TITLE'),
                                   (2, 'notes', 'PRIVATE_NEW_NOTES'), (5, 'deadline', None)):
            self.setUp()
            token = self.token()
            self.moved()
            self.response['row'][index] = value
            result = self.service.verify_manual_change(token)
            self.assertTrue(result['placement_verified'])
            self.assertFalse(result['content_fields_preserved'])
            self.assertEqual(result['outcome'], 'mismatched')
            self.assertEqual(result['unexpected_fields'], [field])
            self.assertNotIn('PRIVATE_', json.dumps(result))
            self.assert_consumed(token)

    def test_full_notes_tail_is_preserved_privately(self):
        self.response['row'][2] = '雪' * 19999 + 'A'
        token = self.token()
        self.moved()
        self.response['row'][2] = '雪' * 19999 + 'B'
        result = self.service.verify_manual_change(token)
        self.assertFalse(result['content_fields_preserved'])
        self.assertEqual(result['unexpected_fields'], ['notes'])
        self.assertNotIn('雪', json.dumps(result, ensure_ascii=False))

    def test_unchanged_unordered_observed_tags_pass(self):
        token = self.token()
        self.moved()
        self.response['row'][4].reverse()
        self.assertEqual(self.service.verify_manual_change(token)['outcome'], 'verified')

    def test_changed_observed_tags_are_explicit_and_overall_inconclusive(self):
        token = self.token()
        self.moved()
        self.response['row'][4] = ['Two', 'Possibly inherited']
        result = self.service.verify_manual_change(token)
        self.assertTrue(result['placement_verified'])
        self.assertTrue(result['content_fields_preserved'])
        self.assertTrue(result['observed_tags_changed'])
        self.assertEqual(result['observed_tag_difference'], {'added': ['Possibly inherited'], 'removed': ['One']})
        self.assertEqual(result['overall_verification'], 'inconclusive')
        self.assertEqual(result['outcome'], 'inconclusive')
        self.assertEqual(result['reason'], 'OBSERVED_TAGS_CHANGED')
        self.assert_consumed(token)

    def test_logbook_only_or_deleted_destination_never_verifies(self):
        original = deepcopy(self.response)
        for number in (7104, 7115, 7118, -1743, -1712):
            self.response = deepcopy(original)
            token = self.token()
            self.response = {'ok': False, 'error_number': number, 'message': 'PRIVATE_FAILURE'}
            result = self.service.verify_manual_change(token)
            self.assertIn(result['outcome'], ('unavailable', 'inconclusive'))
            self.assertIsNone(result['placement_verified'])
            self.assertNotIn('PRIVATE_', json.dumps(result))
            self.assert_consumed(token)

    def test_destination_closes_before_verification(self):
        token = self.token()
        self.moved()
        self.response['collection']['status'] = 'canceled'
        result = self.service.verify_manual_change(token)
        self.assertEqual(result['reason'], 'DESTINATION_INELIGIBLE')
        self.assertIsNone(result['placement_verified'])
        self.assert_consumed(token)

    def test_nonatomic_verification_conflict_consumes_without_retry(self):
        token = self.token()
        self.moved()
        self.hook = lambda request: self.response['row'].__setitem__(2, str(len(self.calls)))
        result = self.service.verify_manual_change(token)
        self.assertEqual(result['reason'], 'MOVEMENT_READ_CONFLICT')
        self.assertEqual(result['overall_verification'], 'inconclusive')
        self.assertEqual(len(self.calls), 4)
        self.assert_consumed(token)

    def test_nonatomic_reveal_conflict_retires_without_navigation(self):
        token = self.token()
        self.hook = lambda request: self.response['collection'].__setitem__('name', str(len(self.calls)))
        self.assertEqual(self.service.reveal_manual_change(token)['reason'], 'MOVEMENT_READ_CONFLICT')
        self.assertNotIn(token, self.service.handoffs._sessions)
        self.assertNotIn('show_task', [c['operation'] for c in self.calls])

    def test_expiration_during_verification_sets_expired_tombstone(self):
        token = self.token()
        self.moved()
        self.hook = lambda request: setattr(self, 'now', 901)
        self.assertEqual(self.service.verify_manual_change(token)['reason'], 'SESSION_EXPIRED')
        self.assertEqual(self.service.verify_manual_change(token)['reason'], 'SESSION_EXPIRED')

    def test_capacity_identity_and_bounded_tombstones(self):
        tokens = [self.token() for _ in range(32)]
        body, error = dispatch(self.service, 'things_prepare_manual_change', {
            'id': 'task-a', 'operation': 'move', 'destination': DESTINATION})
        self.assertTrue(error)
        self.assertEqual(body['error']['code'], 'HANDOFF_LIMIT')
        self.assertEqual(len(self.calls), 64)
        other = Handoffs(self.adapter)
        self.assertEqual(other.verify(tokens[0])['reason'], 'SESSION_INSTANCE_MISMATCH')
        self.now = 901
        self.service.handoffs._expire()
        self.assertEqual(self.service.handoffs._sessions, {})
        self.assertEqual(len(self.service.handoffs._tombstones), 32)

    def test_internal_transport_rejects_unknown_arguments_before_dispatch(self):
        for payload in ({'id': 'task-a'}, {'id': 'task-a', 'destination': None},
                        {'id': 'task-a', 'destination': DESTINATION, 'value': None}):
            with self.assertRaises(BridgeError):
                self.adapter.transport.call('inspect_move', payload)
        self.runner.assert_not_called()

    def test_subprocess_timeout_is_sanitized_and_not_retried(self):
        self.runner.side_effect = subprocess.TimeoutExpired(['PRIVATE_COMMAND'], 20)
        result = self.prepare()
        self.assertEqual(result['reason'], 'TIMEOUT')
        self.assertNotIn('PRIVATE_', json.dumps(result))
        self.assertEqual(self.runner.call_count, 1)
        self.assertEqual(self.service.handoffs._sessions, {})

    def test_schema_preserves_tool_count_and_readonly_annotation(self):
        self.assertEqual(len(TOOL_DEFINITIONS), 23)
        manual = next(t for t in TOOL_DEFINITIONS if t['name'] == 'things_prepare_manual_change')
        self.assertTrue(manual['annotations']['readOnlyHint'])
        self.assertNotIn('things_move_task', [t['name'] for t in TOOL_DEFINITIONS])

    @unittest.skipUnless(sys.platform == 'darwin', 'Needs AppleScript and Foundation')
    def test_native_movement_members_enforces_kind_duplicates_and_exact_id(self):
        source = SCRIPT.read_text()
        names = ('requireHandoffKind', 'movementMembers')
        handlers = '\n'.join(source[source.index('on ' + name + '('):source.index('end ' + name) + len('end ' + name)] for name in names)
        handlers = handlers.replace('tell application id "com.culturedcode.ThingsMac"', 'tell me')
        handlers = handlers.replace('set matches to to dos of container whose id is targetID', 'set matches to container')
        handlers = handlers.replace('class of contents of candidate', 'item 1 of contents of candidate')
        handlers = handlers.replace('id of contents of candidate', 'item 2 of contents of candidate')
        probes = '''
repeat with taskClass in {«class tstk», «class tslt»}
    set matched to my movementMembers({{contents of taskClass, "task-a"}}, "task-a")
    if (count of matched) is not 1 then error "ordinary task rejected"
end repeat
set probes to {{{{«class tspt», "task-a"}}, 7104}, {{{«class tstk», "TASK-A"}}, 7105}, {{{«class tstk», "task-a"}, {«class tstk», "task-a"}}, 7106}}
repeat with probe in probes
    set observed to 0
    try
        my movementMembers(item 1 of probe, "task-a")
    on error number n
        set observed to n
    end try
    if observed is not item 2 of probe then error "movement guard failed"
end repeat
if (count of my movementMembers({}, "task-a")) is not 0 then error "empty membership"
return "PASS"
'''
        result = subprocess.run(['/usr/bin/osascript', '-'], input=handlers + probes,
                                text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), 'PASS')

    @unittest.skipUnless(sys.platform == 'darwin', 'Needs AppleScript and Foundation')
    def test_native_observation_source_membership_logbook_collisions_and_content(self):
        source = SCRIPT.read_text()
        handler = source[source.index('on movementObservation('):source.index('end movementObservation') + len('end movementObservation')]
        handler = handler.replace('tell application id "com.culturedcode.ThingsMac"', 'tell me')
        handler = handler.replace('exists area id targetID', 'sourceAreaCollision')
        handler = handler.replace('exists area id destinationID', 'destinationAreaCollision')
        handler = handler.replace('(count of (to dos whose id is destinationID))', 'destinationTaskCount')
        handler = handler.replace('tell list "Logbook"', 'tell me')
        handler = handler.replace('(count of (to dos whose id is targetID))', 'loggedCount')
        stubs = '''
use framework "Foundation"
property sourceAreaCollision : false
property destinationAreaCollision : false
property destinationTaskCount : 0
property loggedCount : 0
property sourceCount : 1
property memberConflict : false
property contentConflict : false
property parentProject : "source-a"
property parentArea : missing value
on handoffTasks(targetID, allowLogbook)
    if allowLogbook then error "movement allowed history"
    return {"ordinary-task"}
end handoffTasks
on checkedBatchRow(t, targetID, includeNotes)
    if not includeNotes then error "notes omitted"
    set noteText to "full private notes"
    if contentConflict and t is not "ordinary-task" then set noteText to "changed notes"
    return {{targetID, "title", noteText, "open", {}, missing value}, 18}
end checkedBatchRow
on taskParent(t)
    set p to current application's NSMutableDictionary's dictionary()
    set projectValue to parentProject
    if memberConflict and t is not "ordinary-task" then set projectValue to "contradiction"
    if projectValue is missing value then set projectValue to current application's NSNull's |null|()
    set areaValue to parentArea
    if areaValue is missing value then set areaValue to current application's NSNull's |null|()
    p's setObject:projectValue forKey:"project_id"
    p's setObject:areaValue forKey:"area_id"
    return p
end taskParent
on scopedContainer(scope)
    return (scope's objectForKey:"id") as text
end scopedContainer
on collectionDetails(request)
    if (request's objectForKey:"include_notes") as boolean then error "project notes accessed"
    return current application's NSDictionary's dictionaryWithDictionary:request
end collectionDetails
on movementMembers(container, targetID)
    if container is "destination-a" then
        if parentProject is "destination-a" then return {"member"}
        return {}
    end if
    if sourceCount is 0 then return {}
    if sourceCount is 2 then return {"member", "member"}
    return {"member"}
end movementMembers
on probe(expectedCode)
    set request to current application's NSMutableDictionary's dictionary()
    set destination to current application's NSMutableDictionary's dictionary()
    destination's setObject:"project" forKey:"kind"
    destination's setObject:"destination-a" forKey:"id"
    request's setObject:destination forKey:"destination"
    request's setObject:"task-a" forKey:"id"
    set response to current application's NSMutableDictionary's dictionary()
    set observed to 0
    try
        my movementObservation(request, response)
    on error number n
        set observed to n
    end try
    if observed is not expectedCode then error "observation guard failed: " & observed
    if observed is 0 then
        if (response's objectForKey:"kind") as text is not "to do" then error "kind missing"
        if (response's objectForKey:"row")'s |count|() as integer is not 6 then error "full snapshot missing"
    end if
end probe
'''
        probes = '''
my probe(0)
set parentProject to "destination-a"
my probe(0)
set parentProject to missing value
set parentArea to "area-a"
my probe(0)
set parentArea to missing value
my probe(0)
set parentProject to "source-a"
set sourceCount to 0
my probe(7112)
set sourceCount to 2
my probe(7112)
set sourceCount to 1
set memberConflict to true
my probe(7112)
set memberConflict to false
set contentConflict to true
my probe(7106)
set contentConflict to false
set loggedCount to 1
my probe(7104)
set loggedCount to 0
set sourceAreaCollision to true
my probe(7104)
set sourceAreaCollision to false
set destinationAreaCollision to true
my probe(7112)
set destinationAreaCollision to false
set destinationTaskCount to 1
my probe(7112)
return "PASS"
'''
        result = subprocess.run(['/usr/bin/osascript', '-'], input=stubs + handler + probes,
                                text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), 'PASS')
