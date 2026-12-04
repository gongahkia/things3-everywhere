"""The actual native reverse-membership scan uses synthetic property reads only."""
import sys
import unittest

from independent_project_fixture import area_observed
from project_area_native_fixture import observe, synthetic_source


@unittest.skipUnless(sys.platform == 'darwin', 'Requires AppleScript and Foundation')
class NativeProjectAreaTests(unittest.TestCase):
    def test_correct_typed_area_and_one_reverse_project_membership(self):
        result = observe(area_observed())
        self.assertEqual(result['membership'], {'id': 'expected-area', 'class_code': 'tsaa', 'typed_matches': 1,
            'project_matches': 1, 'source': 'application_projects_direct_area_scan'})
        self.assertEqual(result['area_reads'], 2)

    def test_missing_or_wrong_area_and_duplicate_identity_fail(self):
        for change in ({'area_match_count': 0}, {'area_match_count': 2}, {'area_class_code': 'tspt'},
                       {'area_identity_id': 'another-area'}):
            with self.subTest(change=change):
                self.assertIn('error_number', observe({**area_observed(), **change}))

    def test_project_only_in_another_area_or_unfiled_is_not_a_member(self):
        for area in (None, 'another-area'):
            value = area_observed()
            value['area_projects'][0]['area_id'] = area
            self.assertEqual(observe(value)['membership']['project_matches'], 0)

    def test_missing_project_and_unrelated_project_not_a_match(self):
        value = area_observed()
        value['area_projects'] = []
        self.assertEqual(observe(value)['membership']['project_matches'], 0)
        value['area_projects'] = [{'id': 'other-project', 'class_code': 'tspt', 'area_id': 'expected-area', 'area_class_code': 'tsaa'}]
        self.assertEqual(observe(value)['membership']['project_matches'], 0)

    def test_duplicate_project_identity_and_ordinary_task_fail(self):
        value = area_observed()
        value['area_projects'] *= 2
        self.assertEqual(observe(value)['error_number'], 7106)
        value = area_observed()
        value['area_projects'][0]['class_code'] = 'tstk'
        self.assertEqual(observe(value)['error_number'], 7104)

    def test_parent_masquerading_as_area_fails(self):
        value = area_observed()
        value['area_projects'][0]['area_class_code'] = 'tspt'
        self.assertEqual(observe(value)['error_number'], 7104)

    def test_unavailable_membership_never_becomes_zero(self):
        value = area_observed()
        del value['area_projects']
        self.assertEqual(observe(value)['error_number'], -1728)
        value = area_observed()
        del value['area_projects'][0]['area_id']
        self.assertEqual(observe(value)['error_number'], -1728)

    def test_area_disappearing_during_scan_is_not_verified(self):
        result = observe({**area_observed(), 'area_disappears': True})
        self.assertEqual(result['error_number'], 7115)
        self.assertNotIn('membership', result)

    def test_scan_budget_and_no_application_events(self):
        value = area_observed()
        value['area_projects'] *= 501
        self.assertEqual(observe(value)['error_number'], 7113)
        for command in ('tell application', 'open location', 'make new', 'delete ', 'activate'):
            self.assertNotIn(command, synthetic_source())
