import sys
import unittest

from project_summary_native_fixture import native_summary, native_active_membership


@unittest.skipUnless(sys.platform == 'darwin', 'AppleScript helper tests require macOS')
class NativeProjectSummaryTests(unittest.TestCase):
    def test_projected_active_ids_preserve_exact_unique_identity_guards(self):
        for ids, expected in (([], 'missing'), (['task-a'], 'verified'), (['task-a', 'task-a'], '7112'),
                              (['task-b'], '7105'), (['TASK-A'], '7105')):
            self.assertEqual(native_active_membership(ids), expected)

    def rows(self):
        return [['open-task', 'open', 'project-a', 'ordinary', 1, False, True],
                ['done-task', 'completed', 'project-a', 'ordinary', 1, False, True],
                ['canceled-task', 'canceled', 'project-a', 'ordinary', 1, False, True],
                ['logged-task', 'open', 'project-a', 'ordinary', 1, False, False],
                ['wrapper', 'open', 'NULL', 'project', 1, True, True]]

    def test_ordinary_statuses_wrappers_and_absent_active_membership(self):
        result = native_summary(self.rows())
        self.assertTrue(result['ok'], result)
        self.assertEqual([r[5] for r in result['evidence']], ['ordinary', 'ordinary', 'ordinary', 'inactive', 'project'])
        self.assertEqual([r[1] for r in result['evidence']][:3], ['open', 'completed', 'canceled'])
        self.assertEqual(result['evidence'][3][3], False)

    def test_empty_and_500_candidates(self):
        self.assertEqual(native_summary([])['evidence'], [])
        rows = [[f't-{i}', 'open', 'project-a', 'ordinary', 1, False, True] for i in range(500)]
        self.assertEqual(len(native_summary(rows)['evidence']), 500)

    def test_overflow_before_property_reads_and_aggregate_reserve(self):
        for remaining in (0, 4):
            result = native_summary(self.rows(), remaining=remaining)
            self.assertEqual(result['error_number'], 7111)
        rows = self.rows() * 101
        self.assertEqual(native_summary(rows)['error_number'], 7111)

    def test_changed_identity_status_parent_class_or_modification_fails_closed(self):
        for column in ('ids', 'statuses', 'parents', 'classes', 'dates'):
            self.assertEqual(native_summary(self.rows(), changed=column)['error_number'], 7114)

    def test_wrong_active_kind_parent_and_ambiguous_membership(self):
        self.assertEqual(native_summary(self.rows(), wrong_class=True)['error_number'], 7104)
        self.assertEqual(native_summary(self.rows(), parent='project-b')['error_number'], 7114)
        self.assertEqual(native_summary(self.rows(), active_matches=2)['error_number'], 7112)


if __name__ == '__main__':
    unittest.main()
