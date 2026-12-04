"""Run the independent checker's actual pure AppleScript guards without Things."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

from applescript_test_support import app_free_handlers

SCRIPT = Path('scripts/check_created_project_task.applescript')


@unittest.skipUnless(sys.platform == 'darwin', 'AppleScript checks require macOS')
class IndependentCreationIdentityTests(unittest.TestCase):
    def run_probes(self, probes):
        helpers = app_free_handlers(SCRIPT.read_text(), 'requireIndependentIdentity', 'requireIndependentPlacement')
        script = helpers + '''
on run
    set outcomes to {}
    repeat with probe in {''' + ', '.join(probes) + '''}
        try
            my requireIndependentIdentity(item 1 of probe, item 2 of probe, "synthetic-task", item 3 of probe, item 4 of probe)
            my requireIndependentPlacement(item 5 of probe, "synthetic-project", item 6 of probe, item 7 of probe)
            set end of outcomes to 0
        on error number codeValue
            set end of outcomes to codeValue
        end try
    end repeat
    set encoded to current application's NSJSONSerialization's dataWithJSONObject:outcomes options:0 |error|:(missing value)
    return (current application's NSString's alloc()'s initWithData:encoded encoding:4) as text
end run
'''
        run = subprocess.run(['/usr/bin/osascript', '-e', script], capture_output=True, timeout=10)
        self.assertEqual(run.returncode, 0, 'Synthetic independent guards failed')
        return json.loads(run.stdout)

    def probe(self, kind='«class tstk»', id='"synthetic-task"', count=1,
              project='false', parent='"synthetic-project"', members=1, inbox=0):
        return '{' + ', '.join((kind, id, str(count), project, parent, str(members), str(inbox))) + '}'

    def test_ordinary_to_do(self):
        self.assertEqual(self.run_probes([self.probe()]), [0])

    def test_ordinary_selected_to_do(self):
        self.assertEqual(self.run_probes([self.probe(kind='«class tslt»')]), [0])

    def test_projects_wrapped_as_to_dos_are_excluded(self):
        probes = [self.probe(kind=kind, project='true')
                  for kind in ('«class tstk»', '«class tslt»', '«class tspt»')]
        self.assertEqual(self.run_probes(probes), [7104]*3)

    def test_unsupported_classes_and_class_name_strings_rejected(self):
        probes = [self.probe(kind=kind) for kind in
                  ('«class tspt»', '«class tsaa»', '«class zzzz»', 'missing value', '"selected to do"')]
        self.assertEqual(self.run_probes(probes), [7104]*5)

    def test_mismatched_and_case_different_stable_ids(self):
        self.assertEqual(self.run_probes([self.probe(id='"another-task"'),
                                         self.probe(id='"Synthetic-task"')]), [7105, 7105])

    def test_typed_collection_membership_must_be_unique(self):
        self.assertEqual(self.run_probes([self.probe(count=0), self.probe(count=2)]), [7106, 7106])

    def test_project_membership_must_be_exactly_one(self):
        self.assertEqual(self.run_probes([self.probe(members=0), self.probe(members=2)]), [7203, 7203])

    def test_correct_class_does_not_accept_wrong_destination_or_inbox(self):
        probes = [self.probe(kind=kind, **change) for kind in ('«class tstk»', '«class tslt»')
                  for change in ({'parent': '"other-project"'}, {'parent': 'missing value'},
                                 {'parent': '"Synthetic-project"'}, {'inbox': 1})]
        self.assertEqual(self.run_probes(probes), [7203]*8)

    def test_original_literal_comparison_would_reject_selected_class(self):
        run = subprocess.run(['/usr/bin/osascript', '-e',
                              'return {«class tstk» is «class tstk», «class tslt» is «class tstk»}'],
                             capture_output=True, timeout=10)
        self.assertEqual(run.returncode, 0)
        self.assertEqual(run.stdout.strip(), b'true, false')

    def helper_results(self, expression, setup=""):
        helpers = app_free_handlers(SCRIPT.read_text(), 'exactText', 'containsExactTag',
                                    'exactTagSet', 'independentDateText', 'exactDeadline')
        source = helpers + "\non run\n" + setup + "\n    set result to " + expression + """
    set encoded to current application's NSJSONSerialization's dataWithJSONObject:result options:0 |error|:(missing value)
    return (current application's NSString's alloc()'s initWithData:encoded encoding:4) as text
end run
"""
        run = subprocess.run(['/usr/bin/osascript', '-e', source], capture_output=True, timeout=10)
        self.assertEqual(run.returncode, 0, 'Synthetic content helper failed')
        return json.loads(run.stdout)

    def test_notes_and_titles_compare_exact_bytes_without_normalization(self):
        values = self.helper_results('{my exactText("雪" & linefeed & "100% &", "雪" & linefeed & "100% &"), '
                                     'my exactText("a" & linefeed & "b", "a" & return & "b"), '
                                     'my exactText("é", "e" & character id 769), my exactText("T", "t")}')
        self.assertEqual(values, [True, False, False, False])

    def test_observed_tag_sets_are_exact_and_order_independent(self):
        values = self.helper_results('{my exactTagSet({"Existing", "雪"}, {"雪", "Existing"}), '
                                     'my exactTagSet({}, {}), my exactTagSet({"Existing", "Inherited"}, {"Existing"}), '
                                     'my exactTagSet({"Existing"}, {"existing"}), my exactTagSet({}, {"Existing"}), '
                                     'my exactTagSet({"é"}, {"e" & character id 769})}')
        self.assertEqual(values, [True, True, False, False, False, False])

    def test_date_only_deadline_or_confirmed_absence_must_match(self):
        values = self.helper_results('{my exactDeadline(missing value, missing value), '
                                     'my exactDeadline(missing value, "2032-02-29"), '
                                     'my exactDeadline("2032-02-29", missing value), '
                                     'my exactDeadline("2032-02-29", "2032-02-29"), '
                                     'my exactDeadline("2032-03-01", "2032-02-29")}')
        self.assertEqual(values, [True, False, False, True, False])
        calendar = self.helper_results('{my exactText(my independentDateText(probeDate), "2032-02-29"), '
                                       'my independentDateText(missing value) is missing value}',
                                       "set probeDate to current date\nset day of probeDate to 1\n"
                                       "set year of probeDate to 2032\nset month of probeDate to 2\n"
                                       "set day of probeDate to 29\nset time of probeDate to 86399")
        self.assertEqual(calendar, [True, True])

    def test_tag_resolution_rechecks_exact_returned_name(self):
        production = Path('src/things3_everywhere/things.applescript').read_text()
        helper = production[production.index('on requireCreationTagName'):production.index('end requireCreationTagName')+len('end requireCreationTagName')]
        source = 'use framework "Foundation"\n' + helper + """
on run
    set outcomes to {}
    repeat with probe in {{"Existing", "Existing"}, {"existing", "Existing"}, {"é", "e" & character id 769}}
        try
            my requireCreationTagName(item 1 of probe, item 2 of probe)
            set end of outcomes to 0
        on error number codeValue
            set end of outcomes to codeValue
        end try
    end repeat
    set encoded to current application's NSJSONSerialization's dataWithJSONObject:outcomes options:0 |error|:(missing value)
    return (current application's NSString's alloc()'s initWithData:encoded encoding:4) as text
end run
"""
        run = subprocess.run(['/usr/bin/osascript', '-e', source], capture_output=True, timeout=10)
        self.assertEqual(run.returncode, 0)
        self.assertEqual(json.loads(run.stdout), [0, 7102, 7102])

    def test_checker_expected_fields_parse_without_any_things_lookup(self):
        source = SCRIPT.read_text()
        prefix = source.split('        with timeout of 15 seconds')[0]
        suffix = source[source.rindex('    on error number codeValue'):]
        probe = prefix + """
        response's setObject:expectedNotes forKey:"notes"
        response's setObject:(current application's NSArray's arrayWithArray:expectedTags) forKey:"tags"
        if expectedDeadline is missing value then
            response's setObject:(current application's NSNull's |null|()) forKey:"deadline"
        else
            response's setObject:expectedDeadline forKey:"deadline"
        end if
        response's setObject:true forKey:"verified"
""" + suffix
        for fields in ({}, {'notes': '', 'tags': []},
                       {'notes': '雪\n"quoted" & %', 'tags': ['Existing', '雪'], 'deadline': '2032-02-29'},
                       {'area_id': 'synthetic-area'}):
            request = {'task_id': 'synthetic-task', 'project_id': 'synthetic-project', 'title': 'Synthetic', **fields}
            if 'area_id' in fields:
                del request['project_id']
            run = subprocess.run(['/usr/bin/osascript', '-e', probe], input=json.dumps(request).encode(), capture_output=True, timeout=10)
            self.assertEqual(run.returncode, 0)
            result = json.loads(run.stdout)
            self.assertTrue(result['verified'], result)
            self.assertEqual(result['notes'], fields.get('notes', ''))
            self.assertEqual(result['tags'], fields.get('tags', []))
            self.assertEqual(result['deadline'], fields.get('deadline'))
        for selector in ({}, {'project_id': 'synthetic-project', 'area_id': 'synthetic-area'}):
            request = {'task_id': 'synthetic-task', 'title': 'Synthetic', **selector}
            run = subprocess.run(['/usr/bin/osascript', '-e', probe], input=json.dumps(request).encode(), capture_output=True, timeout=10)
            self.assertEqual(run.returncode, 0)
            self.assertEqual(json.loads(run.stdout)['error_number'], 7200)

    def test_area_identity_and_placement_require_both_supported_class_and_direct_membership(self):
        helpers = app_free_handlers(SCRIPT.read_text(), 'requireIndependentIdentity', 'requireIndependentAreaPlacement')
        probes = []
        for kind in ('«class tstk»', '«class tslt»'):
            probes.append('{' + kind + ', "synthetic-task", false, "synthetic-area", missing value, 1, 0}')
        probes += [
            '{«class tslt», "synthetic-task", true, "synthetic-area", missing value, 1, 0}',
            '{«class zzzz», "synthetic-task", false, "synthetic-area", missing value, 1, 0}',
            '{«class tslt», "another-task", false, "synthetic-area", missing value, 1, 0}',
            '{«class tslt», "synthetic-task", false, "synthetic-area", "nested-project", 1, 0}',
            '{«class tslt», "synthetic-task", false, "wrong-area", missing value, 1, 0}',
            '{«class tslt», "synthetic-task", false, "synthetic-area", missing value, 0, 0}',
            '{«class tslt», "synthetic-task", false, "synthetic-area", missing value, 2, 0}',
            '{«class tslt», "synthetic-task", false, "synthetic-area", missing value, 1, 1}',
        ]
        source = helpers + """
on run
    set outcomes to {}
    repeat with probe in {""" + ', '.join(probes) + """}
        try
            my requireIndependentIdentity(item 1 of probe, item 2 of probe, "synthetic-task", 1, item 3 of probe)
            my requireIndependentAreaPlacement(item 4 of probe, "synthetic-area", item 5 of probe, item 6 of probe, item 7 of probe)
            set end of outcomes to 0
        on error number codeValue
            set end of outcomes to codeValue
        end try
    end repeat
    set encoded to current application's NSJSONSerialization's dataWithJSONObject:outcomes options:0 |error|:(missing value)
    return (current application's NSString's alloc()'s initWithData:encoded encoding:4) as text
end run
"""
        run = subprocess.run(['/usr/bin/osascript', '-e', source], capture_output=True, timeout=10)
        self.assertEqual(run.returncode, 0)
        self.assertEqual(json.loads(run.stdout), [0, 0, 7104, 7104, 7105, 7203, 7203, 7203, 7203, 7203])

    def test_production_area_relationship_filter_excludes_inherited_and_lookup_is_unique(self):
        production = Path('src/things3_everywhere/things.applescript').read_text()
        helpers = app_free_handlers(production, 'jsonText', 'directAreaMatch', 'requireCreationMatch')
        source = helpers + """
on run
    set lookupResults to {}
    repeat with countValue in {0, 1, 2}
        try
            my requireCreationMatch(contents of countValue)
            set end of lookupResults to 0
        on error number codeValue
            set end of lookupResults to codeValue
        end try
    end repeat
    return my jsonText({lookupResults, {my directAreaMatch("area-one", missing value, "area-one"), my directAreaMatch("area-one", "project-one", "area-one"), my directAreaMatch("other-area", missing value, "area-one"), my directAreaMatch(missing value, missing value, "area-one")}})
end run
"""
        run = subprocess.run(['/usr/bin/osascript', '-e', source], capture_output=True, timeout=10)
        self.assertEqual(run.returncode, 0)
        self.assertEqual(json.loads(run.stdout), [[7115, 0, 7112], [True, False, False, False]])
