"""Synthetic scheduled creation only; no real URL, socket, or Apple Event dispatch."""
from copy import deepcopy
from dataclasses import replace
from datetime import date
from hashlib import sha256
import json
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from things3_everywhere import validation as v
from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.capabilities import operation_capabilities
from things3_everywhere.errors import BridgeError
from things3_everywhere.model import Task
from things3_everywhere.safety import WritePolicy
from things3_everywhere.scheduled_creation import ExpectedScheduledCreation, StartObservation, assess_scheduled_creation
from things3_everywhere.scheduling import activation_value
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import TOOL_DEFINITIONS, SCHEDULE_PREVIEW_SUFFIX, dispatch
from things3_everywhere.transport import AppleScriptTransport
from things3_everywhere.url_creation import AddAttempt, CallbackAddress, CallbackResult, ProjectURLTransport, prepare_add, parse_callback
from test_project_creation import ReadTransport
from test_service import FakeAdapter

PROJECT = {'kind': 'project', 'id': 'project-one'}
AREA = {'kind': 'area', 'id': 'area-one'}
INBOX = {'kind': 'builtin', 'id': 'Inbox'}
ADDRESS = CallbackAddress(51743, 'a' * 64)
FIELDS = {'title': 'Synthetic 雪 &+?#', 'when': '2032-02-29'}


def normalize_scheduled_definitions(definitions):
    definitions[:] = [tool for tool in definitions if tool['name'] not in {'things_create_tasks', 'things_create_project'}]
    for tool in definitions:
        if tool['name'] == 'things_create_task':
            when = tool['inputSchema']['properties']['fields']['properties'].pop('when')
            # start lists (evening, anytime, someday) were added later; today and dates stay as before.
            assert when['pattern'] in ('^(today|[0-9]{4}-[0-9]{2}-[0-9]{2})$',
                                       '^(today|evening|anytime|someday|[0-9]{4}-[0-9]{2}-[0-9]{2})$')
            assert tool['description'].endswith(SCHEDULE_PREVIEW_SUFFIX)
            tool['description'] = tool['description'][:-len(SCHEDULE_PREVIEW_SUFFIX)]


