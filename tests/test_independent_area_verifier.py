"""Independent empty-area postconditions, with synthetic reads and no Things events."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import sys

SCRIPT = Path('scripts/check_created_area.applescript')


def observe(*, name='Synthetic area', kind='tsaa', id='synthetic-area', matches=1,
            tags=(), tasks=0, projects=0, unavailable=False):
    source = SCRIPT.read_text()
    source = source.replace('use scripting additions', '''use scripting additions
on syntheticName()
    return "Synthetic area"
end syntheticName''')
    replacements = {
        'tell application id "com.culturedcode.ThingsMac"': 'using terms from application id "com.culturedcode.ThingsMac"',
        'end tell': 'end using terms from',
        'set matches to areas whose id is expectedID': 'set matches to {' + ', '.join(['1'] * matches) + '}',
        'class of target': '«class ' + kind + '»',
        'id of target': json.dumps(id),
        'name of target': 'my syntheticName()',
        'count of tags of target': str(len(tags)),
        'name of tags of target': '{' + ', '.join(json.dumps(t) for t in tags) + '}',
        'count of to dos of target': str(tasks),
        'count of projects': str(projects),
        'repeat with candidate in projects': 'repeat with candidate in {}',
        'set projectCount to 0': 'set projectCount to ' + str(projects),
    }
    for old, new in replacements.items():
        assert old in source, old
        source = source.replace(old, new)
    # project-loop bodies are unreachable in the synthetic empty collection.
    if unavailable:
        source = source.replace('set nameMatch to ', 'error number -1708\n                set nameMatch to ')
    assert 'tell application' not in source and 'areas whose' not in source
    with tempfile.TemporaryDirectory() as directory:
        script = Path(directory) / 'independent-area.applescript'
        script.write_text(source)
        result = subprocess.run(['/usr/bin/osascript', str(script)], capture_output=True, timeout=10,
            input=json.dumps({'area_id': 'synthetic-area', 'fields': {'title': name}}).encode(),
            env={**os.environ, 'THINGS_ALLOW_WRITES': 'false'})
    assert result.returncode == 0, result.stderr.decode()
    return json.loads(result.stdout)


@unittest.skipUnless(sys.platform == 'darwin', 'Native AppleScript requires macOS and the Things dictionary')
class IndependentAreaVerifierTests(unittest.TestCase):
    def test_exact_area_id_and_all_empty_area_postconditions(self):
        result = observe()
        self.assertTrue(result['verified'])
        self.assertEqual(result['id'], 'synthetic-area')
        self.assertEqual(result['class_code'], 'tsaa')
        self.assertEqual(result['typed_matches'], 1)
        self.assertTrue(result['name_matches'])
        self.assertTrue(result['observed_tags_empty'])
        self.assertEqual(result['area_collection_task_count'], 0)
        self.assertEqual(result['project_count'], 0)

    def test_wrong_content_children_or_relationship_cannot_verify(self):
        for change in ({'name': 'Wrong title'}, {'tags': ['Pending']}, {'tasks': 1}, {'projects': 1}):
            with self.subTest(change=change):
                self.assertFalse(observe(**change)['verified'])

    def test_generic_tasks_projects_and_ambiguous_ids_cannot_verify(self):
        for change in ({'kind': 'tstk'}, {'kind': 'tspt'}, {'id': 'wrong-area'}, {'matches': 0}, {'matches': 2}):
            with self.subTest(change=change):
                result = observe(**change)
                self.assertFalse(result['verified'])
                self.assertEqual(result['verification_stage'], 'typed_identity')

    def test_unavailable_read_keeps_exact_stage_and_never_verifies(self):
        result = observe(unavailable=True)
        self.assertFalse(result['verified'])
        self.assertEqual(result['error_number'], -1708)
        self.assertEqual(result['verification_stage'], 'name_read_compare')

    def test_compile_only_and_invalid_input_rejected_without_app_read(self):
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run(['/usr/bin/osacompile', '-o', str(Path(directory) / 'area.scpt'), str(SCRIPT)],
                capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        result = subprocess.run(['/usr/bin/osascript', str(SCRIPT)], input=b'{"area_id":"bad/id","fields":{"title":"Synthetic"}}',
            capture_output=True, timeout=10, env={**os.environ, 'THINGS_ALLOW_WRITES': 'false'})
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        observed = json.loads(result.stdout)
        self.assertFalse(observed['verified'])
        self.assertEqual(observed['verification_stage'], 'input')
