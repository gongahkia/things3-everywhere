"""Expanded new-project creation with forbidden real sockets and mutation processes."""
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from itertools import combinations
import json
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from things3_everywhere import project_creation as pc
from things3_everywhere.capabilities import operation_capabilities
from things3_everywhere.errors import BridgeError
from things3_everywhere.safety import WritePolicy
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import TOOL_DEFINITIONS, dispatch
from things3_everywhere.url_creation import CallbackAddress
from project_container_fixture import ProjectFixture


FIELDS = {'title': 'Synthetic 雪 &+?#%', 'notes': 'Architecture.\nImplementation & testing + 雪 🐢 é.',
          'tags': ['Existing', '雪'], 'deadline': '2032-02-29'}
ADDRESS = CallbackAddress(54321, 'a' * 64)


def profiles():
    optional = ('notes', 'tags', 'deadline')
    return [{'title': FIELDS['title'], **{key: FIELDS[key] for key in names}}
            for length in range(4) for names in combinations(optional, length)]


class ExpandedProjectTests(unittest.TestCase):
    def setUp(self):
        for target in ('socket.socket', 'subprocess.run'):
            guard = patch(target, side_effect=AssertionError('Real I/O forbidden in expanded project tests'))
            guard.start()
            self.addCleanup(guard.stop)
        self.reset()

    def reset(self, enabled=True):
        self.fixture = ProjectFixture(enabled)
        with patch('things3_everywhere.diagnostics.revision', return_value=None):
            self.service = ThingsService(self.fixture.adapter, self.fixture.policy)

    def create(self, fields=None, **kwargs):
        return self.service.create_project(deepcopy(FIELDS if fields is None else fields), **kwargs)

    def execute(self, fields=None):
        return self.create(fields, execution='execute')

    def error(self, code, action):
        with self.assertRaises(BridgeError) as caught:
            action()
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def no_dispatch(self):
        self.assertEqual(self.fixture.url.sends, [])
        self.assertEqual(self.fixture.url.binds, [])

    def query(self):
        command, options = self.fixture.url.sends[0]
        self.assertTrue(command[1].endswith('open_add_project_url.applescript'))
        self.assertEqual(options['env']['THINGS_ALLOW_WRITES'], 'true')
        url = urlsplit(json.loads(options['input'])['url'])
        self.assertEqual((url.scheme, url.netloc, url.path), ('things', '', '/add-project'))
        return parse_qs(url.query, keep_blank_values=True)

    def acknowledged_failure(self, change):
        self.fixture.after_dispatch = change
        error = self.error('WRITE_UNVERIFIED', self.execute)
        self.assertEqual(error.outcome, 'accepted_unverified')
        self.assertEqual(error.affected_id, 'created-one')
        self.assertEqual(len(self.fixture.url.sends), 1)
        self.assertTrue(all(server.closed for server in self.fixture.url.servers))
        self.assertEqual([op for op, _ in self.fixture.calls], ['prepare_project'] * 3 + ['inspect_project'])
        return error

    def test_eight_preview_profiles_both_policies_preserve_all_fields(self):
        self.assertEqual(len(profiles()), 8)
        for enabled in (False, True):
            for fields in profiles():
                with self.subTest(enabled=enabled, fields=list(fields)):
                    self.reset(enabled)
                    result = self.create(fields)
                    self.assertEqual(result['normalized_request'], {'fields': fields})
                    self.assertEqual(result['expected_properties'], {
                        'title': fields['title'], 'notes': fields.get('notes', ''),
                        'tags': fields.get('tags', []), 'deadline': fields.get('deadline'),
                        'status': 'open', 'area_id': None, 'child_count': 0})
                    self.assertEqual(result['execution_blockers'], [] if enabled else ['READ_ONLY'])
                    self.assertTrue(result['supported_for_execution'])
                    self.assertFalse(result['mutated'])
                    self.no_dispatch()

    def test_eight_execution_profiles_single_dispatch_and_complete_readback(self):
        for fields in profiles():
            with self.subTest(fields=list(fields)):
                self.reset()
                result = self.execute(fields)
                self.assertEqual(result['outcome'], 'verified')
                self.assertEqual(result['id'], 'created-one')
                self.assertTrue(result['content_verified'] and result['destination_verified'])
                self.assertEqual(result['project']['notes'], fields.get('notes', ''))
                self.assertEqual(result['project']['tags'], fields.get('tags', []))
                self.assertEqual(result['project']['deadline'], fields.get('deadline'))
                query = self.query()
                self.assertEqual(set(query), set(fields) | {'x-success', 'x-error', 'x-cancel'})
                for key, value in fields.items():
                    self.assertEqual(query[key], [','.join(value) if key == 'tags' else value])
                self.assertEqual(len(self.fixture.url.sends), 1)
                self.assertEqual(len(self.fixture.url.binds), 1)
                self.assertTrue(self.fixture.url.servers[0].closed)
                self.assertEqual(self.fixture.calls[-1], ('inspect_project', {'id': 'created-one'}))

    def test_explicit_empty_and_omitted_values_have_distinct_urls_and_same_defaults(self):
        for addition in ({}, {'notes': ''}, {'tags': []}, {'notes': '', 'tags': []}):
            with self.subTest(addition=addition):
                self.reset()
                fields = {'title': FIELDS['title'], **addition}
                preview = self.create(fields)
                self.assertEqual(preview['normalized_request'], {'fields': fields})
                self.assertEqual(self.execute(fields)['outcome'], 'verified')
                query = self.query()
                for key in ('notes', 'tags'):
                    self.assertEqual(query.get(key), [''] if key in addition else None)

    def test_unicode_multiline_percent_encoding_and_separate_deadline(self):
        self.execute()
        query = self.query()
        self.assertEqual(query['notes'], [FIELDS['notes']])
        self.assertEqual(query['tags'], ['Existing,雪'])
        self.assertEqual(query['deadline'], ['2032-02-29'])
        raw = json.loads(self.fixture.url.sends[0][1]['input'])['url']
        self.assertIn('%0A', raw)
        self.assertIn('%E9%9B%AA', raw)
        self.assertIn('%2B', raw)
        self.assertIn('%25', raw)
        self.assertNotIn('when=', raw)

    def test_normalization_is_stable_and_does_not_modify_input(self):
        fields = deepcopy(FIELDS)
        original = deepcopy(fields)
        self.create(fields)
        self.assertEqual(fields, original)
        self.assertEqual(pc.prepare_project_add(fields, None, ADDRESS).fields, fields)
        self.no_dispatch()

    def test_maximum_notes_title_tags_and_tag_length_verify_without_truncation(self):
        tags = [str(index).zfill(2) + '雪' * 78 for index in range(25)]
        self.fixture.tags.update(tags)
        fields = {'title': '雪' * 500, 'notes': '雪' * 10000,
                  'tags': tags, 'deadline': '2032-02-29'}
        result = self.execute(fields)
        self.assertEqual(result['outcome'], 'verified')
        self.assertEqual(result['project']['notes'], fields['notes'])
        self.assertEqual(result['project']['tags'], tags)
        self.assertEqual(self.query()['title'], [fields['title']])

    def test_oversized_inputs_fail_before_native_reads(self):
        for change in ({'title': 'x' * 501}, {'notes': 'x' * 10001}, {'tags': ['x' * 81]},
                       {'tags': [str(n) for n in range(26)]}, {'notes': '🐢' * 10000}):
            with self.subTest(field=list(change)):
                with self.assertRaises(BridgeError):
                    self.execute({**FIELDS, **change})
        self.assertEqual(self.fixture.calls, [])
        self.no_dispatch()

    def test_invalid_dates_are_never_deferred_to_url_natural_language(self):
        for value in ('2026-02-29', '2032-02-30', '0000-01-01', '2032-13-01', '2032-2-09',
                      'today', 'tomorrow', '2032-02-29@09:00', '2032-02-29T00:00:00', None, ''):
            with self.subTest(value=value), self.assertRaises(BridgeError):
                self.execute({**FIELDS, 'deadline': value})
        self.assertEqual(self.fixture.calls, [])
        self.no_dispatch()

    def test_duplicate_or_unserializable_tags_rejected_before_reads(self):
        for tags in (['Existing', 'Existing'], ['a,b'], ['a\nb'], [' a'], ['a '], [''], [None]):
            with self.subTest(tags=tags):
                self.error('INVALID_INPUT', lambda: self.execute({**FIELDS, 'tags': tags}))
        self.assertEqual(self.fixture.calls, [])
        self.no_dispatch()

    def test_unknown_tags_fail_preview_and_execution_without_binding(self):
        for mode in ('preview', 'execute'):
            self.error('UNKNOWN_TAG', lambda: self.create({**FIELDS, 'tags': ['Missing']}, execution=mode))
        self.no_dispatch()

    def test_scheduling_children_and_unknown_properties_fail_in_public_dispatch(self):
        for extra in ({'when': 'today'}, {'to-dos': 'Child'}, {'children': []}, {'headings': []},
                      {'recurrence': 'daily'}, {'reminder': '09:00'}, {'reveal': True}, {'unknown': ''}):
            result, failed = dispatch(self.service, 'things_create_project', {
                'fields': {**FIELDS, **extra}, 'execution': 'execute'})
            self.assertTrue(failed)
            self.assertEqual(result['error']['code'], 'UNSUPPORTED_FIELD')
        self.assertEqual(self.fixture.calls, [])
        self.no_dispatch()

    def test_null_optional_properties_and_unknown_envelope_rejected(self):
        for args, code in ([( {'fields': {**FIELDS, key: None}},
                             'UNSUPPORTED_FIELD' if key == 'deadline' else 'INVALID_INPUT')
                            for key in ('notes', 'tags', 'deadline')]
                           + [({'fields': FIELDS, 'area_id': None}, 'INVALID_INPUT'),
                              ({'fields': FIELDS, 'children': []}, 'INVALID_INPUT')]):
            result, failed = dispatch(self.service, 'things_create_project', args)
            self.assertTrue(failed)
            self.assertEqual(result['error']['code'], code)
        self.no_dispatch()

    def test_all_optional_profiles_readonly_execute_stops_before_reads(self):
        self.reset(False)
        for fields in profiles():
            self.error('READ_ONLY', lambda: self.execute(fields))
        self.assertEqual(self.fixture.calls, [])
        self.no_dispatch()

    def test_area_combined_preview_preserves_fields_but_execute_is_blocked(self):
        preview = self.create(area_id='area-one')
        self.assertEqual(preview['normalized_request'], {'fields': FIELDS, 'area_id': 'area-one'})
        self.assertEqual(preview['execution_blockers'], ['PROJECT_AREA_UNVERIFIED'])
        self.assertFalse(preview['supported_for_execution'])
        self.error('UNSUPPORTED_CREATION_COMBINATION', lambda: self.create(execution='execute', area_id='area-one'))
        self.no_dispatch()

    def test_duplicate_or_ambiguous_project_name_blocks_combined_execution(self):
        for attribute, code in (('duplicates', 'PROJECT_NAME_EXISTS'),
                                ('unclassified', 'PROJECT_HISTORY_NAME_UNVERIFIED')):
            self.reset()
            setattr(self.fixture, attribute, 1)
            self.assertIn(code, self.create()['execution_blockers'])
            self.error(code, self.execute)
            self.no_dispatch()

    def test_tags_disappearing_at_last_preflight_block_dispatch_and_close_receiver(self):
        original = self.fixture.adapter.prepare_project
        count = 0
        def preflight(*args, **kwargs):
            nonlocal count
            count += 1
            if count == 3:
                self.fixture.tags.clear()
            return original(*args, **kwargs)
        self.fixture.adapter.prepare_project = preflight
        self.fixture.backend.validate_destination = preflight
        self.error('UNKNOWN_TAG', self.execute)
        self.assertEqual(self.fixture.url.sends, [])
        self.assertTrue(self.fixture.url.servers[0].closed)

    def test_combined_backend_and_locks_block_before_binding(self):
        self.fixture.adapter.check_project_backend.side_effect = BridgeError('SCRIPT_UNAVAILABLE', 'private')
        self.error('SCRIPT_UNAVAILABLE', self.execute)
        self.no_dispatch()
        self.fixture.adapter.check_project_backend.side_effect = None
        self.assertTrue(pc._attempt.acquire(False))
        try:
            self.error('PROJECT_CREATION_BUSY', self.execute)
        finally:
            pc._attempt.release()
        self.no_dispatch()

    def test_unverified_preflight_tags_fail_closed(self):
        original = self.fixture.call
        def call(operation, request):
            response = original(operation, request)
            if operation == 'prepare_project':
                response['preflight']['tags_verified'] = False
            return response
        self.fixture.call = call
        self.error('INVALID_RESPONSE', self.execute)
        self.no_dispatch()

    def test_combined_callback_timeout_error_cancel_and_malformed_id_never_retry(self):
        for event, ids, code, outcome in (
                ('timeout', 'created-one', 'WRITE_UNCERTAIN', 'unknown'),
                ('error', 'created-one', 'WRITE_UNCERTAIN', 'unknown'),
                ('cancel', 'created-one', 'WRITE_UNCERTAIN', 'unknown'),
                ('success', '', 'WRITE_UNVERIFIED', 'accepted_unverified'),
                ('success', 'one,two', 'WRITE_UNVERIFIED', 'accepted_unverified'),
                ('success', 'bad/id', 'WRITE_UNVERIFIED', 'accepted_unverified')):
            with self.subTest(event=event, ids=ids):
                self.reset()
                self.fixture.url.event, self.fixture.url.ids = event, ids
                error = self.error(code, self.execute)
                self.assertEqual(error.outcome, outcome)
                self.assertEqual(len(self.fixture.url.sends), 1)
                self.assertTrue(self.fixture.url.servers[0].closed)
                self.assertNotIn('inspect_project', [op for op, _ in self.fixture.calls])

    def test_combined_callback_wrong_correlation_and_duplicate(self):
        self.fixture.url.wrong_first = self.fixture.url.duplicate = True
        self.assertEqual(self.execute()['outcome'], 'verified')
        self.assertEqual(self.fixture.url.statuses, [404, 200, 409])
        self.assertEqual(len(self.fixture.url.sends), 1)

    def test_combined_conflicting_callback_retains_first_exact_id(self):
        attempt = pc.ProjectAttempt(pc.prepare_project_add(FIELDS, None, ADDRESS), WritePolicy(True))
        sender = Mock()
        attempt.dispatch_once(sender, execution='execute')
        self.assertEqual(attempt.receive(ADDRESS.path('success') + '?x-things-id=first', ADDRESS.authority), 200)
        self.assertEqual(attempt.receive(ADDRESS.path('success') + '?x-things-id=other', ADDRESS.authority), 409)
        self.assertEqual(attempt.result.task_id, 'first')
        self.assertEqual(attempt.result.event, 'conflicting_callback')
        self.error('REQUEST_CONSUMED', lambda: attempt.dispatch_once(sender, execution='execute'))
        sender.assert_called_once()

    def test_combined_dispatch_failure_and_acknowledged_cleanup_failure(self):
        self.fixture.url.send_error = TimeoutError('private')
        self.assertEqual(self.error('WRITE_UNCERTAIN', self.execute).outcome, 'unknown')
        self.assertEqual(len(self.fixture.url.sends), 1)
        self.reset()
        self.fixture.url.close_error = True
        error = self.error('WRITE_UNVERIFIED', self.execute)
        self.assertEqual(error.affected_id, 'created-one')
        self.assertEqual(len(self.fixture.url.sends), 1)

    def test_every_content_property_mismatch_retains_receipt(self):
        for key, wrong in (('name', 'Wrong'), ('notes', 'Wrong'), ('tags', []),
                           ('deadline', None), ('status', 'completed'), ('status', 'canceled')):
            with self.subTest(key=key, wrong=wrong):
                self.reset()
                error = self.acknowledged_failure(lambda f: f.project.update({key: wrong}))
                self.assertFalse(error.content_verified)
                self.assertEqual(error.verification_stage, 'content_comparison')

    def test_each_missing_property_is_not_confirmed_empty(self):
        for key in ('id', 'kind', 'name', 'notes', 'tags', 'deadline', 'status', 'area_id'):
            with self.subTest(key=key):
                self.reset()
                error = self.acknowledged_failure(lambda f: f.project.pop(key))
                self.assertIsNone(error.content_verified)
                self.assertEqual(error.verification_stage, 'typed_project_readback')

    def test_each_malformed_property_fails_readback(self):
        for key, value in (('notes', None), ('name', 1), ('tags', None), ('tags', ['x', None]),
                           ('deadline', 'tomorrow'), ('status', 'unknown'), ('area_id', 'bad/id')):
            with self.subTest(key=key, value=value):
                self.reset()
                self.acknowledged_failure(lambda f: f.project.update({key: value}))

    def test_wrong_id_kind_class_or_typed_membership_never_uses_title(self):
        changes = [lambda f: f.project.update(id='other'), lambda f: f.project.update(kind='to do')]
        changes += [lambda f, value=value: f.response.update(class_code=value) for value in ('tstk', 'tslt', 'project')]
        changes += [lambda f, value=value: f.response.update(typed_matches=value) for value in (0, 2, True, '1')]
        for change in changes:
            self.reset()
            self.acknowledged_failure(change)
            self.assertNotIn('search', [op for op, _ in self.fixture.calls])

    def test_wrong_area_or_child_preserves_content_but_not_destination(self):
        for change in (lambda f: f.project.update(area_id='unexpected'), lambda f: f.response.update(child_count=1)):
            self.reset()
            error = self.acknowledged_failure(change)
            self.assertTrue(error.content_verified)
            self.assertFalse(error.destination_verified)

    def test_missing_or_malformed_identity_and_child_evidence_rejected(self):
        changes = [lambda f, key=key: f.response.pop(key) for key in ('class_code', 'typed_matches', 'child_count')]
        changes += [lambda f, value=value: f.response.update(child_count=value) for value in (None, False, -1, '0')]
        for change in changes:
            self.reset()
            self.acknowledged_failure(change)

    def test_omitted_defaults_still_require_exact_empty_notes_tags_and_deadline(self):
        fields = {'title': FIELDS['title']}
        for change in ({'notes': 'unexpected'}, {'tags': ['Existing']}, {'deadline': '2032-02-29'}):
            self.reset()
            self.fixture.after_dispatch = lambda f: f.project.update(change)
            error = self.error('WRITE_UNVERIFIED', lambda: self.execute(fields))
            self.assertEqual(error.affected_id, 'created-one')
            self.assertFalse(error.content_verified)

    def test_tag_order_is_ignored_but_extra_inherited_looking_tag_is_not(self):
        self.fixture.after_dispatch = lambda f: f.project.update(tags=list(reversed(FIELDS['tags'])))
        result = self.execute()
        self.assertEqual(result['outcome'], 'verified')
        self.assertEqual(result['project']['tags_semantics'], 'observed_applescript_collection_direct_inherited_unestablished')
        self.reset()
        self.acknowledged_failure(lambda f: f.project.update(tags=FIELDS['tags'] + ['Inherited?']))

    def test_unicode_normalization_differences_are_not_accepted_as_equal_notes(self):
        self.acknowledged_failure(lambda f: f.project.update(notes=FIELDS['notes'].replace('é', 'é')))

    def test_unavailable_read_preserves_id_and_sanitizes_private_error(self):
        self.fixture.override = BridgeError('PROPERTY_UNAVAILABLE', 'PRIVATE_NOTES_FAILURE')
        body, failed = dispatch(self.service, 'things_create_project', {'fields': FIELDS, 'execution': 'execute'})
        self.assertTrue(failed)
        self.assertEqual(body['error']['outcome'], 'accepted_unverified')
        self.assertEqual(body['error']['id'], 'created-one')
        self.assertNotIn('PRIVATE', json.dumps(body))
        self.assertNotIn(FIELDS['notes'], json.dumps(body, ensure_ascii=False))
        self.assertEqual(len(self.fixture.url.sends), 1)

    def test_prepared_optional_field_tampering_rejected_before_send(self):
        prepared = pc.prepare_project_add(FIELDS, None, ADDRESS)
        self.error('INVALID_INPUT', lambda: pc.ProjectAttempt(replace(prepared, url=prepared.url + '&notes=altered')))
        self.no_dispatch()

    def test_optional_capabilities_and_area_recurrence_scheduling_are_independent(self):
        for enabled in (False, True):
            ops = operation_capabilities(WritePolicy(enabled))['operations']
            fields = ops['create.project_container_fields']
            self.assertEqual(fields['implementation'], 'supported')
            self.assertEqual(fields['acceptance'], 'live_verified')
            self.assertEqual(fields['evidence_scope'], 'tranche31_live')
            self.assertEqual(fields['execution_blockers'], [] if enabled else ['READ_ONLY'])
            self.assertEqual('PROJECT_AREA_UNVERIFIED', ops['create.project_container_area']['constraints']['optional_fields_blocker'])
            self.assertIn('RECURRENCE_UNSAFE', ops['existing.complete']['execution_blockers'])
            self.assertEqual(ops['create.scheduled']['execution_blockers'], [] if enabled else ['READ_ONLY'])
            self.assertEqual(len(ops), 75)

    def test_other_eighteen_tranche30_tool_contracts_are_byte_exact(self):
        from contract_fixture import before_tag_creation
        definitions = [d for d in before_tag_creation(TOOL_DEFINITIONS) if d['name'] not in {'things_create_project', 'things_create_area'}]
        self.assertEqual(len(definitions), 18)
        self.assertEqual(sha256(json.dumps(definitions, sort_keys=True).encode()).hexdigest(),
                         'e25e229adbac8dc533a79024c3c2aefc0adb6c3a41c2606073b8eb7e214a8fda')
