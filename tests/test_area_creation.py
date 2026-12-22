"""Area creation executes against synthetic native results only."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from threading import Thread
import unittest
from unittest.mock import patch

from applescript_test_support import app_free_handlers, requires_macos_applescript, requires_things_dictionary

from area_creation_fixture import AreaFixture
from things3_everywhere import area_creation as ac
from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.capabilities import operation_capabilities
from things3_everywhere.errors import BridgeError
from things3_everywhere.safety import WritePolicy
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import TOOL_DEFINITIONS, dispatch
from things3_everywhere.transport import AppleScriptTransport, dictionary_summary

FIELDS = {'title': 'Synthetic native area'}


class AreaCreationTests(unittest.TestCase):
    def setUp(self):
        self.fixture = AreaFixture()
        with patch('things3_everywhere.diagnostics.revision', return_value=None):
            self.service = ThingsService(self.fixture.adapter, self.fixture.policy)
        for target in ('subprocess.run', 'socket.socket'):
            guard = patch(target, side_effect=AssertionError('Real I/O forbidden in synthetic area tests'))
            guard.start(); self.addCleanup(guard.stop)

    def create(self, fields=None, execution='execute'):
        return self.service.create_area(FIELDS if fields is None else fields, execution)

    def error(self, code, action):
        with self.assertRaises(BridgeError) as caught:
            action()
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def bad_readback(self, change):
        self.fixture.areas.clear()
        self.fixture.dispatches = 0
        self.fixture.calls.clear()
        response = {'ok': True, 'collection': {'kind': 'area', 'id': self.fixture.id,
            'name': FIELDS['title'], 'tags': []}, 'typed_matches': 1, 'class_code': 'tsaa',
            'direct_task_count': 0, 'project_count': 0}
        change(response)
        self.fixture.override = response
        error = self.error('WRITE_UNVERIFIED', self.create)
        self.assertEqual(error.outcome, 'accepted_unverified')
        self.assertEqual(error.affected_id, self.fixture.id)
        self.assertEqual(self.fixture.dispatches, 1)
        self.assertEqual([c['operation'] for c in self.fixture.calls], ['prepare_area', 'create_area', 'inspect_area'])
        return error

    def test_zero_area_default_preview_is_usable_and_never_dispatches(self):
        result = self.service.create_area(FIELDS)
        self.assertEqual(result['outcome'], 'preview')
        self.assertEqual(result['normalized_request'], {'fields': FIELDS})
        self.assertEqual(result['preflight'], {'scanned_count': 0, 'exact_name_matches': 0, 'scope': 'application_areas'})
        self.assertEqual(result['creation_backend'], 'applescript_make_area')
        self.assertEqual(result['expected_properties'], {'name': FIELDS['title'], 'tags': [], 'direct_task_count': 0, 'project_count': 0})
        self.assertFalse(result['mutated'])
        self.assertEqual(self.fixture.dispatches, 0)

    def test_unicode_title_survives_exactly_without_normalization_or_interpolation(self):
        for title in ('雪 🐢 é', '" & \\ $(false) `false`\nArea', '🐢' * 500):
            result = self.create({'title': title})
            self.assertEqual(result['area']['name'], title)
            self.assertEqual(result['area']['class_code'], 'tsaa')

    def test_one_native_dispatch_and_exact_typed_receipt(self):
        result = self.create()
        self.assertEqual(result['outcome'], 'verified')
        self.assertEqual(result['id'], self.fixture.id)
        self.assertEqual(result['area']['typed_matches'], 1)
        self.assertEqual(result['area']['membership'], 'application_areas')
        self.assertEqual(result['area']['kind'], 'area')
        self.assertEqual(self.fixture.dispatches, 1)
        self.assertEqual(self.fixture.calls[1], {'fields': FIELDS, 'execution': 'execute', 'operation': 'create_area'})
        self.assertNotIn('status', result['area'])
        self.assertNotIn('deadline', result['area'])

    def test_invalid_titles_fail_before_any_native_read(self):
        for title in ('', ' \n\t', 'x' * 501, '🐢' * 501, None, 1, '\ud800', 'a\x00b'):
            with self.subTest(title=repr(title)):
                self.error('INVALID_INPUT', lambda: self.create({'title': title}))
        self.assertEqual(self.fixture.calls, [])

    def test_unknown_or_optional_fields_are_rejected_at_every_boundary(self):
        for field in ('notes', 'tags', 'deadline', 'when', 'status', 'recurrence', 'tasks', 'projects',
                      'children', 'area_id', 'headings', 'raw_url', 'script'):
            fields = {**FIELDS, field: []}
            self.error('UNSUPPORTED_FIELD', lambda: self.create(fields))
            result, failed = dispatch(self.service, 'things_create_area', {'fields': fields})
            self.assertTrue(failed)
            self.assertEqual(result['error']['code'], 'UNSUPPORTED_FIELD')
        self.assertEqual(self.fixture.calls, [])

    def test_envelope_and_execution_validation(self):
        for extra in ({'area_id': 'area'}, {'children': []}, {'raw_script': 'private'}):
            result, failed = dispatch(self.service, 'things_create_area', {'fields': FIELDS, **extra})
            self.assertTrue(failed)
            self.assertEqual(result['error']['code'], 'INVALID_INPUT')
        self.error('INVALID_INPUT', lambda: self.create(execution='show'))
        for fields in ({}, [], None):
            self.error('INVALID_INPUT', lambda: ac.request_value(fields))
        self.assertEqual(self.fixture.calls, [])

    def test_readonly_execution_rejected_before_preflight(self):
        self.service.policy = WritePolicy()
        self.error('READ_ONLY', self.create)
        self.assertEqual(self.fixture.calls, [])
        result = self.service.create_area(FIELDS)
        self.assertEqual(result['execution_blockers'], ['READ_ONLY'])
        self.assertTrue(result['supported_for_execution'])

    def test_duplicate_exact_name_blocks_and_does_not_substitute_identity(self):
        self.fixture.areas['existing'] = {'kind': 'area', 'id': 'existing', 'name': FIELDS['title'], 'tags': []}
        self.assertEqual(self.service.create_area(FIELDS)['execution_blockers'], ['AREA_NAME_EXISTS'])
        self.error('AREA_NAME_EXISTS', self.create)
        self.assertEqual(self.fixture.dispatches, 0)

    def test_case_and_unicode_normalization_do_not_become_duplicate_identifiers(self):
        self.fixture.areas['existing'] = {'kind': 'area', 'id': 'existing', 'name': 'é', 'tags': []}
        self.assertEqual(self.create({'title': 'é'})['outcome'], 'verified')

    def test_native_duplicate_recheck_blocks_race_before_dispatch(self):
        self.fixture.change_before_dispatch = True
        self.error('AREA_NAME_EXISTS', self.create)
        self.assertEqual(self.fixture.dispatches, 0)

    def test_missing_or_invalid_returned_id_is_accepted_unverified_without_name_search(self):
        for id in (None, '', 'bad/id', 'one,two', 123):
            with self.subTest(id=id):
                self.fixture.areas.clear()
                self.fixture.returned_id = id
                error = self.error('WRITE_UNVERIFIED', self.create)
                self.assertEqual(error.outcome, 'accepted_unverified')
                self.assertIsNone(error.affected_id)
        self.assertEqual(self.fixture.dispatches, 5)
        self.assertNotIn('inspect_area', [c['operation'] for c in self.fixture.calls])

    def test_timeout_after_dispatch_is_unknown_and_never_retried(self):
        self.fixture.native_error = subprocess.TimeoutExpired(['private'], 20)
        error = self.error('TIMEOUT', self.create)
        self.assertEqual(error.outcome, 'unknown')
        self.assertEqual(self.fixture.dispatches, 1)
        self.assertNotIn('inspect_area', [c['operation'] for c in self.fixture.calls])

    def test_native_permission_failure_before_dispatch_is_not_attempted(self):
        self.fixture.preflight_override = {'ok': False, 'error_number': -1743, 'write_started': False}
        error = self.error('PERMISSION_DENIED', self.create)
        self.assertEqual(error.outcome, 'not_attempted')
        self.assertEqual(self.fixture.dispatches, 0)

    def test_apple_event_timeout_after_dispatch_is_unknown(self):
        self.fixture.create_override = {'ok': False, 'error_number': -1712, 'write_started': True}
        error = self.error('TIMEOUT', self.create)
        self.assertEqual(error.outcome, 'unknown')
        self.assertEqual(self.fixture.dispatches, 1)

    def test_acknowledged_native_error_preserves_valid_recovery_id(self):
        self.fixture.create_override = {'ok': False, 'error_number': 7104, 'write_started': True,
            'creation_acknowledged': True, 'id': self.fixture.id}
        error = self.error('WRITE_UNVERIFIED', self.create)
        self.assertEqual(error.affected_id, self.fixture.id)
        self.assertEqual(error.outcome, 'accepted_unverified')
        self.assertFalse(error.public()['retry_safe'])

    def test_incomplete_acknowledgment_does_not_claim_success(self):
        self.fixture.create_override = {'ok': True, 'id': self.fixture.id, 'write_started': True}
        error = self.error('WRITE_UNCERTAIN', self.create)
        self.assertEqual(error.outcome, 'unknown')
        self.assertEqual(self.fixture.dispatches, 1)
        self.assertNotIn('inspect_area', [c['operation'] for c in self.fixture.calls])

    def test_non_area_classes_and_duplicate_memberships_cannot_verify(self):
        for key, value in [('class_code', 'tspt'), ('class_code', 'tstk'), ('class_code', 'tslt'),
                           ('typed_matches', 0), ('typed_matches', 2), ('typed_matches', True)]:
            with self.subTest(key=key, value=value):
                self.fixture.dispatches = 0; self.fixture.calls.clear()
                self.bad_readback(lambda r: r.update({key: value}))

    def test_wrong_id_name_kind_and_nonempty_defaults_fail(self):
        changes = [('id', 'wrong-id'), ('name', 'Wrong title'), ('kind', 'project'), ('tags', ['Unexpected'])]
        for key, value in changes:
            with self.subTest(key=key):
                self.fixture.dispatches = 0; self.fixture.calls.clear()
                self.bad_readback(lambda r: r['collection'].update({key: value}))

    def test_invalid_tags_and_unsupported_properties_fail(self):
        for tags in (None, 'Pending', [1], ['x', 'x'], ['x'] * 101):
            self.fixture.dispatches = 0; self.fixture.calls.clear()
            self.bad_readback(lambda r: r['collection'].update(tags=tags))
        for key in ('status', 'deadline', 'notes', 'area_id'):
            self.fixture.dispatches = 0; self.fixture.calls.clear()
            self.bad_readback(lambda r: r['collection'].update({key: None}))

    def test_child_counts_must_be_fetched_valid_and_zero(self):
        for key in ('direct_task_count', 'project_count'):
            for value in (1, -1, True, None, '0', 501):
                self.fixture.dispatches = 0; self.fixture.calls.clear()
                self.bad_readback(lambda r: r.update({key: value}))
            self.fixture.dispatches = 0; self.fixture.calls.clear()
            self.bad_readback(lambda r: r.pop(key))

    def test_unavailable_properties_are_not_empty_values(self):
        for key in ('name', 'tags', 'id'):
            self.fixture.dispatches = 0; self.fixture.calls.clear()
            self.bad_readback(lambda r: r['collection'].pop(key))
        self.fixture.override = {'ok': False, 'error_number': -1708}
        self.fixture.areas.clear()
        self.error('WRITE_UNVERIFIED', self.create)

    def test_bounded_duplicate_preflight_requires_complete_typed_evidence(self):
        for row in ({'scanned_count': 501, 'exact_name_matches': 0, 'scope': 'application_areas'},
                    {'scanned_count': 0, 'exact_name_matches': 1, 'scope': 'application_areas'},
                    {'scanned_count': 0, 'exact_name_matches': 0, 'scope': 'projects'}, {}):
            self.fixture.preflight_override = {'ok': True, 'preflight': row}
            self.error('INVALID_RESPONSE', self.create)
        self.assertEqual(self.fixture.dispatches, 0)
        self.fixture.preflight_override = {'ok': False, 'error_number': 7113, 'write_started': False}
        self.error('PROPERTY_LIMIT', self.create)
        self.assertEqual(self.fixture.dispatches, 0)

    def test_attempt_slot_and_shared_service_lock_do_not_queue_or_dispatch(self):
        ac._attempt.acquire()
        try:
            self.error('AREA_CREATION_BUSY', self.create)
        finally:
            ac._attempt.release()
        result = []
        # the service lock is reentrant; hold it from a different thread.
        with self.service._writes:
            thread = Thread(target=lambda: result.append(self.error('AREA_CREATION_BUSY', self.create)))
            thread.start(); thread.join(2)
        self.assertEqual(len(result), 1)
        self.assertEqual(self.fixture.dispatches, 0)
        self.assertEqual(self.create()['outcome'], 'verified')

    def test_native_transport_rejects_missing_dictionary_support_and_bad_payload(self):
        transport = AppleScriptTransport(WritePolicy(True), run=self.fixture.native, preflight=lambda: {})
        self.error('UNSUPPORTED_INTERFACE', lambda: transport.call('prepare_area', {'fields': FIELDS}))
        self.error('INVALID_INPUT', lambda: transport.call('create_area', {'fields': FIELDS, 'execution': 'execute', 'raw': True}))
        self.assertEqual(self.fixture.calls, [])

    def test_malformed_and_oversized_native_responses_remain_unknown_after_dispatch(self):
        for body in (b'not json', b'[]', b'{' + b' ' * ac.RESPONSE_BYTES):
            transport = AppleScriptTransport(WritePolicy(True), preflight=lambda: {'area_creation_present': True},
                run=lambda *a, **k: subprocess.CompletedProcess([], 0, body, b'private'))
            error = self.error('INVALID_RESPONSE', lambda: transport.call('create_area', {'fields': FIELDS, 'execution': 'execute'}))
            self.assertEqual(error.outcome, 'unknown')
            self.assertNotIn('private', str(error.public()))

    def test_unknown_area_has_no_fallback_or_implicit_creation(self):
        self.error('NOT_FOUND', lambda: self.fixture.adapter.inspect_area('absent'))
        self.assertEqual(self.fixture.dispatches, 0)

    def test_exact_existing_nineteen_tools_are_byte_preserved(self):
        old = [t for t in TOOL_DEFINITIONS if t['name'] != 'things_create_area']
        from contract_fixture import before_project_area
        old = before_project_area(old)
        # frozen before adding only the area tool; unrelated tool definitions must not drift.
        self.assertEqual(len(old), 19)
        self.assertEqual(sha256(json.dumps(old, sort_keys=True).encode()).hexdigest(),
                         'f724aa8f48a11faea8f858333a041f877db85515698a6f313f7481f6a3ae8688')

    def test_capabilities_keep_implementation_and_live_acceptance_distinct(self):
        for enabled in (False, True):
            model = operation_capabilities(WritePolicy(enabled))
            self.assertEqual(len(model['tools']), 34)
            self.assertEqual(len(model['operations']), 74)
            area = model['operations']['create.area']
            self.assertEqual(area['execution_blockers'], [] if enabled else ['READ_ONLY'])
            self.assertTrue(area['preview_supported'])
            self.assertEqual(area['acceptance'], 'live_verified')
            self.assertEqual(area['evidence_scope'], 'tranche32_empty_area')
            self.assertEqual(model['operations']['create.area_optional']['execution_blockers'],
                ( [] if enabled else ['READ_ONLY']) + ['AREA_FIELDS_UNVERIFIED'])
            self.assertEqual(model['operations']['create.project_container_area']['constraints']['optional_fields_blocker'],
                'PROJECT_AREA_UNVERIFIED')


class NativeAreaContractTests(unittest.TestCase):
    @requires_things_dictionary
    def test_native_execute_gate_and_single_dispatch_with_no_things_events(self):
        from area_native_fixture import synthetic_area_native
        request = {'operation': 'create_area', 'fields': FIELDS, 'execution': 'execute'}
        observed = synthetic_area_native(request)
        self.assertTrue(observed['ok'])
        self.assertEqual(observed['id'], 'synthetic-area')
        self.assertTrue(observed['creation_acknowledged'])
        self.assertEqual(observed['synthetic_dispatches'], 1)
        for arguments, options, error in ((request, {'enabled': False}, 7101),
                ({**request, 'execution': 'preview'}, {}, 7101),
                (request, {'duplicate': True}, 7203),
                ({**request, 'fields': {**FIELDS, 'notes': 'forbidden'}}, {}, 7103)):
            observed = synthetic_area_native(arguments, **options)
            self.assertFalse(observed['ok'])
            self.assertEqual(observed['error_number'], error)
            self.assertEqual(observed['synthetic_dispatches'], 0)
            self.assertFalse(observed['write_started'])

    @requires_things_dictionary
    def test_native_preview_is_nonmutating_and_zero_areas_is_valid(self):
        from area_native_fixture import synthetic_area_native
        result = synthetic_area_native({'operation': 'prepare_area', 'fields': FIELDS}, enabled=False)
        self.assertTrue(result['ok'])
        self.assertEqual(result['synthetic_dispatches'], 0)
        self.assertEqual(result['preflight']['scanned_count'], 0)

    @requires_things_dictionary
    def test_native_acknowledged_missing_id_or_wrong_class_does_not_retry(self):
        from area_native_fixture import synthetic_area_native
        request = {'operation': 'create_area', 'fields': FIELDS, 'execution': 'execute'}
        for options in ({'returned_id': None}, {'returned_id': 'bad/id'}, {'kind': 'tspt'}):
            result = synthetic_area_native(request, **options)
            self.assertFalse(result['ok'])
            self.assertTrue(result['creation_acknowledged'])
            self.assertEqual(result['synthetic_dispatches'], 1)
        self.assertEqual(result['id'], 'synthetic-area')

    def test_installed_style_area_dictionary_is_required(self):
        dictionary = '''<dictionary><suite><command name="make" code="corecrel"><result type="specifier"/></command>
        <class name="list" code="tsls"><property name="id" type="text" access="r"/><property name="name" type="text" access="rw"/></class>
        <class name="area" code="tsaa" inherits="list"><element type="tag"/><element type="to do"/></class>
        <class name="application"><element type="area"/><element type="project"/></class>
        <class name="project" code="tspt" inherits="to do"/>
        <class name="to do" code="tstk"><property name="area" type="area"/><property name="project" type="project"/></class>
        </suite></dictionary>'''
        for source, supported in ((dictionary, True), (dictionary.replace('tsaa', 'tstk'), False),
                                  (dictionary.replace('corecrel', 'unknown'), False),
                                  (dictionary.replace('name="id"', 'name="other"'), False)):
            summary = dictionary_summary(Path('/synthetic/Things.app'), run=lambda *a, **k:
                subprocess.CompletedProcess([], 0, source.encode(), b''))
            self.assertIs(summary['area_creation_present'], supported)

    @requires_macos_applescript
    def test_pure_native_guard_and_unicode_title_validation_without_app_events(self):
        source = Path('src/things3_everywhere/area_creation.applescript').read_text()
        handlers = app_free_handlers(source, 'requireArea', 'exactText', 'checkedTitle')
        script = handlers + '''
set codes to {}
repeat with candidate in {{«class tsaa», 1, "id", "id"}, {«class tspt», 1, "id", "id"}, {«class tstk», 1, "id", "id"}, {«class tsaa», 2, "id", "id"}, {«class tsaa», 1, "wrong", "id"}}
    try
        my requireArea(item 1 of candidate, item 2 of candidate, item 3 of candidate, item 4 of candidate)
        set end of codes to 0
    on error number codeValue
        set end of codes to codeValue
    end try
end repeat
set fields to current application's NSMutableDictionary's dictionary()
fields's setObject:"雪 🐢 é" forKey:"title"
my checkedTitle(fields)
return codes
'''
        result = subprocess.run(['/usr/bin/osascript', '-e', script], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), '0, 7104, 7104, 7106, 7105')

    def test_native_dispatch_is_fixed_single_gated_and_never_reveals(self):
        source = Path('src/things3_everywhere/area_creation.applescript').read_text()
        self.assertEqual(source.count('make new area with properties {name:newTitle}'), 1)
        self.assertLess(source.index('set writeStarted to true'), source.index('make new area'))
        for forbidden in ('open location', 'activate', 'delete ', 'show ', 'do shell script', 'run script', 'make new project', 'make new to do'):
            self.assertNotIn(forbidden, source)
