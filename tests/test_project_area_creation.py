"""Title-only Area projects use synthetic reads, callbacks and dispatches only."""
from copy import deepcopy
from dataclasses import replace
from itertools import combinations
import json
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from things3_everywhere import project_creation as pc
from things3_everywhere.errors import BridgeError
from things3_everywhere.safety import WritePolicy
from things3_everywhere.service import ThingsService
from things3_everywhere.url_creation import CallbackAddress
from project_container_fixture import ProjectFixture


FIELDS = {'title': 'Synthetic Area project 雪 & + ? # % é'}
AREA = 'area-one'
ADDRESS = CallbackAddress(54321, 'a' * 64)


class ProjectAreaCreationTests(unittest.TestCase):
    def setUp(self):
        for name in ('socket.socket', 'subprocess.run'):
            guard = patch(name, side_effect=AssertionError('Real execution I/O forbidden'))
            guard.start()
            self.addCleanup(guard.stop)
        self.reset()

    def reset(self, enabled=True):
        self.fixture = ProjectFixture(enabled)
        with patch('things3_everywhere.diagnostics.revision', return_value=None):
            self.service = ThingsService(self.fixture.adapter, self.fixture.policy)

    def create(self, execution='preview', fields=None, area_id=AREA):
        return self.service.create_project(deepcopy(FIELDS if fields is None else fields), execution, area_id)

    def error(self, code, action):
        with self.assertRaises(BridgeError) as caught:
            action()
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def no_dispatch(self):
        self.assertEqual(self.fixture.url.sends, [])

    def unverified(self, change):
        self.fixture.after_dispatch = change
        error = self.error('WRITE_UNVERIFIED', lambda: self.create('execute'))
        self.assertEqual(error.outcome, 'accepted_unverified')
        self.assertEqual(error.affected_id, 'created-one')
        self.assertEqual(len(self.fixture.url.sends), 1)
        self.assertTrue(all(server.closed for server in self.fixture.url.servers))
        self.assertEqual([op for op, _ in self.fixture.calls], ['prepare_project'] * 3 + ['inspect_project'])
        return error

    def test_preview_exact_typed_area_defaults_and_no_receiver(self):
        self.reset(False)
        result = self.create()
        self.assertEqual(result['normalized_request'], {'fields': FIELDS, 'area_id': AREA})
        self.assertEqual(result['execution_blockers'], ['READ_ONLY'])
        self.assertTrue(result['supported_for_execution'])
        self.assertFalse(result['mutated'])
        self.assertEqual(result['preflight']['area']['class_code'], 'tsaa')
        self.assertEqual(result['preflight']['area']['typed_matches'], 1)
        self.assertEqual(result['expected_properties'], {'title': FIELDS['title'], 'notes': '', 'tags': [],
            'deadline': None, 'status': 'open', 'area_id': AREA, 'child_count': 0})
        self.assertIn('one_reverse_project_membership', result['verification_requirements'])
        self.assertEqual(self.fixture.url.binds, [])
        self.no_dispatch()

    def test_title_only_execute_exact_url_and_membership(self):
        result = self.create('execute')
        self.assertEqual(result['outcome'], 'verified')
        self.assertEqual(result['project']['area_id'], AREA)
        self.assertEqual(result['project']['area_membership']['project_matches'], 1)
        self.assertTrue(result['content_verified'] and result['destination_verified'])
        self.assertEqual(len(self.fixture.url.sends), 1)
        url = urlsplit(json.loads(self.fixture.url.sends[0][1]['input'])['url'])
        parameters = parse_qs(url.query)
        self.assertEqual((url.scheme, url.path), ('things', '/add-project'))
        self.assertEqual(set(parameters), {'title', 'area-id', 'x-success', 'x-error', 'x-cancel'})
        self.assertEqual(parameters['area-id'], [AREA])
        self.assertEqual(parameters['title'], [FIELDS['title']])
        self.assertNotIn('Synthetic area', url.query)
        self.assertEqual(self.fixture.calls[-1], ('inspect_project', {'id': 'created-one', 'area_id': AREA}))

    def test_optional_area_fields_every_subset_and_explicit_empties_stay_blocked(self):
        additions = {'notes': '', 'tags': [], 'deadline': '2032-02-29'}
        for count in range(1, 4):
            for keys in combinations(additions, count):
                with self.subTest(keys=keys):
                    fields = {**FIELDS, **{key: additions[key] for key in keys}}
                    result = self.create(fields=fields)
                    self.assertEqual(result['normalized_request']['fields'], fields)
                    self.assertFalse(result['supported_for_execution'])
                    self.assertEqual(result['execution_blockers'], ['PROJECT_AREA_UNVERIFIED'])
                    self.error('UNSUPPORTED_CREATION_COMBINATION', lambda: self.create('execute', fields))
        self.assertEqual(self.fixture.url.binds, [])
        self.no_dispatch()

    def test_readonly_stops_before_destination_reads(self):
        self.reset(False)
        self.error('READ_ONLY', lambda: self.create('execute'))
        self.assertEqual(self.fixture.calls, [])
        self.no_dispatch()

    def test_missing_area_and_invalid_id_do_not_fall_back(self):
        for id, code in [('missing-area', 'NOT_FOUND'), ('bad/id', 'INVALID_INPUT'), ('', 'INVALID_INPUT')]:
            self.error(code, lambda: self.create('execute', area_id=id))
        self.assertEqual(self.fixture.url.binds, [])
        self.no_dispatch()

    def test_wrong_kind_and_duplicate_area_evidence_fail_before_bind(self):
        original = self.fixture.call
        for change in ({'kind': 'project'}, {'kind': 'task'}, {'class_code': 'tspt'},
                       {'class_code': 'tstk'}, {'typed_matches': 0}, {'typed_matches': 2},
                       {'typed_matches': True}, {'id': 'another-area'}, {'membership': 'application_projects'}):
            def call(operation, request):
                response = original(operation, request)
                if operation == 'prepare_project': response['preflight']['area'].update(change)
                return response
            self.fixture.call = call
            self.error('INVALID_RESPONSE', lambda: self.create('execute'))
        self.assertEqual(self.fixture.url.binds, [])
        self.no_dispatch()

    def test_area_disappears_on_last_preflight_no_dispatch_and_receiver_closed(self):
        original = self.fixture.adapter.prepare_project
        calls = 0
        def prepare(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 3: raise BridgeError('NOT_FOUND', 'Synthetic Area disappeared.')
            return original(*args, **kwargs)
        self.fixture.adapter.prepare_project = self.fixture.backend.validate_destination = prepare
        self.error('NOT_FOUND', lambda: self.create('execute'))
        self.no_dispatch()
        self.assertTrue(self.fixture.url.servers[0].closed)

    def test_duplicate_project_title_stops_before_bind(self):
        self.fixture.duplicates = 1
        self.error('PROJECT_NAME_EXISTS', lambda: self.create('execute'))
        self.assertEqual(self.fixture.url.binds, [])
        self.no_dispatch()

    def test_wrong_missing_and_changed_direct_parent_are_unverified(self):
        for area in (None, 'another-area'):
            self.reset()
            error = self.unverified(lambda f: f.project.update(area_id=area))
            self.assertTrue(error.content_verified)
            self.assertFalse(error.destination_verified)

    def test_missing_or_disagreeing_reverse_membership_is_unverified(self):
        for change in ({'project_matches': 0}, {'project_matches': 2}, {'id': 'another-area'},
                       {'typed_matches': 2}, {'class_code': 'tspt'}, {'source': 'title_search'},
                       {'project_matches': True}, {'project_matches': None}):
            self.reset()
            evidence = {'id': AREA, 'class_code': 'tsaa', 'typed_matches': 1, 'project_matches': 1,
                        'source': 'application_projects_direct_area_scan', **change}
            self.unverified(lambda f: f.response.update(area_membership=evidence))

    def test_unavailable_or_malformed_reverse_evidence_never_means_zero(self):
        for value in (None, [], {}, {'project_matches': 1}):
            self.reset()
            self.unverified(lambda f: f.response.update(area_membership=value))

    def test_returned_id_and_project_class_cannot_be_substituted(self):
        for change in ({'id': 'other-id'}, {'kind': 'task'}):
            self.reset()
            self.unverified(lambda f: f.project.update(change))
        for code in ('tstk', 'tslt', 'tsaa'):
            self.reset()
            self.unverified(lambda f: f.response.update(class_code=code))

    def test_children_and_unexpected_observed_tags_fail_without_repairs(self):
        self.unverified(lambda f: f.response.update(child_count=1))
        self.reset()
        self.unverified(lambda f: f.project.update(tags=['Inherited']))

    def test_missing_native_membership_property_keeps_callback_id(self):
        self.fixture.override = BridgeError('PROPERTY_UNAVAILABLE', 'Synthetic unsupported membership.')
        error = self.error('WRITE_UNVERIFIED', lambda: self.create('execute'))
        self.assertEqual(error.affected_id, 'created-one')
        self.assertEqual(error.outcome, 'accepted_unverified')
        self.assertEqual(len(self.fixture.url.sends), 1)

    def test_timeout_and_dispatch_uncertainty_stop_without_inspection_or_retry(self):
        self.fixture.url.event = 'timeout'
        self.assertEqual(self.error('WRITE_UNCERTAIN', lambda: self.create('execute')).outcome, 'unknown')
        self.assertEqual(len(self.fixture.url.sends), 1)
        self.assertNotIn('inspect_project', [op for op, _ in self.fixture.calls])
        self.reset()
        self.fixture.url.send_error = TimeoutError('Synthetic dispatch uncertainty')
        self.assertEqual(self.error('WRITE_UNCERTAIN', lambda: self.create('execute')).outcome, 'unknown')
        self.assertEqual(len(self.fixture.url.sends), 1)

    def test_wrong_callback_id_never_falls_back_to_project_name(self):
        self.fixture.url.ids = 'wrong-valid-id'
        error = self.error('WRITE_UNVERIFIED', lambda: self.create('execute'))
        self.assertEqual(error.affected_id, 'wrong-valid-id')
        self.assertEqual(self.fixture.calls[-1][1], {'id': 'wrong-valid-id', 'area_id': AREA})
        self.assertEqual(len(self.fixture.url.sends), 1)

    def test_conflicting_correlated_ids_and_consumed_attempt_no_retry(self):
        attempt = pc.ProjectAttempt(pc.prepare_project_add(FIELDS, AREA, ADDRESS), WritePolicy(True))
        sender = Mock()
        attempt.dispatch_once(sender, execution='execute')
        attempt.receive(ADDRESS.path('success') + '?x-things-id=first', ADDRESS.authority)
        attempt.receive(ADDRESS.path('success') + '?x-things-id=other', ADDRESS.authority)
        self.assertEqual(attempt.result.event, 'conflicting_callback')
        self.assertEqual(attempt.result.task_id, 'first')
        self.error('REQUEST_CONSUMED', lambda: attempt.dispatch_once(sender, execution='execute'))
        sender.assert_called_once()

    def test_noncanonical_or_optional_area_url_cannot_dispatch(self):
        prepared = pc.prepare_project_add(FIELDS, AREA, ADDRESS)
        self.error('INVALID_INPUT', lambda: pc.ProjectAttempt(replace(prepared, url=prepared.url.replace('area-id', 'area')), WritePolicy(True)))
        attempt = pc.ProjectAttempt(pc.prepare_project_add({**FIELDS, 'notes': ''}, AREA, ADDRESS), WritePolicy(True))
        self.error('UNSUPPORTED_CREATION_COMBINATION', lambda: attempt.dispatch_once(Mock(), execution='execute'))
        self.no_dispatch()

    def test_no_area_creation_move_or_other_mutation_operations(self):
        self.create('execute')
        self.assertEqual({op for op, _ in self.fixture.calls}, {'prepare_project', 'inspect_project'})
        self.assertEqual(len(self.fixture.url.sends), 1)
