"""Positive categories are synthetic observer evidence, not a native classifier."""

from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from things3_everywhere.errors import BridgeError
from things3_everywhere.migration import Evidence, classify, native_evidence, plan_item, preview, summary
from workspace_fixture import WorkspaceFixture


class MigrationFixture(WorkspaceFixture):
    def __init__(self, count=3):
        super().__init__(count)
        for row in self.rows:
            row[5:7] = ['project-a', None]
        self.collection_calls = []

    def get_collection(self, kind, id, include_notes=False):
        assert include_notes is False
        self.collection_calls.append((kind, id))
        if kind == 'project' and id == 'project-a':
            return {'kind': kind, 'id': id, 'name': 'Synthetic Quotes', 'status': 'open', 'area_id': None}
        if kind == 'area' and id == 'area-a':
            return {'kind': kind, 'id': id, 'name': 'Synthetic Area'}
        raise BridgeError('NOT_FOUND', 'Synthetic missing container')


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.adapter = MigrationFixture()
        self.row = self.adapter.workspace_scan({'operation': 'tasks', 'scope': {'kind': 'project', 'id': 'project-a'}})[0]
        self.target = {'kind': 'area', 'id': 'area-a', 'availability': 'verified_existing'}
        self.parent = Evidence('project-a', 'non_repeating', 'synthetic_observer_only', 'verified', None)

    def evidence(self, category='non_repeating'):
        return Evidence(self.row['id'], category, 'synthetic_observer_only',
                        'unavailable' if category == 'unknown' else 'verified', 'project-a')

    def item(self, category='non_repeating', **kw):
        return plan_item(self.row, self.evidence(category), self.parent, self.target, **kw)

    def code(self, expected, fn):
        with self.assertRaises(BridgeError) as caught:
            fn()
        self.assertEqual(caught.exception.code, expected)

    def test_verified_nonrepeating_is_planning_eligible_but_never_write_authority(self):
        item = self.item(structure='verified_flat')
        self.assertTrue(item['recurrence']['eligible'])
        self.assertEqual(item['selection_status'], 'eligible')
        self.assertFalse(item['automatic_movement_permitted'])
        self.assertEqual(item['movement_blocker'], 'PREVIEW_ONLY')

    def test_template_and_generated_occurrence_are_distinct_and_skipped(self):
        for category in ('repeating_template', 'recurring_occurrence'):
            item = self.item(category, structure='verified_flat')
            self.assertEqual(item['recurrence']['classification'], category)
            self.assertEqual(item['count_category'], 'repeating')
            self.assertIn('RECURRENCE_UNSAFE', item['blocking_reasons'])

    def test_child_of_repeating_project_is_not_eligible_even_with_individual_none(self):
        self.parent = Evidence('project-a', 'repeating_template', 'synthetic_observer_only', 'verified', None)
        item = self.item(structure='verified_flat')
        self.assertEqual(item['recurrence']['classification'], 'repeating_project_member')
        self.assertFalse(item['recurrence']['eligible'])

    def test_unknown_task_or_parent_fails_closed(self):
        self.assertEqual(self.item('unknown')['count_category'], 'unknown')
        self.parent = native_evidence('project-a', None)
        self.assertEqual(self.item()['recurrence']['classification'], 'unknown')

    def test_mixed_scope_does_not_let_one_unsafe_task_block_independent_positive_evidence(self):
        items = []
        for index, category in enumerate(('non_repeating', 'repeating_template', 'recurring_occurrence', 'unknown')):
            self.row['id'] = f'mixed-{index}'
            items.append(self.item(category, structure='verified_flat'))
        self.row['id'] = 'mixed-unsupported'
        items.append(self.item(structure='unsupported'))
        self.assertEqual(summary(items), {'total_discovered': 5, 'eligible': 1, 'repeating': 2,
                                         'unknown': 1, 'other_unsupported': 1})
        self.assertTrue(all(not i['automatic_movement_permitted'] for i in items))

    def test_public_projection_never_proves_recurrence_from_dates_titles_or_claims(self):
        self.row.update(title='Non-repeating', deadline=None, activation_date=None, recurrence='none', is_repeating=False)
        e = native_evidence(self.row['id'], 'project-a')
        result = classify(self.row, e, native_evidence('project-a', None))
        self.assertEqual(result['classification'], 'unknown')
        self.assertEqual(result['availability'], 'unavailable')

    def test_evidence_identity_parent_or_availability_cannot_be_substituted(self):
        for e in (Evidence('other', 'non_repeating', 'fixture', 'verified', 'project-a'),
                  Evidence(self.row['id'], 'non_repeating', 'fixture', 'verified', 'other'),
                  Evidence(self.row['id'], 'non_repeating', 'fixture', 'unavailable', 'project-a'),
                  Evidence(self.row['id'], 'invalid', 'fixture', 'verified', 'project-a')):
            self.code('INVALID_RESPONSE', lambda: classify(self.row, e, self.parent))

    def test_missing_parent_evidence_is_not_nonrepeating(self):
        self.code('INVALID_RESPONSE', lambda: classify(self.row, self.evidence(), None))

    def test_unknown_or_unsupported_structure_is_not_empty_structure(self):
        for structure in ('unknown', 'unsupported'):
            item = self.item(structure=structure)
            self.assertEqual(item['selection_status'], 'skipped')
            self.assertEqual(item['count_category'], 'other_unsupported')
            self.assertIn('checklists_unobservable', item['structural_limitations'])

    def test_completed_canceled_and_closed_project_are_unsupported(self):
        for status in ('completed', 'canceled'):
            self.row['status'] = status
            self.assertIn('TASK_STATUS_UNSUPPORTED', self.item(structure='verified_flat')['blocking_reasons'])
        self.row['status'] = 'open'
        self.assertIn('SOURCE_PROJECT_STATUS_UNSUPPORTED', self.item(structure='verified_flat', source_status='completed')['blocking_reasons'])

    def test_non_task_identity_is_rejected(self):
        self.row['kind'] = 'project'
        self.code('ITEM_KIND_UNSUPPORTED', lambda: self.item())

    def test_native_preview_is_notes_free_and_every_task_unknown(self):
        self.adapter.workspace_notes = Mock(side_effect=AssertionError('Notes forbidden'))
        result = preview(self.adapter, 'project-a', 'area-a')
        self.assertEqual(result['counts']['unknown'], 3)
        self.assertEqual(result['counts']['eligible'], 0)
        self.assertTrue(result['coverage']['supported_scope_complete'])
        self.assertFalse(result['coverage']['complete_migration_inventory'])
        self.assertFalse(result['authorization_granted'])
        self.assertTrue(all(i['original_parent']['id'] == 'project-a' for i in result['tasks']))
        self.assertNotIn('Duplicate', json.dumps(result))
        self.adapter.workspace_notes.assert_not_called()

    def test_missing_destination_is_explicit_and_no_creation_or_discovery_occurs(self):
        result = preview(self.adapter, 'project-a')
        self.assertIsNone(result['destination']['id'])
        self.assertTrue(all('DESTINATION_UNRESOLVED' in i['blocking_reasons'] for i in result['tasks']))
        self.assertTrue(all(kind == 'project' for kind, id in self.adapter.collection_calls))

    def test_bad_input_fails_before_read(self):
        adapter = Mock()
        self.code('INVALID_INPUT', lambda: preview(adapter, 'Not a Things ID'))
        self.assertEqual(adapter.mock_calls, [])

    def test_duplicate_and_missing_task_identity_have_no_partial_preview(self):
        for rows, code in (([self.row, self.row], 'IDENTITY_CONFLICT'), ([{}], 'INVALID_RESPONSE')):
            self.adapter.workspace_scan = Mock(return_value=deepcopy(rows))
            self.code(code, lambda: preview(self.adapter, 'project-a'))

    def test_wrong_task_parent_or_collection_identity_is_rejected(self):
        self.adapter.workspace_scan = Mock(return_value=[{**self.row, 'project_id': 'other'}])
        self.code('IDENTITY_CONFLICT', lambda: preview(self.adapter, 'project-a'))
        self.adapter.get_collection = Mock(return_value={'kind': 'project', 'id': 'other'})
        self.code('IDENTITY_CONFLICT', lambda: preview(self.adapter, 'project-a'))

    def test_scope_change_between_reads_invalidates_whole_inventory(self):
        before = [self.row]
        after = [{**self.row, 'modification_stamp': 999}]
        self.adapter.workspace_scan = Mock(side_effect=[before, after])
        self.code('COLLECTION_CHANGED', lambda: preview(self.adapter, 'project-a'))

    def test_parent_metadata_change_between_reads_is_detected(self):
        original = self.adapter.get_collection('project', 'project-a')
        self.adapter.get_collection = Mock(side_effect=[original, {**original, 'status': 'completed'}])
        self.code('COLLECTION_CHANGED', lambda: preview(self.adapter, 'project-a'))

    def test_scan_limit_reports_incomplete_not_zero_tasks(self):
        self.adapter.workspace_scan = Mock(side_effect=BridgeError('SNAPSHOT_LIMIT', 'Synthetic cap'))
        result = preview(self.adapter, 'project-a')
        self.assertEqual(result['outcome'], 'incomplete')
        self.assertIsNone(result['counts'])
        self.assertEqual(result['tasks'], [])
        self.assertFalse(result['coverage']['supported_scope_complete'])

    def test_empty_bounded_scope_is_still_not_complete_migration_inventory(self):
        result = preview(MigrationFixture(0), 'project-a')
        self.assertEqual(result['counts']['total_discovered'], 0)
        self.assertFalse(result['coverage']['complete_migration_inventory'])

    def test_cli_forces_read_only_and_writes_private_artifact_without_overwrite(self):
        spec = importlib.util.spec_from_file_location('preview_migration', Path('scripts/preview_migration.py'))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'preview.json'
            with patch.object(sys, 'argv', ['preview_migration', '--source-project-id', 'project-a', '--output', str(path)]), \
                    patch.object(module, 'live_service', return_value=Mock(adapter=self.adapter)) as service, \
                    patch('builtins.print'):
                self.assertEqual(module.main(), 0)
                service.assert_called_once_with(read_only=True)
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                first = path.read_bytes()
                self.assertEqual(module.main(), 1)
                self.assertEqual(path.read_bytes(), first)


if __name__ == '__main__':
    unittest.main()