class ScheduledRequestTests(unittest.TestCase):
    def setUp(self):
        self.guard = patch('socket.socket', side_effect=AssertionError('Unexpected real socket'))
        self.guard.start()
        self.addCleanup(self.guard.stop)

    def test_all_tranche24a_definitions_preserved_except_creation_preview_addition(self):
        definitions = deepcopy(TOOL_DEFINITIONS)
        from contract_fixture import before_manual_clear
        definitions = before_manual_clear(definitions)
        normalize_scheduled_definitions(definitions)
        self.assertEqual(sha256(json.dumps(definitions, sort_keys=True).encode()).hexdigest(),
                         'b2fef9517b1fd93b55baeb31f1e49536e427186e901f41a83e30f6041cf7da18')

    def test_omitted_when_keeps_existing_routes_and_fields(self):
        for destination, backend in ((INBOX, 'applescript'), (PROJECT, 'things_url'), (AREA, 'things_url')):
            self.assertEqual(v.creation_support({'title': 'T'}, destination), (backend, []))
            self.assertEqual(v.creation_fields({'title': 'T'}, destination), {'title': 'T'})

    def test_today_and_valid_calendar_dates(self):
        for when in ('today', '2032-02-29', '0001-01-01', '9999-12-31'):
            self.assertEqual(v.creation_fields({**FIELDS, 'when': when}, INBOX)['when'], when)

    def test_invalid_and_unsupported_scheduling_values_fail_before_reads(self):
        adapter = Mock()
        # evening, anytime and someday became start lists; see test_start_lists.
        for value in (None, False, True, 0, [], {}, '', 'Today', ' today', 'tomorrow', '2031-02-29', '2032-13-01', '0000-01-01', '2032-2-29',
                      '2032-02-29T00:00:00+08:00', 'today@6pm', '2032-02-29@18:00', 'in 3 days'):
            with self.subTest(value=value), self.assertRaises(BridgeError):
                ThingsService(adapter).create_task({**FIELDS, 'when': value})
        self.assertEqual(adapter.mock_calls, [])

    def test_when_and_deadline_are_independent_url_parameters(self):
        fields = {**FIELDS, 'deadline': '2032-03-03', 'notes': 'first\n🐢 &+=#%', 'tags': ['Existing', '雪']}
        prepared = prepare_add(fields, PROJECT, ADDRESS)
        query = parse_qs(urlsplit(prepared.url).query)
        self.assertEqual(query['when'], ['2032-02-29'])
        self.assertEqual(query['deadline'], ['2032-03-03'])
        self.assertEqual(query['title'], [fields['title']])
        self.assertEqual(query['notes'], [fields['notes']])
        self.assertEqual(query['tags'], ['Existing,雪'])
        self.assertEqual(query['x-success'], [ADDRESS.url('success')])
        self.assertNotIn('+', prepared.url)
        self.assertIn('%0A', prepared.url)
        self.assertIn('%F0%9F%90%A2', prepared.url)

    def test_deadline_without_when_does_not_serialize_scheduling(self):
        prepared = prepare_add({'title': 'T', 'deadline': '2032-03-03'}, PROJECT, ADDRESS)
        self.assertNotIn('when', parse_qs(urlsplit(prepared.url).query))
        self.assertEqual(v.creation_support(prepared.fields, PROJECT), ('things_url', []))

    def test_empty_and_omitted_content_remain_distinct_with_schedule(self):
        omitted = parse_qs(urlsplit(prepare_add(FIELDS, PROJECT, ADDRESS).url).query, keep_blank_values=True)
        explicit = parse_qs(urlsplit(prepare_add({**FIELDS, 'notes': '', 'tags': []}, PROJECT, ADDRESS).url).query, keep_blank_values=True)
        self.assertNotIn('notes', omitted)
        self.assertNotIn('tags', omitted)
        self.assertEqual(explicit['notes'], [''])
        self.assertEqual(explicit['tags'], [''])

    def test_omitted_destination_has_no_list_id_and_no_inbox_promise(self):
        prepared = prepare_add({**FIELDS, 'when': 'today'}, None, ADDRESS)
        self.assertFalse(prepared.destination_supplied)
        query = parse_qs(urlsplit(prepared.url).query)
        self.assertNotIn('list-id', query)
        self.assertEqual(query['when'], ['today'])
        # canonical validation accepts the omitted selector but execution still rejects it.
        attempt = AddAttempt(prepared, WritePolicy(True))
        sender = Mock()
        with self.assertRaises(BridgeError):
            attempt.dispatch_once(sender, execution='execute')
        sender.assert_not_called()
        self.assertFalse(attempt.dispatched)

    def test_explicit_project_and_area_list_ids_remain_separate(self):
        for destination in (PROJECT, AREA):
            prepared = prepare_add(FIELDS, destination, ADDRESS)
            query = parse_qs(urlsplit(prepared.url).query)
            self.assertEqual(query['list-id'], [destination['id']])
            self.assertEqual(query['when'], [FIELDS['when']])

    def test_today_is_never_a_destination(self):
        for destination in ({'kind': 'builtin', 'id': 'Today'}, {'kind': 'Today', 'id': 'today'}):
            with self.assertRaises(BridgeError):
                ThingsService(Mock()).create_task(FIELDS, destination=destination)
        with self.assertRaises(BridgeError):
            prepare_add(FIELDS, INBOX, ADDRESS)

    def test_scheduled_url_notes_limit_applies_to_omitted_destination(self):
        v.creation_fields({**FIELDS, 'notes': '雪' * 10000}, INBOX)
        with self.assertRaises(BridgeError) as caught:
            v.creation_fields({**FIELDS, 'notes': '雪' * 10001}, INBOX)
        self.assertEqual(caught.exception.code, 'URL_NOTES_LIMIT')
        v.creation_fields({'title': 'T', 'notes': '雪' * 20000}, INBOX)

    def test_scheduled_preview_strips_when_from_native_eligibility_and_blocks(self):
        reads = ReadTransport()
        adapter = ThingsAppleScriptAdapter(transport=reads)
        for destination in (None, PROJECT, AREA, INBOX):
            result = ThingsService(adapter).create_task(FIELDS, destination=destination)
            self.assertEqual(result['creation_backend'], 'things_url')
            self.assertEqual(result['normalized_request']['destination'], destination)
            self.assertIn('SCHEDULING_UNVERIFIED', result['execution_blockers'])
            self.assertIn('READ_ONLY', result['execution_blockers'])
            self.assertEqual('AREA_FIELDS_UNVERIFIED' in result['execution_blockers'], destination == AREA)
            self.assertEqual('INBOX_WHEN_CONFLICT' in result['execution_blockers'], destination == INBOX)
            self.assertFalse(result['mutated'])
            self.assertNotIn('when', reads.calls[-1][1]['fields'])
        self.assertTrue(all(op == 'prepare_creation' for op, _ in reads.calls))
        self.assertIsNone(adapter.url_transport)

    def test_all_scheduled_execute_entry_points_fail_without_dispatch(self):
        for destination in (None, INBOX, PROJECT, AREA):
            for enabled in (False, True):
                policy = WritePolicy(enabled)
                reads, url = Mock(), Mock()
                adapter = ThingsAppleScriptAdapter(policy, transport=reads, url_transport=url)
                service = ThingsService(adapter, policy)
                runner, receiver = Mock(), Mock()
                transport = ProjectURLTransport(policy, validate_destination=Mock(), run=runner, receiver_factory=receiver)
                for execute in (
                    lambda: service.create_task(FIELDS, 'execute', destination),
                    lambda: adapter.create_task(FIELDS, execution='execute', destination=destination),
                    lambda: transport.create_task(FIELDS, destination, execution='execute'),
                    lambda: AppleScriptTransport(policy, run=runner, preflight=Mock()).call('create',
                        {'fields': FIELDS, 'destination': destination, 'execution': 'execute'})):
                    with self.assertRaises(BridgeError) as caught:
                        execute()
                    self.assertEqual(caught.exception.code, 'UNSUPPORTED_CREATION_COMBINATION' if enabled else 'READ_ONLY')
                self.assertEqual(reads.mock_calls, [])
                self.assertEqual(url.mock_calls, [])
                runner.assert_not_called()
                receiver.assert_not_called()

    def test_existing_task_scheduling_takes_a_date_or_start_list(self):
        with self.assertRaises(BridgeError) as caught:
            v.fields({'when': 'today'})
        self.assertEqual(caught.exception.code, 'UNSUPPORTED_FIELD')
        for value in ('today', 'anytime', 'someday', '2030-01-01'):
            self.assertEqual(v.update_fields({'when': value}), {'when': value})
        adapter = Mock()
        result, failed = dispatch(ThingsService(adapter), 'things_update_task', {'id': 'synthetic-task', 'fields': {'when': 'evening'}})
        self.assertTrue(failed)
        self.assertEqual(result['error']['code'], 'UNSUPPORTED_FIELD')
        adapter.get_task.assert_not_called()

    def test_capabilities_describe_preview_without_granting_execution(self):
        for enabled in (False, True):
            ops = operation_capabilities(WritePolicy(enabled))['operations']
            descriptor = ops['create.scheduled']
            self.assertEqual(len(ops), 74)
            self.assertEqual(descriptor['implementation'], 'preview_only')
            self.assertIn('SCHEDULING_UNVERIFIED', descriptor['execution_blockers'])
            self.assertFalse(descriptor['constraints']['live_execution'])
            self.assertEqual(ops['existing.schedule']['implementation'], 'supported')

    def test_registered_style_dispatch_accepts_scheduled_preview(self):
        service = ThingsService(FakeAdapter(enabled=False))
        result, failed = dispatch(service, 'things_create_task', {'fields': {**FIELDS, 'when': '2032-02-29'}})
        self.assertFalse(failed)
        self.assertEqual(result['destination'], {'kind': 'unfiled', 'id': None})
        self.assertEqual(result['normalized_request']['fields']['when'], '2032-02-29')
        self.assertNotIn('when', result['default_properties'])

    def test_synthetic_mcp_checker_has_no_live_mode_and_returns_counts_only(self):
        result = subprocess.run([sys.executable, 'scripts/check_scheduled_creation.py', '--fake'],
                                text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['status'], 'PASS')
        self.assertEqual((report['tools'], report['operations']), (34, 74))
        self.assertEqual(report['preview_cases'], 2)
        self.assertFalse(report['scheduled_execution'])
        self.assertEqual(result.stderr, '')


