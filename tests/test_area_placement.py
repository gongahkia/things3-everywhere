"""Direct and inherited area relationships stay distinct; no native mutations."""
from copy import deepcopy
import unittest

from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.errors import BridgeError
from things3_everywhere import project_creation as pc


class AreaPlacementTests(unittest.TestCase):
    def test_direct_area_task_requires_one_raw_and_one_direct_membership(self):
        destination = {'kind': 'area', 'id': 'area-one'}
        correct = {'project_id': None, 'area_id': 'area-one', 'inbox': False, 'inbox_matches': 0,
                   'area_matches': 1, 'area_collection_matches': 1}
        ThingsAppleScriptAdapter.verify_creation_placement(destination, correct)
        for change in ({'project_id': 'project-one'}, {'area_id': None}, {'area_id': 'area-other'},
                       {'inbox_matches': 1}, {'inbox': True}, {'area_matches': 0}, {'area_matches': 2},
                       {'area_collection_matches': 0}, {'area_collection_matches': 2},
                       {'area_collection_matches': True}, {'area_collection_matches': '1'}):
            with self.subTest(change=change), self.assertRaises(BridgeError):
                ThingsAppleScriptAdapter.verify_creation_placement(destination, {**correct, **change})
        for key in correct:
            malformed = {k: v for k, v in correct.items() if k != key}
            with self.subTest(missing=key), self.assertRaises(BridgeError):
                ThingsAppleScriptAdapter.verify_creation_placement(destination, malformed)

    def test_project_area_verifier_preserves_direct_relationship_postcondition(self):
        request = {'fields': {'title': 'Synthetic project'}, 'area_id': 'area-one'}
        expected = pc.expected_properties(request)
        project = {'id': 'project-one', 'kind': 'project', 'membership': 'application_projects',
                   'class_code': 'tspt', 'typed_matches': 1, 'name': 'Synthetic project',
                   'notes': '', 'tags': [], 'deadline': None, 'status': 'open',
                   'area_id': 'area-one', 'child_count': 0, 'area_membership': {
                       'id': 'area-one', 'class_code': 'tsaa', 'typed_matches': 1, 'project_matches': 1,
                       'source': 'application_projects_direct_area_scan'}}
        pc.verify(project, expected)
        for area in (None, 'area-other'):
            with self.subTest(area=area), self.assertRaises(ValueError):
                pc.verify({**project, 'area_id': area}, expected)
        missing = deepcopy(project); missing.pop('area_id')
        with self.assertRaises(KeyError): pc.verify(missing, expected)
        self.assertEqual(pc.support_blockers(request), [])
        pc.require_support(request)
        optional = {**request, 'fields': {**request['fields'], 'notes': ''}}
        self.assertEqual(pc.support_blockers(optional), ['PROJECT_AREA_UNVERIFIED'])
        with self.assertRaises(BridgeError): pc.require_support(optional)

    def test_project_area_preflight_rejects_wrong_or_masquerading_parent(self):
        request = {'fields': {'title': 'Synthetic'}, 'area_id': 'area-one'}
        row = {'exact_name_matches': 0, 'unclassified_history_matches': 0, 'tags_verified': True,
               'area': {'kind': 'area', 'id': 'area-one', 'name': 'Synthetic area',
                        'class_code': 'tsaa', 'typed_matches': 1, 'membership': 'application_areas'},
               'duplicate_scope': 'application_projects_and_logbook'}
        pc.preflight_record({'preflight': row}, request)
        for area in (None, {'kind': 'project', 'id': 'area-one', 'name': 'Wrong kind'},
                     {'kind': 'area', 'id': 'other-area', 'name': 'Wrong area'}):
            with self.subTest(area=area), self.assertRaises(BridgeError):
                pc.preflight_record({'preflight': {**row, 'area': area}}, request)
