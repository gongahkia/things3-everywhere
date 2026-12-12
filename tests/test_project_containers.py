"""Project container creation is synthetic only: real sockets/processes are forbidden."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from threading import Event, Thread
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from applescript_test_support import app_free_handlers, requires_macos_applescript, requires_things_dictionary

from things3_everywhere import project_creation as pc
from things3_everywhere.capabilities import operation_capabilities
from things3_everywhere.errors import BridgeError
from things3_everywhere.safety import WritePolicy
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import TOOL_DEFINITIONS, dispatch
from things3_everywhere.transport import AppleScriptTransport, SCRIPT
from things3_everywhere.url_creation import CallbackAddress, AddAttempt, prepare_add
from project_container_fixture import ProjectFixture

FIELDS = {'title': 'Synthetic project'}
ADDRESS = CallbackAddress(54321, 'a' * 64)


class ProjectContainerTests(unittest.TestCase):
    def setUp(self):
        self.fixture = ProjectFixture()
        self.service = ThingsService(self.fixture.adapter, self.fixture.policy)
        for target in ('socket.socket', 'subprocess.run'):
            guard = patch(target, side_effect=AssertionError('Real I/O forbidden in synthetic creation tests'))
            guard.start(); self.addCleanup(guard.stop)

    def error(self, code, action):
        with self.assertRaises(BridgeError) as caught:
            action()
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def create(self, fields=None, **kwargs):
        return self.service.create_project(FIELDS if fields is None else fields, **kwargs)

    def execute(self):
        return self.create(execution='execute')

    def no_dispatch(self):
        self.assertEqual(self.fixture.url.sends, [])
        self.assertEqual(self.fixture.url.binds, [])

    def mismatch(self, change):
        self.fixture.after_dispatch = change
        error = self.error('WRITE_UNVERIFIED', self.execute)
        self.assertEqual(error.outcome, 'accepted_unverified')
        self.assertEqual(error.affected_id, 'created-one')
        self.assertEqual(len(self.fixture.url.sends), 1)
        self.assertTrue(all(s.closed for s in self.fixture.url.servers))
        return error

    def test_title_only_default_preview(self):
        result = self.create()
        self.assertEqual(result['outcome'], 'preview')
        self.assertFalse(result['mutated'])
        self.assertEqual(result['normalized_request'], {'fields': FIELDS})
        self.assertEqual(result['creation_backend'], 'things_url_add_project')
        self.assertEqual(result['expected_properties'], {'title': FIELDS['title'], 'notes': '', 'tags': [],
            'deadline': None, 'status': 'open', 'area_id': None, 'child_count': 0})
        self.no_dispatch()

    def test_preview_optional_fields_preserved(self):
        fields = {**FIELDS, 'notes': 'Exact\n雪 &+?#', 'tags': ['Existing', '雪'], 'deadline': '2032-02-29'}
        result = self.create(fields)
        self.assertEqual(result['normalized_request']['fields'], fields)
        self.assertEqual(result['execution_blockers'], [])
        self.assertTrue(result['supported_for_execution'])
        self.no_dispatch()

    def test_explicit_empty_notes_is_preserved_and_verified(self):
        self.assertEqual(self.create({**FIELDS, 'notes': ''})['normalized_request']['fields']['notes'], '')
        result = self.create({**FIELDS, 'notes': ''}, execution='execute')
        self.assertEqual(result['outcome'], 'verified')
        self.assertEqual(result['project']['notes'], '')
        self.assertEqual(len(self.fixture.url.sends), 1)

    def test_optional_fields_execute_including_empty(self):
        for addition in ({'notes': ''}, {'tags': []}, {'deadline': '2032-02-29'}):
            self.assertEqual(self.create({**FIELDS, **addition}, execution='execute')['outcome'], 'verified')
        self.assertEqual(len(self.fixture.url.sends), 3)

    def test_missing_or_blank_title_rejected(self):
        for fields in ({}, {'notes': ''}, {'title': ''}, {'title': '  '}, {'title': None}):
            self.error('INVALID_INPUT', lambda: self.create(fields))
        self.no_dispatch()

    def test_title_bounds_and_unicode(self):
        self.create({'title': '雪' * 500})
        self.error('INVALID_INPUT', lambda: self.create({'title': 'x' * 501}))
        self.no_dispatch()

    def test_notes_limit(self):
        self.create({**FIELDS, 'notes': 'x' * 10000})
        self.error('URL_NOTES_LIMIT', lambda: self.create({**FIELDS, 'notes': 'x' * 10001}))
        self.no_dispatch()

    def test_serialized_request_budget_precedes_reads(self):
        self.error('PROJECT_LIMIT', lambda: self.create({**FIELDS, 'notes': '🐢' * 10000}))
        self.assertEqual(self.fixture.calls, [])
        self.no_dispatch()

    def test_invalid_dates(self):
        for value in ('2031-02-29', 'tomorrow', '2032-02-29@18:00', '', None):
            with self.assertRaises(BridgeError): self.create({**FIELDS, 'deadline': value})
        self.no_dispatch()

    def test_invalid_duplicate_tags(self):
        for tags in (['Existing', 'Existing'], [' Missing '], ['a,b'], ['a\nb'], [None], ['x'] * 26):
            self.error('INVALID_INPUT', lambda: self.create({**FIELDS, 'tags': tags}))
        self.no_dispatch()

    def test_unknown_tags(self):
        self.error('UNKNOWN_TAG', lambda: self.create({**FIELDS, 'tags': ['Missing']}))
        self.no_dispatch()

    def test_unsupported_fields_and_children(self):
        for name in ('when', 'start_date', 'recurrence', 'reminder', 'to-dos', 'tasks', 'children', 'headings',
                     'checklist-items', 'completed', 'canceled', 'status', 'auth-token', 'reveal', 'raw_url'):
            self.error('UNSUPPORTED_FIELD', lambda: self.create({**FIELDS, name: 'untrusted'}))
        self.assertEqual(self.fixture.calls, [])
        self.no_dispatch()

    def test_invalid_execution(self):
        self.error('INVALID_INPUT', lambda: self.create(execution='show'))
        self.no_dispatch()

    def test_schema_unknown_arguments_and_null_area(self):
        for extra in ({'children': []}, {'area_id': None}, {'destination': {'kind': 'project', 'id': 'x'}}, {'raw': {}}):
            result, failed = dispatch(self.service, 'things_create_project', {'fields': FIELDS, **extra})
            self.assertTrue(failed)
            self.assertEqual(result['error']['code'], 'INVALID_INPUT')
        self.no_dispatch()

    def test_readonly_execute_rejected_before_reads(self):
        self.service.policy = WritePolicy()
        self.error('READ_ONLY', lambda: self.service.create_project(FIELDS, 'execute'))
        self.assertEqual(self.fixture.calls, [])
        self.no_dispatch()

    def test_disabled_policy_preview_only_adds_read_only(self):
        self.service.policy = WritePolicy()
        self.assertEqual(self.create()['execution_blockers'], ['READ_ONLY'])
        self.no_dispatch()

    def test_area_preview_and_title_only_execution(self):
        result = self.create(area_id='area-one')
        self.assertEqual(result['preflight']['area']['id'], 'area-one')
        self.assertEqual(result['expected_properties']['area_id'], 'area-one')
        self.assertEqual(result['execution_blockers'], [])
        self.no_dispatch()
        self.assertEqual(self.create(execution='execute', area_id='area-one')['outcome'], 'verified')
        self.assertEqual(len(self.fixture.url.sends), 1)

    def test_unknown_or_invalid_area_fails_without_fallback(self):
        self.error('NOT_FOUND', lambda: self.create(area_id='missing'))
        self.error('INVALID_INPUT', lambda: self.create(area_id='bad/id'))
        self.no_dispatch()

    def test_duplicate_name_blocks_without_dispatch(self):
        self.fixture.duplicates = 1
        self.assertIn('PROJECT_NAME_EXISTS', self.create()['execution_blockers'])
        self.error('PROJECT_NAME_EXISTS', self.execute)
        self.no_dispatch()

    def test_ambiguous_history_name_requires_review_without_dispatch(self):
        self.fixture.unclassified = 1
        self.assertIn('PROJECT_HISTORY_NAME_UNVERIFIED', self.create()['execution_blockers'])
        self.error('PROJECT_HISTORY_NAME_UNVERIFIED', self.execute)
        self.no_dispatch()

    def test_duplicate_appearing_before_send_blocks(self):
        original = self.fixture.adapter.prepare_project
        calls = []
        def prepare(*args, **kwargs):
            calls.append(1)
            if len(calls) == 3: self.fixture.duplicates = 1
            return original(*args, **kwargs)
        self.fixture.adapter.prepare_project = prepare
        self.fixture.backend.validate_destination = prepare
        self.error('PROJECT_NAME_EXISTS', self.execute)
        self.assertEqual(self.fixture.url.sends, [])
        self.assertTrue(self.fixture.url.servers[0].closed)

    def test_correct_project_backend_one_dispatch_and_typed_readback(self):
        result = self.execute()
        self.assertEqual(result['outcome'], 'verified')
        self.assertEqual(result['id'], 'created-one')
        self.assertTrue(result['content_verified'] and result['destination_verified'])
        self.assertEqual(len(self.fixture.url.sends), 1)
        self.assertEqual(len(self.fixture.url.binds), 1)
        command, options = self.fixture.url.sends[0]
        self.assertTrue(command[1].endswith('open_add_project_url.applescript'))
        self.assertEqual(options['env']['THINGS_ALLOW_WRITES'], 'true')
        self.assertEqual([op for op, request in self.fixture.calls], ['prepare_project'] * 3 + ['inspect_project'])
        self.assertTrue(self.fixture.url.servers[0].closed)

    def test_callback_timeout_unknown_no_retry_or_fallback(self):
        self.fixture.url.event = 'timeout'
        error = self.error('WRITE_UNCERTAIN', self.execute)
        self.assertEqual(error.outcome, 'unknown')
        self.assertEqual(len(self.fixture.url.sends), 1)
        self.assertTrue(self.fixture.url.servers[0].closed)

    def test_callback_error_and_cancel_unknown(self):
        for event in ('error', 'cancel'):
            self.fixture.url.event = event
            error = self.error('WRITE_UNCERTAIN', self.execute)
            self.assertEqual(error.outcome, 'unknown')
        self.assertEqual(len(self.fixture.url.sends), 2)

    def test_missing_or_multiple_callback_id_accepted_unverified(self):
        for value in ('', 'one,two', 'bad/id'):
            self.fixture.url.ids = value
            error = self.error('WRITE_UNVERIFIED', self.execute)
            self.assertEqual(error.outcome, 'accepted_unverified')
        self.assertEqual(len(self.fixture.url.sends), 3)

    def test_duplicate_callback_is_not_another_creation(self):
        self.fixture.url.duplicate = True
        self.assertEqual(self.execute()['outcome'], 'verified')
        self.assertEqual(self.fixture.url.statuses, [204, 409])
        self.assertEqual(len(self.fixture.url.sends), 1)

    def test_wrong_correlation_is_ignored_until_matching_callback(self):
        self.fixture.url.wrong_first = True
        self.assertEqual(self.execute()['outcome'], 'verified')
        self.assertEqual(self.fixture.url.statuses, [404, 204])
        self.assertEqual(len(self.fixture.url.sends), 1)

    def test_conflicting_correlated_callback_retains_first_id(self):
        prepared = pc.prepare_project_add(FIELDS, None, ADDRESS)
        attempt = pc.ProjectAttempt(prepared, WritePolicy(True))
        attempt.dispatch_once(lambda url: None, execution='execute')
        self.assertEqual(attempt.receive(ADDRESS.path('success') + '?x-things-id=one', ADDRESS.authority), 200)
        self.assertEqual(attempt.receive(ADDRESS.path('success') + '?x-things-id=two', ADDRESS.authority), 409)
        self.assertEqual(attempt.result.outcome, 'acknowledged_unverified')
        self.assertEqual(attempt.result.task_id, 'one')
        self.error('REQUEST_CONSUMED', lambda: attempt.dispatch_once(lambda url: None, execution='execute'))

    def test_dispatch_uncertainty_never_retries(self):
        self.fixture.url.send_error = TimeoutError('private error')
        error = self.error('WRITE_UNCERTAIN', self.execute)
        self.assertEqual(error.outcome, 'unknown')
        self.assertEqual(len(self.fixture.url.sends), 1)

    def test_callback_bind_failure_not_attempted(self):
        self.fixture.url.bind_error = OSError('private bind error')
        error = self.error('CALLBACK_UNAVAILABLE', self.execute)
        self.assertEqual(error.outcome, 'not_attempted')
        self.assertEqual(self.fixture.url.sends, [])

    def test_cleanup_error_after_ack_preserves_id(self):
        self.fixture.url.close_error = True
        error = self.error('WRITE_UNVERIFIED', self.execute)
        self.assertEqual(error.affected_id, 'created-one')
        self.assertEqual(error.outcome, 'accepted_unverified')

    def test_masquerading_task_is_not_a_project(self):
        self.mismatch(lambda f: f.response.update(class_code='tslt'))

    def test_wrong_id_is_not_replaced_by_title(self):
        self.mismatch(lambda f: f.project.update(id='different'))
        self.assertNotIn('search', [op for op, request in self.fixture.calls])

    def test_duplicate_typed_membership(self):
        self.mismatch(lambda f: f.response.update(typed_matches=2))

    def test_wrong_status(self):
        self.mismatch(lambda f: f.project.update(status='completed'))

    def test_wrong_title(self):
        self.mismatch(lambda f: f.project.update(name='Different'))

    def test_notes_mismatch(self):
        self.mismatch(lambda f: f.project.update(notes='Unexpected'))

    def test_tags_mismatch(self):
        self.mismatch(lambda f: f.project.update(tags=['Unexpected']))

    def test_deadline_mismatch(self):
        self.mismatch(lambda f: f.project.update(deadline='2032-02-29'))

    def test_wrong_area_retains_content_verification(self):
        error = self.mismatch(lambda f: f.project.update(area_id='area-one'))
        self.assertTrue(error.content_verified)
        self.assertFalse(error.destination_verified)

    def test_unexpected_children(self):
        self.mismatch(lambda f: f.response.update(child_count=1))

    def test_missing_optional_property_is_unavailable_not_empty(self):
        self.mismatch(lambda f: f.project.pop('notes'))

    def test_unavailable_property_preserves_acknowledged_id(self):
        self.fixture.override = BridgeError('PROPERTY_UNAVAILABLE', 'Synthetic unavailable')
        error = self.error('WRITE_UNVERIFIED', self.execute)
        self.assertEqual(error.affected_id, 'created-one')

    def test_invalid_optional_property_is_rejected(self):
        self.mismatch(lambda f: f.project.update(area_id='bad/id'))

    def test_missing_child_observation_not_assumed_empty(self):
        self.mismatch(lambda f: f.response.pop('child_count'))

    def test_empty_vs_unavailable(self):
        self.assertEqual(self.execute()['project']['notes'], '')
        self.fixture.after_dispatch = lambda f: f.project.update(notes=None)
        self.error('WRITE_UNVERIFIED', self.execute)

    def test_optional_fields_offline_verification(self):
        self.fixture.project.update(notes='Exact 雪', tags=['Existing'], deadline='2032-02-29')
        project = pc.project_record(self.fixture.response, 'created-one')
        expected = pc.expected_properties({'fields': {**FIELDS, 'notes': 'Exact 雪', 'tags': ['Existing'], 'deadline': '2032-02-29'}})
        pc.verify(project, expected)
        for key, wrong in (('notes', 'wrong'), ('tags', []), ('deadline', None)):
            altered = {**project, key: wrong}
            with self.assertRaises(ValueError): pc.verify(altered, expected)
        self.no_dispatch()

    def test_url_builder_encodes_project_specific_parameters_only(self):
        fields = {**FIELDS, 'notes': '雪\n&+?#', 'tags': ['Existing', '雪'], 'deadline': '2032-02-29'}
        prepared = pc.prepare_project_add(fields, 'area-one', ADDRESS)
        url = urlsplit(prepared.url); query = parse_qs(url.query)
        self.assertEqual(url.path, '/add-project')
        self.assertEqual(query['area-id'], ['area-one'])
        self.assertEqual(query['notes'], [fields['notes']])
        self.assertEqual(query['tags'], ['Existing,雪'])
        self.assertEqual(query['deadline'], ['2032-02-29'])
        self.assertEqual(set(query), {'title', 'notes', 'tags', 'deadline', 'area-id', 'x-success', 'x-error', 'x-cancel'})
        self.no_dispatch()

    def test_unfiled_url_omits_area_and_child_and_scheduling(self):
        query = parse_qs(urlsplit(pc.prepare_project_add(FIELDS, None, ADDRESS).url).query)
        self.assertEqual(set(query), {'title', 'x-success', 'x-error', 'x-cancel'})
        self.no_dispatch()

    def test_prepared_url_tampering_rejected(self):
        prepared = pc.prepare_project_add(FIELDS, None, ADDRESS)
        self.error('INVALID_INPUT', lambda: pc.ProjectAttempt(replace(prepared, url=prepared.url+'&to-dos=Child')))
        self.error('INVALID_INPUT', lambda: AddAttempt(prepared))
        self.no_dispatch()

    def test_project_attempt_cannot_execute_area_placement(self):
        prepared = pc.prepare_project_add({**FIELDS, 'notes': ''}, 'area-one', ADDRESS)
        attempt = pc.ProjectAttempt(prepared, WritePolicy(True))
        sender = Mock()
        self.error('UNSUPPORTED_CREATION_COMBINATION', lambda: attempt.dispatch_once(sender, execution='execute'))
        sender.assert_not_called()
        self.no_dispatch()

    def test_lifetime_guard_precedes_dispatch(self):
        ticks = iter((0, 121))
        self.error('PROJECT_TIMEOUT', lambda: pc.run(self.service, FIELDS, 'execute', clock=lambda: next(ticks)))
        self.no_dispatch()

    def test_shared_write_lock_blocks_attempt_without_queue(self):
        entered, release = Event(), Event()
        def lock():
            with self.service._writes:
                entered.set(); release.wait(2)
        thread=Thread(target=lock); thread.start(); entered.wait(2)
        try: self.error('PROJECT_CREATION_BUSY', self.create)
        finally: release.set(); thread.join()
        self.no_dispatch()

    def test_process_attempt_lock_blocks_other_service(self):
        self.assertTrue(pc._attempt.acquire(False))
        try: self.error('PROJECT_CREATION_BUSY', self.create)
        finally: pc._attempt.release()
        self.no_dispatch()

    def test_backend_missing_blocks_preview_without_callback(self):
        self.fixture.adapter.check_project_backend.side_effect = BridgeError('SCRIPT_UNAVAILABLE', 'Synthetic missing')
        self.error('SCRIPT_UNAVAILABLE', self.create)
        self.no_dispatch()

    def test_bad_preflight_record_fails_closed(self):
        request=pc.request_value(FIELDS)
        for value in (None, {}, {'exact_name_matches': 0, 'tags_verified': True, 'area': None},
                      {'exact_name_matches': False, 'tags_verified': True, 'area': None, 'duplicate_scope': 'application_projects_and_logbook'}):
            self.error('INVALID_RESPONSE', lambda: pc.preflight_record({'preflight': value}, request))
        self.no_dispatch()

    def test_receipt_limit_retains_exact_recovery_id(self):
        original_size = pc.size
        with patch.object(pc, 'size', side_effect=lambda value: pc.RECEIPT_BYTES+1 if value.get('outcome') == 'verified' else original_size(value)):
            error = self.error('WRITE_UNVERIFIED', self.execute)
        self.assertEqual(error.affected_id, 'created-one')
        self.assertEqual(error.verification_stage, 'receipt_limit')

    def test_unexpected_adapter_exception_is_unknown_without_retry(self):
        self.fixture.adapter.create_project = Mock(side_effect=RuntimeError('private'))
        error = self.error('WRITE_UNCERTAIN', self.execute)
        self.assertEqual(error.outcome, 'unknown')
        self.fixture.adapter.create_project.assert_called_once()
        self.no_dispatch()

    def test_adapter_enforces_own_write_gate(self):
        self.fixture.adapter.policy = WritePolicy()
        self.error('READ_ONLY', lambda: self.fixture.adapter.create_project(FIELDS, execution='execute'))
        self.no_dispatch()

    def test_new_capabilities_and_legacy_recurrence(self):
        ops=operation_capabilities(WritePolicy(True))['operations']
        self.assertEqual(ops['create.project_container_title']['execution_blockers'], [])
        self.assertEqual(ops['create.project_container_fields']['execution_blockers'], [])
        self.assertEqual(ops['create.project_container_area']['execution_blockers'], [])
        self.assertEqual(ops['create.project_container_area']['constraints']['optional_fields_blocker'], 'PROJECT_AREA_UNVERIFIED')
        self.assertEqual(ops['existing.complete']['execution_blockers'], ['RECURRENCE_UNSAFE'])
        self.assertNotIn('unsupported.create_project', ops)
        self.assertEqual(len(ops), 63)

    def test_existing_eighteen_tool_definitions_preserved_exactly(self):
        definitions=[t for t in TOOL_DEFINITIONS if t['name']!='things_create_project']
        from contract_fixture import before_manual_clear
        definitions = before_manual_clear(definitions)
        self.assertEqual(len(definitions), 18)
        self.assertEqual(sha256(json.dumps(definitions, sort_keys=True).encode()).hexdigest(),
                         '3f90cc6d610f2ed24e30a6a1d94de3bca417a2ab64f460473e24195cf6bce531')


class ProjectNativeContractTests(unittest.TestCase):
    @requires_macos_applescript
    def test_pure_native_project_guard_rejects_task_wrappers(self):
        source=Path('scripts/check_created_project_container.applescript').read_text()
        handlers = app_free_handlers(source, 'requireProject', 'exactText')
        script=handlers + """