class ScheduledVerificationTests(unittest.TestCase):
    def setUp(self):
        self.expected = ExpectedScheduledCreation.from_request(FIELDS, PROJECT, local_day=date(2032, 2, 28))
        self.callback = parse_callback(ADDRESS.path('success') + '?x-things-id=created-one', ADDRESS)
        self.task = Task('created-one', FIELDS['title'], '', [], None, 'open')
        self.placement = {'project_id': PROJECT['id'], 'area_id': None, 'inbox': False,
                          'inbox_matches': 0, 'project_matches': 1}
        self.start = StartObservation('created-one', 'On Date', '2032-02-29', False, None)

    def assess(self, **kwargs):
        return assess_scheduled_creation(self.expected, self.callback, **{
            'task': self.task, 'kind': 'to do', 'placement': self.placement,
            'observed_local_day': '2032-02-28', **kwargs})

    def test_callback_success_only_acknowledges_creation(self):
        self.assertEqual(self.callback.outcome, 'acknowledged_unverified')
        result = assess_scheduled_creation(self.expected, self.callback)
        self.assertEqual(result['outcome'], 'accepted_unverified')
        self.assertTrue(all(v == 'unknown' for v in result['dimensions'].values()))

    def test_exact_content_and_destination_leave_start_unknown(self):
        result = self.assess()
        self.assertEqual(result['outcome'], 'accepted_unverified')
        self.assertEqual(result['dimensions']['contents'], 'verified')
        self.assertEqual(result['dimensions']['organizational_destination'], 'verified')
        self.assertEqual(result['dimensions']['requested_start'], 'unknown')
        self.assertFalse(result['retry_safe'])

    def test_activation_and_membership_do_not_replace_start(self):
        result = self.assess(activation=activation_value('2032-02-29T00:00:00+08:00'), today=False, upcoming=True)
        self.assertEqual(result['dimensions']['requested_start'], 'unknown')
        self.assertEqual(result['outcome'], 'accepted_unverified')

    def test_missing_activation_distinct_from_unrequested(self):
        self.assertEqual(self.assess()['activation_observation'], {'activation_date_state': 'not_requested'})
        result = self.assess(activation=activation_value(None))
        self.assertEqual(result['activation_observation']['activation_date_state'], 'missing')
        self.assertEqual(result['dimensions']['requested_start'], 'unknown')

    def test_correct_destination_incorrect_schedule(self):
        result = self.assess(start=replace(self.start, start_date='2032-03-01'))
        self.assertEqual(result['dimensions']['organizational_destination'], 'verified')
        self.assertEqual(result['dimensions']['requested_start'], 'mismatch')
        self.assertEqual(result['outcome'], 'accepted_unverified')

    def test_correct_schedule_incorrect_destination(self):
        result = self.assess(start=self.start, placement={**self.placement, 'project_id': 'other-project'})
        self.assertEqual(result['dimensions']['requested_start'], 'verified')
        self.assertEqual(result['dimensions']['organizational_destination'], 'mismatch')
        self.assertEqual(result['outcome'], 'accepted_unverified')

    def test_full_synthetic_verification_requires_all_five_dimensions(self):
        result = self.assess(start=self.start, today=False, upcoming=True, activation=activation_value(None))
        self.assertEqual(result['outcome'], 'verified')
        self.assertEqual(set(result['dimensions'].values()), {'verified'})
        # This synthetic input seam has no production Start reader and cannot enable execution.
        self.assertFalse(operation_capabilities(WritePolicy(True))['operations']['create.scheduled']['constraints']['live_execution'])

    def test_deadline_never_proves_start(self):
        fields = {**FIELDS, 'deadline': FIELDS['when']}
        self.expected = ExpectedScheduledCreation.from_request(fields, PROJECT, local_day=date(2032, 2, 28))
        result = self.assess(task=replace(self.task, deadline=FIELDS['when']))
        self.assertEqual(result['dimensions']['deadline'], 'verified')
        self.assertEqual(result['dimensions']['requested_start'], 'unknown')

    def test_content_and_deadline_failures_are_independent(self):
        result = self.assess(task=replace(self.task, title='Changed', deadline='2032-03-01'), start=self.start)
        self.assertEqual(result['dimensions']['contents'], 'mismatch')
        self.assertEqual(result['dimensions']['deadline'], 'mismatch')
        self.assertEqual(result['dimensions']['requested_start'], 'verified')
        self.assertEqual(result['outcome'], 'accepted_unverified')

    def test_wrong_callback_identity_and_kind_never_verify(self):
        for task, kind in ((replace(self.task, id='other-task'), 'to do'), (self.task, 'project')):
            result = self.assess(task=task, kind=kind, start=self.start)
            self.assertEqual(result['dimensions']['creation_identity'], 'mismatch')
            self.assertEqual(result['outcome'], 'accepted_unverified')
        result = self.assess(start=replace(self.start, id='other-task'))
        self.assertEqual(result['dimensions']['requested_start'], 'mismatch')

    def test_conflicting_public_observations_remain_uncertain(self):
        for changes, conflict in (({'observed_local_day': '2032-02-29', 'today': False}, 'today'), ({'upcoming': False}, 'upcoming'),
                                  ({'activation': activation_value('2032-03-01T00:00:00+08:00')}, 'activation_date')):
            result = self.assess(start=self.start, **changes)
            self.assertEqual(result['dimensions']['requested_start'], 'unknown')
            self.assertIn(conflict, result['conflicting_observations'])
            self.assertEqual(result['outcome'], 'accepted_unverified')

    def test_today_resolution_requires_fixed_local_day_and_detects_rollover(self):
        self.expected = ExpectedScheduledCreation.from_request({**FIELDS, 'when': 'today'}, PROJECT,
                                                               local_day=date(2032, 2, 29))
        result = self.assess(start=self.start, observed_local_day='2032-02-29', today=True, upcoming=False)
        self.assertEqual(result['outcome'], 'verified')
        self.assertEqual(self.assess(start=self.start, observed_local_day='2032-03-01')['dimensions']['requested_start'], 'unknown')
        with self.assertRaises(BridgeError):
            ExpectedScheduledCreation.from_request(FIELDS, PROJECT, local_day='2032-02-29')

    def test_evening_reminder_and_anytime_are_not_requested_date_only_schedule(self):
        for start in (replace(self.start, evening=True), replace(self.start, reminder_date='2032-02-29T18:00:00+08:00'),
                      StartObservation('created-one', 'Anytime', None, False, None)):
            self.assertEqual(self.assess(start=start)['dimensions']['requested_start'], 'mismatch')

    def test_callback_loss_and_malformed_success_preserve_uncertainty(self):
        for callback in (None, CallbackResult('unknown', 'timeout'), CallbackResult('unknown', 'dispatch_uncertain'),
                         CallbackResult('unknown', 'malformed_callback')):
            result = assess_scheduled_creation(self.expected, callback, task=self.task, kind='to do', start=self.start)
            self.assertEqual(result['outcome'], 'unknown')
            self.assertFalse(result['retry_safe'])

    def test_malformed_acknowledgment_is_accepted_but_identity_unverified(self):
        result = assess_scheduled_creation(self.expected, CallbackResult('acknowledged_unverified', 'malformed_success'))
        self.assertEqual(result['outcome'], 'accepted_unverified')
        self.assertEqual(result['dimensions']['creation_identity'], 'unknown')

    def test_unfetched_notes_and_unavailable_placement_remain_unknown(self):
        result = self.assess(task=replace(self.task, notes=None), placement={})
        self.assertEqual(result['dimensions']['contents'], 'unknown')
        self.assertEqual(result['dimensions']['organizational_destination'], 'unknown')

    def test_extra_view_membership_does_not_disprove_start(self):
        # A deadline or recurrence can also explain Today; presence is not an exclusive Start test.
        result = self.assess(start=self.start, today=True, upcoming=True)
        self.assertEqual(result['dimensions']['requested_start'], 'verified')

    def test_duplicate_callback_cannot_replace_the_first_id(self):
        # Existing executable project path with synthetic sender exercises the shared receiver.
        attempt = AddAttempt(prepare_add({'title': 'T'}, PROJECT, ADDRESS), WritePolicy(True))
        sender = Mock()
        attempt.dispatch_once(sender, execution='execute')
        self.assertEqual(attempt.receive(ADDRESS.path('success') + '?x-things-id=created-one', ADDRESS.authority), 200)
        self.assertEqual(attempt.receive(ADDRESS.path('success') + '?x-things-id=other-task', ADDRESS.authority), 409)
        self.assertEqual(attempt.result.task_id, 'created-one')
        with self.assertRaises(BridgeError):
            attempt.dispatch_once(sender, execution='execute')
        sender.assert_called_once()

    def test_unfiled_organization_checks_parents_without_inbox_assertion(self):
        self.expected = ExpectedScheduledCreation.from_request(FIELDS, local_day=date(2032, 2, 28))
        self.assertEqual(self.assess(start=self.start, placement={'project_id': None, 'area_id': None})['outcome'], 'verified')
        result = self.assess(start=self.start, placement={'project_id': 'unexpected', 'area_id': None})
        self.assertEqual(result['dimensions']['organizational_destination'], 'mismatch')

    def test_verification_summary_keeps_recovery_identity_private(self):
        encoded = json.dumps(self.assess())
        for private in ('created-one', FIELDS['title'], PROJECT['id'], ADDRESS.nonce):
            self.assertNotIn(private, encoded)
