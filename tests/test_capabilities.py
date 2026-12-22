"""Capability claims checked against production contracts with synthetic task data."""

from dataclasses import replace
from copy import deepcopy
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.capabilities import operation_capabilities
from things3_everywhere.errors import BridgeError
from things3_everywhere.safety import WritePolicy
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import TOOL_DEFINITIONS, dispatch
from things3_everywhere import validation as v, workspace as w
from test_handoff import ManualAdapter
from test_service import FakeAdapter
from contract_fixture import resolved_constraints


def field_combinations():
    optional = {'notes': 'Synthetic 雪', 'tags': ['Example'], 'deadline': '2030-04-05'}
    for length in range(4):
        for names in combinations(optional, length):
            yield {'title': 'Synthetic', **{name: optional[name] for name in names}}


class CapabilityTests(unittest.TestCase):
    def setUp(self):
        self.model = operation_capabilities(WritePolicy(False))
        self.ops = self.model['operations']

    def test_every_public_tool_has_resolvable_operations(self):
        self.assertEqual(set(self.model['tools']), {t['name'] for t in TOOL_DEFINITIONS})
        for names in self.model['tools'].values():
            self.assertTrue(names)
            self.assertTrue(set(names) <= self.ops.keys())
        self.assertEqual(len(self.model['tools']), 35)

    def test_public_definitions_are_preserved_exactly(self):
        # exclude the authorized sort/batch additions and normalize tranche20 projections;
        # every pre-existing schema/default/description/annotation stays locked.
        definitions = deepcopy(TOOL_DEFINITIONS)
        definitions = [d for d in definitions if d['name'] not in {'things_get_tasks', 'things_show_item', 'things_get_selected_tasks'}]
        from test_scheduling import normalize_activation_definitions
        normalize_activation_definitions(definitions)
        originals = {
            'things_today': 'Read the actual Things Today list. Up to 100 tasks; has_more flags truncation.',
            'things_inbox': 'Read Things Inbox. Up to 100 tasks; has_more flags truncation.',
            'things_search': 'Search open task titles using Things AppleScript contains semantics. Does not search notes or Logbook; at most 100 results.',
            'things_get_task': 'Retrieve one ordinary task, including notes, by stable ID. Projects and areas require things_get_collection. Optional include_parent returns direct parent IDs without parent notes.',
        }
        for definition in definitions:
            if definition['name'] == 'things_query_tasks':
                self.assertEqual(definition['inputSchema']['properties'].pop('sort')['default'], 'stable_id_asc')
            if definition['name'] in originals:
                self.assertIn('Notes are fetched', definition['description'])
                definition['description'] = originals[definition['name']]
            if definition['name'] == 'things_get_task':
                self.assertEqual(definition['inputSchema']['properties'].pop('include_notes'),
                                 {'type': 'boolean', 'default': True})
        from contract_fixture import before_manual_clear
        definitions = before_manual_clear(definitions)
        digest = sha256(json.dumps(definitions, sort_keys=True).encode()).hexdigest()
        self.assertEqual(digest, '84823335845ceb6fb68d8578186b894b326529871666335ab81663fec229713d')

    def test_dimensions_are_bounded_and_independent(self):
        for name, descriptor in self.ops.items():
            with self.subTest(operation=name):
                self.assertIn(descriptor['implementation'], {
                    'supported', 'preview_only', 'blocked', 'unsupported', 'experimental_not_installed'})
                self.assertIn(descriptor['authorization'], {
                    'read_only', 'explicit_user_action', 'process_local_write_opt_in',
                    'blocked_regardless_of_write_policy', 'trusted_host_form_per_request'})
                self.assertIn(descriptor['acceptance'], {
                    'live_verified', 'synthetically_tested_only', 'implemented_live_unverified', 'not_implemented'})
                self.assertIs(type(descriptor['preview_supported']), bool)
                self.assertTrue(descriptor['evidence_scope'])
        self.assertIn('never_grants_authorization', self.model['permission_semantics'])
        self.assertEqual(self.model['unlisted_operations'], 'unsupported')

    def test_write_policy_only_changes_write_blockers(self):
        enabled = operation_capabilities(WritePolicy(True))
        for name, first in self.ops.items():
            second = enabled['operations'][name]
            self.assertEqual({k: val for k, val in first.items() if k != 'execution_blockers'},
                             {k: val for k, val in second.items() if k != 'execution_blockers'})
            self.assertNotIn('READ_ONLY', second['execution_blockers'])
            self.assertEqual([code for code in first['execution_blockers'] if code != 'READ_ONLY'],
                             second['execution_blockers'])

    def test_creation_combinations_match_preview_and_execution(self):
        for enabled in (False, True):
            ops = operation_capabilities(WritePolicy(enabled))['operations']
            for kind in ('builtin', 'project', 'area'):
                destination = {'kind': kind, 'id': 'Inbox' if kind == 'builtin' else 'synthetic-parent'}
                for fields in field_combinations():
                    with self.subTest(enabled=enabled, kind=kind, fields=list(fields)):
                        profile = 'inbox' if kind == 'builtin' else 'project' if kind == 'project' else (
                            'area_title' if set(fields) == {'title'} else 'area_optional')
                        descriptor = ops['create.' + profile]
                        constraints = resolved_constraints(ops, 'create.' + profile)
                        adapter = FakeAdapter(enabled=enabled)
                        service = ThingsService(adapter, WritePolicy(enabled))
                        preview = service.create_task(fields, destination=destination)
                        self.assertFalse(preview['mutated'])
                        self.assertEqual(adapter.writes, [])
                        self.assertEqual(preview['execution_blockers'], descriptor['execution_blockers'])
                        self.assertEqual(preview['creation_backend'], constraints['backend'])
                        self.assertEqual(preview['backend_limits']['notes_characters'],
                                         constraints['notes_characters'])
                        if not enabled or profile == 'area_optional':
                            with self.assertRaises(BridgeError) as caught:
                                service.create_task(fields, 'execute', destination)
                            self.assertEqual(caught.exception.code,
                                             'READ_ONLY' if not enabled else 'UNSUPPORTED_CREATION_COMBINATION')
                            self.assertEqual(adapter.writes, [])
                        else:
                            result = service.create_task(fields, 'execute', destination)
                            self.assertEqual(result['outcome'], 'verified')
                            self.assertEqual(len(adapter.writes), 1)

    def test_notes_limits_match_validation_at_boundaries(self):
        for kind, profile, maximum in (('builtin', 'inbox', 20000), ('project', 'project', 10000),
                                        ('area', 'area_optional', 10000)):
            destination = {'kind': kind, 'id': 'Inbox' if kind == 'builtin' else 'synthetic-parent'}
            self.assertEqual(resolved_constraints(self.ops, 'create.' + profile)['notes_characters'], maximum)
            v.creation_fields({'title': 'Synthetic', 'notes': '雪' * maximum}, destination)
            with self.assertRaises(BridgeError):
                v.creation_fields({'title': 'Synthetic', 'notes': '雪' * (maximum + 1)}, destination)

    def test_creation_does_not_claim_all_field_combinations_live_verified(self):
        for profile in ('inbox', 'project', 'area_title', 'area_optional'):
            self.assertFalse(resolved_constraints(self.ops, 'create.' + profile)['all_field_combinations_live_verified'])
        project = self.ops['create.project']
        self.assertEqual(project['acceptance'], 'live_verified')
        self.assertIn('one_combined_fields', project['evidence_scope'])
        self.assertIn('callback_stable_id', project['constraints']['verification'])
        for name in ('create.area_title', 'create.project_container_area'):
            self.assertEqual(self.ops[name]['acceptance'], 'live_verified')
            self.assertEqual(self.ops[name]['evidence_scope'], 'tranche32_title_only')
            self.assertEqual(self.ops[name]['execution_blockers'], ['READ_ONLY'])
        self.assertEqual(self.ops['create.area_optional']['implementation'], 'preview_only')

    def test_all_existing_edit_previews_and_recurrence_blocks_with_both_policies(self):
        fields_by_operation = {'rename': {'title': 'New'}, 'replace_notes': {'notes': 'New'},
                               'change_deadline': {'deadline': '2030-01-01'}, 'replace_tags': {'tags': []}}
        for enabled in (False, True):
            policy = WritePolicy(enabled)
            ops = operation_capabilities(policy)['operations']
            for operation in [*fields_by_operation, 'complete']:
                with self.subTest(enabled=enabled, operation=operation):
                    transport = Mock()
                    transport.call.side_effect = lambda op, payload: {
                        'row': ['synthetic-task', 'Synthetic', *([''] if payload.get('include_notes', True) else []), 'open', [], None]}
                    service = ThingsService(ThingsAppleScriptAdapter(policy, transport=transport), policy)
                    call = (lambda mode: service.complete_task('synthetic-task', mode)) if operation == 'complete' else (
                        lambda mode: service.update_task('synthetic-task', fields_by_operation[operation], mode))
                    preview = call('preview')
                    descriptor = ops['existing.' + operation]
                    self.assertEqual(preview['execution_blockers'], descriptor['execution_blockers'])
                    transport.reset_mock()
                    with self.assertRaises(BridgeError) as caught:
                        call('execute')
                    self.assertEqual(caught.exception.code, 'RECURRENCE_UNSAFE' if enabled else 'READ_ONLY')
                    self.assertEqual(transport.call.call_args_list,
                                     [unittest.mock.call('get', {'id': 'synthetic-task'})] if enabled else [])

    def test_production_adapter_rejects_claimed_nonrecurrence(self):
        policy = WritePolicy(True)
        transport = Mock()
        adapter = ThingsAppleScriptAdapter(policy, transport=transport)
        for call in (lambda: adapter.update_task('synthetic-task', {'title': 'New'}, execution='execute'),
                     lambda: adapter.complete_task('synthetic-task', execution='execute')):
            with self.assertRaises(BridgeError) as caught:
                call()
            self.assertEqual(caught.exception.code, 'RECURRENCE_UNSAFE')
        self.assertEqual(transport.mock_calls, [])

    def test_manual_handoffs_remain_available_under_disabled_writes(self):
        for operation, value in (('rename', 'New'), ('replace_notes', 'New'),
                                 ('change_deadline', '2030-01-01'), ('complete', None)):
            adapter = ManualAdapter()
            service = ThingsService(adapter, WritePolicy(False))
            proposal = service.prepare_manual_change('synthetic-a', operation, value)
            self.assertEqual(proposal['outcome'], 'prepared')
            field = {'rename': 'title', 'replace_notes': 'notes', 'change_deadline': 'deadline', 'complete': 'status'}[operation]
            adapter.tasks['synthetic-a'] = replace(adapter.tasks['synthetic-a'], **{
                field: 'completed' if operation == 'complete' else value})
            result = service.verify_manual_change(proposal['session_id'])
            self.assertEqual(result['outcome'], 'verified')
            self.assertFalse(result['mutated'])
            self.assertIn(operation, self.ops['manual.prepare']['constraints']['operations'])
            self.assertTrue(self.ops['existing.' + operation]['constraints']['manual_fallback'])
        self.assertFalse(self.ops['existing.replace_tags']['constraints']['manual_fallback'])

    def test_manual_and_automatic_cancel_have_separate_authorization(self):
        self.assertEqual(len(self.ops), 75)
        for step in ('prepare', 'reveal', 'verify'):
            descriptor = self.ops['manual.' + step]
            self.assertEqual(descriptor['constraints']['operations'],
                             ['rename', 'replace_notes', 'change_deadline', 'complete', 'clear_deadline', 'cancel', 'move'])
            self.assertEqual(descriptor['evidence_scope'], 'history_live_move_mocked')
            self.assertEqual(descriptor['authorization'], 'explicit_user_action' if step == 'reveal' else 'read_only')
        automatic = self.ops['existing.cancel']
        self.assertEqual(automatic['implementation'], 'supported')
        self.assertEqual(automatic['authorization'], 'process_local_write_opt_in')
        self.assertTrue(resolved_constraints(self.ops, 'existing.cancel')['eligibility_blocker_is_conditional'])

    def test_manual_reveal_requires_explicit_action_and_never_claims_auto_edit(self):
        hints = {tool['name']: tool['annotations'] for tool in TOOL_DEFINITIONS}
        self.assertEqual(hints['things_reveal_manual_change'], hints['things_show_item'])
        self.assertFalse(hints['things_reveal_manual_change']['readOnlyHint'])
        self.assertEqual(self.ops['manual.reveal']['authorization'], 'explicit_user_action')
        for step in ('prepare', 'reveal', 'verify'):
            constraints = self.ops['manual.' + step]['constraints']
            self.assertFalse(constraints['automatic_edit'])
            self.assertTrue(constraints['requires_human_edit'])
            self.assertEqual(constraints['workflow'], ['prepare', 'approved_reveal', 'human_edit', 'verify'])
            self.assertEqual(constraints['manual_tags'], 'deferred')

    def test_unsupported_operations_do_not_suppress_supported_reads(self):
        for operation in ('delete_areas_tags', 'checklist_writes', 'headings', 'recurrence_rules', 'manual_tags'):
            self.assertEqual(self.ops['unsupported.' + operation]['implementation'], 'unsupported')
            self.assertEqual(self.ops['unsupported.' + operation]['acceptance'], 'not_implemented')
        self.assertEqual(self.ops['read.today']['implementation'], 'supported')
        self.assertEqual(self.ops['create.project']['implementation'], 'supported')

    def test_legacy_limits_and_notes_semantics(self):
        for name in ('today', 'inbox', 'search'):
            constraints = self.ops['read.' + name]['constraints']
            self.assertEqual(constraints['max_results'], 100)
            self.assertEqual(constraints['default_limit'], 50)
            self.assertFalse(constraints['cursor'])
            self.assertFalse(constraints['notes_output_default'])
        self.assertEqual(self.ops['read.search']['constraints']['matching'], 'native_open_title_contains')
        self.assertEqual(self.ops['read.task']['constraints']['notes'], 'included_by_default_optional_source_projection')
        self.assertTrue(self.ops['read.task']['constraints']['notes_output_default'])

    def test_notes_search_limits_and_scope_match_request_contract(self):
        notes = self.ops['query.notes']['constraints']
        self.assertEqual((notes['candidate_cap'], notes['characters_per_note'], notes['utf8_byte_cap']),
                         (100, 20000, 524288))
        self.assertEqual(notes['matching'], 'case_sensitive_unicode_substring')
        self.assertTrue(notes['explicit_scope'])
        self.assertFalse(notes['notes_output_default'])
        self.assertEqual(notes['stage'], 'after_summary_filters_before_pagination')

    def test_lifecycle_descriptors_match_validation_and_reject_other_scopes(self):
        for status, date in (('completed', 'completion_date'), ('canceled', 'cancellation_date')):
            descriptor = self.ops['query.' + status + '_window']
            filters = {'status': status, status + '_from': '2030-01-01', status + '_before': '2030-01-02'}
            actual = w.history_value({'kind': 'builtin', 'id': 'Logbook'}, filters)
            self.assertEqual(actual['fields'], [descriptor['constraints']['projection']])
            self.assertEqual(actual['window']['field'], date)
            for scope in ({'kind': 'builtin', 'id': 'Today'}, {'kind': 'project', 'id': 'synthetic-parent'}):
                with self.assertRaises(BridgeError):
                    w.history_value(scope, filters)
            with self.assertRaises(BridgeError):
                w.history_value({'kind': 'builtin', 'id': 'Logbook'}, {**filters, 'status': 'open'})
            self.assertFalse(descriptor['constraints']['unlogged_completions_included'])
        self.assertEqual(self.ops['query.canceled_window']['evidence_scope'], 'exact_canceled_fixture_in_project_logbook_window')

    def test_historical_parent_and_projection_acceptance_are_narrow(self):
        parent = self.ops['query.historical_parents']
        self.assertEqual(parent['acceptance'], 'live_verified')
        self.assertEqual(parent['constraints']['scope'], 'explicit_logbook_only')
        self.assertFalse(parent['constraints']['direct_area_positive_live'])
        with self.assertRaises(BridgeError):
            w.history_value({'kind': 'builtin', 'id': 'Today'}, {'project_id': 'synthetic-parent'})
        projection = self.ops['query.lifecycle_projection']['constraints']
        self.assertTrue(projection['canceled_positive_live'])
        self.assertEqual(set(projection['fields']), {'completion_date', 'cancellation_date'})

    def test_pagination_limits_are_shared_and_nonatomic(self):
        for name in ('query_tasks', 'list_collections'):
            constraints = self.ops['pagination.' + name]['constraints']
            self.assertEqual((constraints['max_page_size'], constraints['scan_cap'], constraints['summary_byte_cap']),
                             (100, 500, 2000000))
            self.assertEqual((constraints['active_walks'], constraints['ttl_seconds']), (8, 300))
            self.assertIn('single_use_process_local', constraints['cursor'])
            self.assertIn('not_atomic_snapshot', constraints['continuation'])

    def test_area_is_implemented_without_positive_live_acceptance(self):
        self.assertEqual(self.ops['read.area']['implementation'], 'supported')
        self.assertEqual(self.ops['read.area']['acceptance'], 'implemented_live_unverified')
        self.assertEqual(self.ops['read.area']['constraints']['notes'], 'unsupported')
        self.assertEqual(self.ops['discover.collections']['constraints']['empty_result'], 'valid_data_not_unsupported')

    def test_tag_usage_history_is_limited_to_zero_match_controls(self):
        usage = self.ops['read.tag_usage']
        self.assertEqual(usage['acceptance'], 'live_verified')
        self.assertEqual(usage['evidence_scope'], 'registered_empty_inbox_and_project_zero_matches')
        self.assertFalse(usage['constraints']['global_complete'])

    def test_experiment_is_descriptive_only_not_installed(self):
        descriptor = self.ops['experimental.recurrence_inspector']
        self.assertEqual(descriptor['implementation'], 'experimental_not_installed')
        self.assertEqual(descriptor['authorization'], 'blocked_regardless_of_write_policy')
        constraints = descriptor['constraints']
        for key in ('installed', 'enabled_by_default', 'live_database_validated', 'edit_authorization'):
            self.assertFalse(constraints[key])
        self.assertEqual(constraints['wal_compatibility'], 'unresolved')

    def test_app_detection_does_not_change_implementation_or_acceptance(self):
        service = ThingsService(Mock())
        with patch('things3_everywhere.diagnostics.find_app', return_value=Path('/Synthetic.app')):
            present = service.server_info()
        with patch('things3_everywhere.diagnostics.find_app', side_effect=BridgeError('APP_NOT_FOUND', 'PRIVATE')):
            absent = service.server_info()
        self.assertEqual(present['capabilities'], absent['capabilities'])
        self.assertFalse(absent['things']['detected'])
        self.assertIn('not_performed', self.model['backend_probe'])

    def test_form_capabilities_follow_instance_without_enabling_legacy_writes(self):
        for enabled in (False, True):
            info = ThingsService(Mock(), approved_creation=enabled).server_info()
            self.assertFalse(info['writes_enabled'])
            self.assertIs(info['approved_creation']['enabled'], enabled)
            model = info['capabilities']['operation_capabilities']
            for name in model['tools']['things_create_task_approved']:
                self.assertEqual(model['operations'][name]['execution_blockers'],
                                 [] if enabled else ['APPROVAL_INTEGRATION_DISABLED'])
            self.assertEqual(model['operations']['create.inbox']['execution_blockers'], ['READ_ONLY'])
        self.assertIn('approved_creation.enabled=true', next(t['description'] for t in TOOL_DEFINITIONS
                      if t['name'] == 'things_create_task_approved'))

    def test_repeated_diagnostics_are_stable_fresh_values_without_adapter_activity(self):
        adapter = Mock()
        service = ThingsService(adapter)
        first = service.server_info()
        second = service.server_info()
        self.assertEqual(first['capabilities'], second['capabilities'])
        self.assertEqual(first['instance_id'], second['instance_id'])
        self.assertEqual(first['started_at'], second['started_at'])
        first['capabilities']['operation_capabilities']['operations'].clear()
        self.assertEqual(service.server_info()['capabilities'], second['capabilities'])
        self.assertEqual(adapter.mock_calls, [])

    def test_no_private_content_in_diagnostics_with_populated_session(self):
        service = ThingsService(ManualAdapter())
        proposal = service.prepare_manual_change('synthetic-a', 'replace_notes', 'PRIVATE_NEW_NOTES')
        with patch('things3_everywhere.diagnostics.find_app', return_value=Path('/PRIVATE/Things.app')):
            result, failed = dispatch(service, 'things_server_info', {})
        self.assertFalse(failed)
        encoded = json.dumps(result)
        for secret in ('PRIVATE', 'synthetic-a', 'Original notes', proposal['session_id'], str(Path.home())):
            self.assertNotIn(secret, encoded)
        # bloat guard, not a protocol limit: ~90% is the operation descriptors (64 in tranche37d.0,
        # ~36 KB). Raised from 40000 when things_permissions and existing.cancel were added, and
        # to 50000 with project, area and heading descriptors (73 descriptors).
        self.assertLess(len(encoded), 50000)

    def test_diagnostics_cannot_dispatch_transport_ui_url_or_mutation(self):
        transport = Mock()
        adapter = ThingsAppleScriptAdapter(WritePolicy(False), transport=transport)
        adapter.url_transport = Mock()
        with patch('things3_everywhere.diagnostics.find_app', return_value=Path('/Synthetic.app')):
            service = ThingsService(adapter)
            for _ in range(2):
                result, failed = dispatch(service, 'things_server_info', {})
                self.assertFalse(failed)
                self.assertFalse(result['writes_enabled'])
        self.assertEqual(transport.mock_calls, [])
        self.assertEqual(adapter.url_transport.mock_calls, [])