set codes to {}
repeat with candidate in {{«class tspt», 1, \"id\", \"id\"}, {«class tslt», 1, \"id\", \"id\"}, {«class tstk», 1, \"id\", \"id\"}, {«class tspt», 2, \"id\", \"id\"}, {«class tspt», 1, \"wrong\", \"id\"}}
    try
        my requireProject(item 1 of candidate, item 2 of candidate, item 3 of candidate, item 4 of candidate)
        set end of codes to 0
    on error number codeValue
        set end of codes to codeValue
    end try
end repeat
return codes
"""
        result=subprocess.run(['/usr/bin/osascript','-e',script],capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(result.stdout.strip(),'0, 7104, 7104, 7106, 7105')

    @requires_macos_applescript
    def test_pure_native_title_equality_is_exact_unicode(self):
        handlers = app_free_handlers(SCRIPT.read_text(), 'projectTitleEquals')
        script = handlers + 'return {my projectTitleEquals("A", "a"), my projectTitleEquals("é", "é"), my projectTitleEquals("雪", "雪")}'
        result=subprocess.run(['/usr/bin/osascript','-e',script],capture_output=True,text=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(result.stdout.strip(),'false, false, true')

    @requires_things_dictionary
    def test_independent_verifier_rejects_invalid_input_before_app_read(self):
        request={'project_id':'bad/id','fields':FIELDS}
        result=subprocess.run(['/usr/bin/osascript','scripts/check_created_project_container.applescript'],
            input=json.dumps(request).encode(),capture_output=True,timeout=10)
        self.assertEqual(result.returncode,0,result.stderr)
        body=json.loads(result.stdout)
        self.assertFalse(body['verified'])
        self.assertEqual(body['verification_stage'],'input')
        self.assertNotIn('id',body)

    def test_native_read_operations_are_bounded_readonly(self):
        fixture=ProjectFixture(False)
        def run(args, **kwargs):
            self.assertEqual(args, ['/usr/bin/osascript', str(SCRIPT)])
            self.assertEqual(kwargs['env']['THINGS_ALLOW_WRITES'], 'false')
            self.assertEqual(kwargs['timeout'], 20)
            request=json.loads(kwargs['input']); operation=request.pop('operation')
            return subprocess.CompletedProcess(args, 0, json.dumps(fixture.call(operation, request)).encode(), b'')
        transport=AppleScriptTransport(run=run, preflight=lambda: None)
        self.assertEqual(transport.call('prepare_project', {'fields': FIELDS})['preflight']['exact_name_matches'], 0)
        self.assertEqual(transport.call('inspect_project', {'id':'created-one'})['class_code'], 'tspt')

    def test_native_property_unavailable_is_not_empty(self):
        for code, expected in ((-1728, 'PROPERTY_UNAVAILABLE'), (-1708, 'UNSUPPORTED_INTERFACE'), (7113, 'PROPERTY_LIMIT')):
            runner=Mock(return_value=subprocess.CompletedProcess([],0,json.dumps({'ok':False,'error_number':code}).encode(),b''))
            with self.assertRaises(BridgeError) as caught:
                AppleScriptTransport(run=runner,preflight=lambda:None).call('inspect_project', {'id':'created-one'})
            self.assertEqual(caught.exception.code, expected)

    def test_native_project_identity_uses_existing_typed_guard(self):
        text=SCRIPT.read_text()
        handler=text.split('on inspectProject(')[1].split('end inspectProject')[0]
        self.assertIn('my scopedContainer(scope)',handler)
        self.assertIn('projects whose id is targetID',handler)
        self.assertIn('my requireCollectionIdentity("project", class of targetProject',handler)
        self.assertIn('count of to dos of targetProject',handler)
        self.assertNotIn('to do id',handler)

    def test_native_duplicate_scan_uses_exact_bytes_and_history(self):
        text=SCRIPT.read_text(); handler=text.split('on projectPreflight(')[1].split('end projectPreflight')[0]
        self.assertIn('projects whose name is requestedTitle',handler)
        self.assertIn('to dos of loggedList whose name is requestedTitle',handler)
        self.assertIn('exists project id candidateID',handler)
        self.assertIn('class of typedProject, count of loggedMatches',handler)
        self.assertIn('> 500',handler)
        self.assertIn('my projectTitleEquals',handler)

    def test_mcp_project_creation_synthetic_only(self):
        result=subprocess.run([sys.executable,'scripts/check_project_creation.py','--fake'],capture_output=True,text=True,timeout=45)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        report=json.loads(result.stdout)
        self.assertEqual(report['status'],'PASS')
        self.assertEqual(report['real_creation_attempts'],0)
        self.assertEqual(report['tools'],23)
