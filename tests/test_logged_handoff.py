from copy import deepcopy
import json
import subprocess
import sys
import unittest

from applescript_test_support import app_free_handlers

from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.errors import BridgeError
from things3_everywhere.service import ThingsService
from things3_everywhere.transport import AppleScriptTransport, SCRIPT


class LoggedHandoffTests(unittest.TestCase):
    def setUp(self):
        self.row = ['synthetic-a', 'Synthetic title', 'Synthetic\n雪 🐢', 'open', ['A', 'B'], '2030-04-05']
        self.responses = {
            'inspect_task': {'ok': True, 'kind': 'to do', 'row': deepcopy(self.row)},
            'show_task': {'ok': True, 'kind': 'to do', 'id': 'synthetic-a'},
            'verify_task': {'ok': True, 'kind': 'to do', 'rows': [deepcopy(self.row)]},
        }
        self.operations = []
        def run(args, **kwargs):
            request = json.loads(kwargs['input'])
            self.assertEqual(args, ['/usr/bin/osascript', str(SCRIPT)])
            self.assertEqual(kwargs['env']['THINGS_ALLOW_WRITES'], 'false')
            self.assertEqual(request['id'], 'synthetic-a')
            self.operations.append(request['operation'])
            # only fixed read/reveal operations have synthetic responses.
            response = self.responses[request['operation']]
            return subprocess.CompletedProcess(args, 0, json.dumps(response).encode(), b'')
        self.adapter = ThingsAppleScriptAdapter(transport=AppleScriptTransport(run=run, preflight=lambda: None))
        self.service = ThingsService(self.adapter)

    def prepare(self):
        return self.service.prepare_manual_change('synthetic-a', 'complete')['session_id']

    def test_completion_before_logging_after_logging_and_during_overlap(self):
        # the production AppleScript guard separately tests collection counts.
        for location in ('active', 'logbook', 'overlap'):
            with self.subTest(location=location):
                self.operations.clear()
                self.responses['inspect_task'] = {'ok': True, 'kind': 'to do', 'row': deepcopy(self.row)}
                before = deepcopy(self.responses)
                token = self.prepare()
                self.assertEqual(self.service.reveal_manual_change(token)['outcome'], 'revealed')
                self.assertEqual(self.responses, before)
                completed = deepcopy(self.row)
                completed[3] = 'completed'
                self.responses['verify_task']['rows'] = [completed]
                if location != 'active':
                    self.responses['inspect_task'] = {'ok': False, 'error_number': 7104}
                if location == 'overlap':
                    other = deepcopy(completed)
                    other[4].reverse()
                    self.responses['verify_task']['rows'].append(other)
                state = deepcopy(self.responses)
                result = self.service.verify_manual_change(token)
                self.assertEqual(result['outcome'], 'verified')
                self.assertTrue(result['expected_change_observed'])
                self.assertEqual(result['changed_fields'], ['status'])
                self.assertEqual(result['unexpected_fields'], [])
                self.assertFalse(result['mutated'])
                self.assertEqual(self.responses, state)
                self.assertEqual(self.operations, ['inspect_task', 'inspect_task', 'show_task', 'verify_task'])
                self.assertEqual(self.service.verify_manual_change(token)['reason'], 'SESSION_CONSUMED')

    def test_logbook_scope_does_not_broaden_prepare_or_reveal(self):
        token = self.prepare()
        self.responses['inspect_task'] = {'ok': False, 'error_number': 7104}
        self.assertEqual(self.service.prepare_manual_change('synthetic-a', 'complete')['reason'], 'ITEM_KIND_UNSUPPORTED')
        self.assertEqual(self.service.reveal_manual_change(token)['reason'], 'ITEM_KIND_UNSUPPORTED')
        self.assertNotIn('show_task', self.operations)
        self.assertEqual(len(self.service.handoffs._sessions), 1)

    def test_completion_requires_initial_open_status(self):
        for status in ('completed', 'canceled'):
            self.responses['inspect_task']['row'][3] = status
            result = self.service.prepare_manual_change('synthetic-a', 'complete')
            self.assertEqual(result['reason'], 'INITIAL_STATUS_NOT_OPEN')
            self.assertNotIn('session_id', result)
        self.assertEqual(self.service.handoffs._sessions, {})

    def test_canceled_is_not_completed(self):
        token = self.prepare()
        self.responses['verify_task']['rows'][0][3] = 'canceled'
        result = self.service.verify_manual_change(token)
        self.assertEqual(result['outcome'], 'mismatched')
        self.assertFalse(result['expected_change_observed'])
        self.assertEqual(result['changed_fields'], ['status'])

    def test_conflicting_transition_records_are_inconclusive_and_consumed(self):
        for index, value in ((1, 'PRIVATE_CONFLICT'), (2, 'PRIVATE_CONFLICT'), (3, 'canceled'),
                             (4, ['Other']), (5, None)):
            with self.subTest(field=index):
                token = self.prepare()
                other = deepcopy(self.row)
                other[index] = value
                self.responses['verify_task']['rows'] = [deepcopy(self.row), other]
                result = self.service.verify_manual_change(token)
                self.assertEqual(result['outcome'], 'inconclusive')
                self.assertEqual(result['reason'], 'TASK_LOOKUP_AMBIGUOUS')
                self.assertNotIn('PRIVATE_CONFLICT', json.dumps(result))
                self.assertEqual(self.service.verify_manual_change(token)['reason'], 'SESSION_CONSUMED')

    def test_missing_duplicate_or_unsupported_read_never_verifies(self):
        for number, reason in ((-1728, 'NOT_FOUND'), (7104, 'ITEM_KIND_UNSUPPORTED'),
                               (7106, 'TASK_LOOKUP_AMBIGUOUS')):
            with self.subTest(reason=reason):
                token = self.prepare()
                self.responses['verify_task'] = {'ok': False, 'error_number': number}
                result = self.service.verify_manual_change(token)
                self.assertEqual(result['reason'], reason)
                self.assertIn(result['outcome'], ('unavailable', 'inconclusive'))
                self.assertEqual(self.service.verify_manual_change(token)['reason'], 'SESSION_CONSUMED')

    def test_verification_record_validation_and_exact_identity(self):
        other_id = deepcopy(self.row)
        other_id[0] = 'SYNTHETIC-A'
        for rows in (None, [], [self.row] * 3, [other_id], [self.row, other_id], [['malformed']]):
            self.responses['verify_task']['rows'] = rows
            with self.assertRaises(BridgeError) as caught:
                self.adapter.get_handoff_task('synthetic-a', allow_logbook=True)
            self.assertEqual(caught.exception.code, 'INVALID_RESPONSE')
        for kind in ('project', 'selected to do', 'unknown', None):
            self.responses['verify_task'] = {'ok': True, 'kind': kind, 'rows': [self.row]}
            with self.assertRaises(BridgeError) as caught:
                self.adapter.get_handoff_task('synthetic-a', allow_logbook=True)
            self.assertEqual(caught.exception.code, 'ITEM_KIND_UNSUPPORTED')

    def test_logged_completion_reports_other_changed_fields(self):
        for index, field, value in ((1, 'title', 'PRIVATE_CHANGED'), (2, 'notes', 'PRIVATE_CHANGED'),
                                     (4, 'tags', ['Other']), (5, 'deadline', None)):
            with self.subTest(field=field):
                token = self.prepare()
                changed = deepcopy(self.row)
                changed[3], changed[index] = 'completed', value
                self.responses['verify_task']['rows'] = [changed]
                result = self.service.verify_manual_change(token)
                self.assertEqual(result['outcome'], 'mismatched')
                self.assertTrue(result['expected_change_observed'])
                self.assertEqual(result['unexpected_fields'], [field])
                self.assertNotIn('PRIVATE_CHANGED', json.dumps(result))

    @unittest.skipUnless(sys.platform == 'darwin', 'AppleScript guard test requires macOS')
    def test_applescript_collection_guard_without_things(self):
        helpers = app_free_handlers(SCRIPT.read_text(), 'jsonText', 'requireHandoffMembership')
        cases = [
            ('active ordinary', 1, 0, False, 0),
            ('logged ordinary', 0, 1, False, 0),
            ('transition overlap', 1, 1, False, 0),
            ('project wrapped as selected in active', 1, 0, True, 7104),
            ('project wrapped as selected in Logbook', 0, 1, True, 7104),
            ('wrapper absent from both collections', 0, 0, False, 7104),
            ('duplicate active ID', 2, 0, False, 7106),
            ('duplicate logged ID', 0, 2, False, 7106),
            ('duplicate during transition', 1, 2, False, 7106),
        ]
        probes = ', '.join('{' + f'{active}, {logged}, {str(project).lower()}' + '}'
                           for _, active, logged, project, _ in cases)
        script = helpers + '''
on run
    set outcomes to {}
    repeat with probe in {''' + probes + '''}
        try
            my requireHandoffMembership(item 1 of probe, item 2 of probe, item 3 of probe)
            set end of outcomes to 0
        on error number errorNumber
            set end of outcomes to errorNumber
        end try
    end repeat
    return my jsonText(outcomes)
end run
'''
        result = subprocess.run(['/usr/bin/osascript', '-e', script], capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, 'Synthetic AppleScript collection guard failed')
        outcomes = json.loads(result.stdout)
        self.assertEqual(len(outcomes), len(cases))
        for (label, _, _, _, expected), outcome in zip(cases, outcomes):
            with self.subTest(collections=label):
                self.assertEqual(outcome, expected)
