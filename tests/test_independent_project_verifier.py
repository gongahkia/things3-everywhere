"""Exercise the real independent comparisons with synthetic public-property reads."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from applescript_test_support import requires_things_dictionary

from independent_project_fixture import FIELDS, OBSERVED, REQUEST, VERIFIER, area_observed, run_verifier, synthetic_source


@requires_things_dictionary
class IndependentProjectVerifierTests(unittest.TestCase):
    def reject(self, observed, key=None):
        result = run_verifier(observed=observed)
        self.assertIs(result['verified'], False)
        if key is not None:
            self.assertIs(result[key], False)
        return result

    def test_exact_content_identity_and_organization(self):
        result = run_verifier()
        self.assertIs(result['verified'], True)
        self.assertEqual(result['id'], REQUEST['project_id'])
        self.assertEqual(result['typed_matches'], 1)
        for key in ('typed_identity_verified', 'title_matches', 'notes_matches', 'tags_match',
                    'deadline_matches', 'status_open', 'area_matches'):
            self.assertIs(result[key], True)
        self.assertEqual(result['child_count'], 0)

    def test_unicode_multiline_and_empty_content(self):
        for title, notes in [('雪 🐢 & +', 'line 1\nline 2\r\n雪 é'), ('Exact', '')]:
            with self.subTest(title=title):
                request, observed = deepcopy(REQUEST), deepcopy(OBSERVED)
                request['fields'].update(title=title, notes=notes)
                observed.update(title=title, notes=notes)
                self.assertIs(run_verifier(request, observed)['verified'], True)

    def test_title_and_notes_mismatches_are_not_verified(self):
        for field in ('title', 'notes'):
            for value in ('wrong', '', FIELDS[field].swapcase()):
                with self.subTest(field=field, value=value):
                    self.reject({**OBSERVED, field: value}, field + '_matches')

    def test_unicode_normalization_is_not_silently_accepted(self):
        request = deepcopy(REQUEST)
        request['fields']['notes'] = 'é'
        result = run_verifier(request, {**OBSERVED, 'notes': 'é'})
        self.assertIs(result['notes_matches'], False)
        self.assertIs(result['verified'], False)

    def test_tags_are_an_exact_unordered_observed_set(self):
        self.assertIs(run_verifier(observed={**OBSERVED, 'tags': list(reversed(FIELDS['tags']))})['verified'], True)
        for tags in ([], ['Pending'], ['Other', '雪'], ['pending', '雪'],
                     ['Pending', '雪', 'Extra'], ['Pending', 'Pending'], ['雪', '雪']):
            with self.subTest(tags=tags):
                self.reject({**OBSERVED, 'tags': tags}, 'tags_match')

    def test_empty_observed_tags_require_empty_expected_tags(self):
        request = deepcopy(REQUEST)
        request['fields']['tags'] = []
        self.assertIs(run_verifier(request, {**OBSERVED, 'tags': []})['verified'], True)
        self.assertIs(run_verifier(request, OBSERVED)['verified'], False)

    def test_incorrect_and_missing_deadlines_fail(self):
        for deadline in ('2032-02-28', '2033-02-28', None):
            with self.subTest(deadline=deadline):
                self.reject({**OBSERVED, 'deadline': deadline}, 'deadline_matches')

    def test_missing_deadline_only_matches_omission(self):
        request = deepcopy(REQUEST)
        del request['fields']['deadline']
        self.assertIs(run_verifier(request, {**OBSERVED, 'deadline': None})['verified'], True)
        self.assertIs(run_verifier(request, OBSERVED)['verified'], False)

    def test_wrong_status(self):
        for status in ('completed', 'canceled'):
            with self.subTest(status=status):
                self.reject({**OBSERVED, 'status': status}, 'status_open')

    def test_wrong_id_and_typed_membership(self):
        for change, error in [({'id': 'wrong-id'}, 7105), ({'match_count': 0}, 7106),
                              ({'match_count': 2}, 7106)]:
            with self.subTest(change=change):
                result = self.reject({**OBSERVED, **change})
                self.assertEqual(result['error_number'], error)
                self.assertEqual(result['verification_stage'], 'typed_identity')
                self.assertNotIn('typed_identity_verified', result)

    def test_generic_task_wrapper_and_wrong_project_kind(self):
        for code in ('tstk', 'tslt', 'area', 'cobj'):
            with self.subTest(code=code):
                result = self.reject({**OBSERVED, 'class_code': code})
                self.assertEqual(result['error_number'], 7104)
                self.assertNotIn('typed_identity_verified', result)

    def test_unexpected_area_or_children(self):
        self.reject({**OBSERVED, 'area_id': 'unexpected-area'}, 'area_matches')
        for count in (1, 3):
            with self.subTest(count=count):
                result = self.reject({**OBSERVED, 'child_count': count})
                self.assertEqual(result['child_count'], count)

    def test_optional_expected_area_still_requires_exact_id(self):
        request = {**REQUEST, 'area_id': 'expected-area'}
        self.assertIs(run_verifier(request, area_observed())['verified'], True)
        self.assertIs(run_verifier(request, {**area_observed(), 'area_id': 'wrong-area'})['verified'], False)

    def test_area_title_only_defaults_and_second_membership_read(self):
        request = {'project_id': REQUEST['project_id'], 'fields': {'title': FIELDS['title']}, 'area_id': 'expected-area'}
        observed = {**area_observed(), 'notes': '', 'tags': [], 'deadline': None}
        result = run_verifier(request, observed)
        self.assertTrue(result['verified'])
        self.assertEqual(result['area_project_matches'], 1)
        self.assertEqual(result['area_class_code'], 'tsaa')
        self.assertEqual(result['area_typed_matches'], 1)
        self.assertEqual(result['area_membership_source'], 'application_projects_direct_area_scan')

    def test_area_identity_requires_unique_actual_tsaa_and_exact_id(self):
        request = {**REQUEST, 'area_id': 'expected-area'}
        for change in ({'area_match_count': 0}, {'area_match_count': 2},
                       {'area_class_code': 'tspt'}, {'area_identity_id': 'another-area'}):
            with self.subTest(change=change):
                result = run_verifier(request, {**area_observed(), **change})
                self.assertFalse(result['verified'])
                self.assertEqual(result['verification_stage'], 'area_membership_read')

    def test_area_property_alone_cannot_substitute_for_membership(self):
        request = {**REQUEST, 'area_id': 'expected-area'}
        for area in (None, 'other-area'):
            observed = area_observed()
            observed['area_projects'][0]['area_id'] = area
            result = run_verifier(request, observed)
            self.assertTrue(result['area_matches'])
            self.assertEqual(result['area_project_matches'], 0)
            self.assertFalse(result['verified'])

    def test_area_membership_duplicates_wrappers_and_wrong_parents_fail(self):
        request = {**REQUEST, 'area_id': 'expected-area'}
        for change in ('duplicate', 'task', 'parent_kind'):
            observed = area_observed()
            if change == 'duplicate': observed['area_projects'] *= 2
            elif change == 'task': observed['area_projects'][0]['class_code'] = 'tstk'
            else: observed['area_projects'][0]['area_class_code'] = 'tspt'
            with self.subTest(change=change):
                self.assertFalse(run_verifier(request, observed)['verified'])

    def test_unavailable_area_membership_read_fails_without_defaults(self):
        request = {**REQUEST, 'area_id': 'expected-area'}
        for key in ('area_projects', 'area_match_count', 'area_class_code', 'area_identity_id'):
            observed = area_observed()
            del observed[key]
            result = run_verifier(request, observed)
            self.assertFalse(result['verified'])
            self.assertEqual(result['verification_stage'], 'area_membership_read')

    def test_area_input_never_accepts_null_invalid_id_or_name(self):
        for area in (None, 'bad/id', '', 'An Area Name'):
            result = run_verifier({**REQUEST, 'area_id': area}, area_observed())
            self.assertFalse(result['verified'])
            self.assertEqual(result['verification_stage'], 'input')

    def test_area_inherited_tags_and_children_still_fail(self):
        request = {'project_id': REQUEST['project_id'], 'fields': {'title': FIELDS['title']}, 'area_id': 'expected-area'}
        base = {**area_observed(), 'notes': '', 'tags': [], 'deadline': None}
        for change in ({'tags': ['Inherited']}, {'child_count': 1}, {'notes': 'Unexpected'}, {'deadline': '2032-02-29'}):
            with self.subTest(change=change):
                self.assertFalse(run_verifier(request, {**base, **change})['verified'])

    def test_unavailable_property_reads_are_not_empty_defaults(self):
        stages = {'title': 'title_read', 'notes': 'notes_read', 'tags': 'tags_read',
                  'deadline': 'deadline_read', 'status': 'status_read',
                  'area_id': 'area_read', 'child_count': 'child_count_read'}
        for key, stage in stages.items():
            with self.subTest(property=key):
                observed = deepcopy(OBSERVED)
                del observed[key]
                result = self.reject(observed)
                self.assertEqual(result['error_number'], -1728)
                self.assertEqual(result['verification_stage'], stage)

    def test_apple_event_failures_keep_exact_stage_and_never_verify(self):
        for key, stage in [('title', 'title_read'), ('notes', 'notes_read'), ('tags', 'tags_read'),
                           ('deadline', 'deadline_read'), ('status', 'status_read'),
                           ('area_id', 'area_read'), ('child_count', 'child_count_read')]:
            for code in (-1708, -1712):
                with self.subTest(property=key, code=code):
                    result = self.reject({**OBSERVED, 'failures': {key: code}})
                    self.assertEqual(result['error_number'], code)
                    self.assertEqual(result['verification_stage'], stage)

    def test_malformed_property_values_do_not_verify(self):
        for key, value in [('title', 123), ('notes', []), ('tags', 'not-a-tag-list'),
                           ('deadline', {'invalid': True}), ('child_count', {'invalid': True})]:
            with self.subTest(property=key):
                self.reject({**OBSERVED, key: value})

    def test_malformed_input_is_rejected_before_property_reads(self):
        for raw in (b'{', b'[]', b'null', b'{}', b'{"request":null}',
                    json.dumps({'request': {'project_id': 'bad/id', 'fields': FIELDS}}).encode()):
            with self.subTest(raw=raw):
                result = run_verifier(raw=raw)
                self.assertIs(result['verified'], False)
                self.assertEqual(result['verification_stage'], 'input')
                self.assertNotIn('id', result)

    def test_compiles_without_executing(self):
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run(['/usr/bin/osacompile', '-o', str(Path(directory) / 'verifier.scpt'),
                str(VERIFIER)], capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr.decode())


class IndependentProjectVerifierSourceTests(unittest.TestCase):
    def test_synthetic_runner_cannot_send_things_events(self):
        source = synthetic_source()
        self.assertNotIn('tell application', source)
        self.assertNotIn('projects whose', source)
        for command in ('open location', 'activate', 'make new', 'delete ', 'set properties'):
            self.assertNotIn(command, source)
