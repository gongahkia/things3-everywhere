"""Synthetic command construction and fail-closed gates for the native control."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / 'scripts/native_project_control.applescript'
BRIDGE = ROOT / 'src/things3_everywhere/things.applescript'


@unittest.skipUnless(sys.platform == 'darwin' and Path('/Applications/Things3.app').exists()
                     and shutil.which('clang'), 'Needs macOS, clang and the installed Things dictionary')
class NativeControlEvents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.root = Path(cls.temporary.name)
        cls.recorder = cls.root / 'capture'
        result = subprocess.run(['clang', '-Wno-deprecated-declarations', '-framework', 'Carbon',
                                 str(ROOT / 'tests/capture_applescript.c'), '-o', str(cls.recorder)],
                                capture_output=True, timeout=30)
        if result.returncode:
            raise AssertionError('Recorder compilation failed')

    def capture(self, form, wrapper=False, alias=False, coerce=False, cocoa=False):
        prefix = ''
        if wrapper:
            prefix += ('use framework "Foundation"\n' if cocoa else '')
            prefix += '''on wrappedReference(theID)
    tell application id "com.culturedcode.ThingsMac"
        set selectedReference to a reference to project id theID
    end tell
    return {selectedReference, "synthetic metadata"}
end wrappedReference
'''
            if cocoa:
                prefix = prefix.replace('return {selectedReference, "synthetic metadata"}',
                                        'return {selectedReference, current application\'s NSMutableDictionary\'s dictionary()}')
        prefix += 'set requestedProjectID to "synthetic-project"' + (' as text' if coerce else '') + '\n'
        prefix += 'set controlTitle to "Synthetic control"\n'
        if wrapper:
            prefix += 'set resolvedReference to my wrappedReference(requestedProjectID)\nset creationContainer to item 1 of resolvedReference\n'
        else:
            prefix += '''tell application id "com.culturedcode.ThingsMac"
    set creationContainer to a reference to project id requestedProjectID
end tell
'''
        if form == 'bridge':
            fragment = BRIDGE.read_text().split('                    set writeStarted to true\n', 1)[1].split(
                "                    response's setObject:createdID", 1)[0]
            prefix += 'set fieldKeys to {"title"}\nset newTitle to controlTitle\nset newNotes to ""\nset newTags to ""\n'
        else:
            fragment = CONTROL.read_text().split('                    -- begin native creation\n', 1)[1].split(
                '                    -- end native creation', 1)[0]
            if alias:
                fragment = fragment.replace('tell project id requestedProjectID', 'tell creationContainer')
            if form == 'bridge_title_only':
                fragment = '''set createdTask to make new to do with properties {name:controlTitle} at beginning of to dos of creationContainer
'''
            fragment = 'tell application id "com.culturedcode.ThingsMac"\n' + fragment + '\nend tell\n'
        path = self.root / 'synthetic.applescript'
        path.write_text(prefix + 'with timeout of 15 seconds\n' + fragment + '\nend timeout\n')
        result = subprocess.run([str(self.recorder), str(path), '--full'], capture_output=True,
                                text=True, timeout=20, env={**os.environ, 'THINGS_ALLOW_WRITES': 'false'})
        self.assertEqual(result.returncode, 0, 'Offline capture failed')
        self.assertEqual(sum(line.startswith('core/crel') for line in result.stdout.splitlines()), 0 if cocoa else 1, result.stdout)
        self.assertIn('execution_status=-1753', result.stdout, 'OSA must report rejection of the intercepted event')
        if cocoa:
            self.assertIn('ascr/psbr', result.stdout)
            self.assertIn('NSMutableDictionary', result.stdout)
            return result.stdout
        self.assertIn('target_bundle_id=com.culturedcode.ThingsMac', result.stdout)
        self.assertIn("attribute evcl='core'", result.stdout)
        self.assertIn("attribute evid='crel'", result.stdout)
        self.assertIn('kocl=type(tstk)', result.stdout)
        self.assertIn('event_descriptor=', result.stdout)
        return result.stdout

    def test_native_context_is_recorded_as_subject_with_title_only(self):
        event = self.capture('native')
        summary = event.splitlines()[0]
        self.assertNotIn('insh=', summary)
        self.assertIn('prdt=reco{pnam:utxt[Synthetic control]}', summary)
        self.assertIn("attribute subj='obj '{ 'form':'ID  ', 'want':'tspt'", event)
        self.assertIn("'seld':'utxt'(\"synthetic-project\")", event)
        self.assertIn('attribute csig=', event)
        self.assertIn('attribute timo=', event)
        self.assertIn('attribute inte=', event)
        self.assertIn('timeout_ticks=900', event)

    def test_current_bridge_event_includes_insertion_and_optional_defaults(self):
        event = self.capture('bridge')
        self.assertIn('insh=insl{kobj:obj {form:enum(indx),want:type(tstk)', event)
        self.assertIn('from:obj {form:enum(ID  ),want:type(tspt),seld:utxt[synthetic-project]', event)
        self.assertIn('note:utxt[]', event)
        self.assertIn('tnam:utxt[]', event)
        self.assertIn('attribute subj=null()', event)

    def test_title_only_fixture_changes_properties_without_changing_location(self):
        full = self.capture('bridge').splitlines()[0]
        title = self.capture('bridge_title_only').splitlines()[0]
        self.assertEqual(full.split(' prdt=')[0], title.split(' prdt=')[0])
        self.assertNotIn('note:', title)
        self.assertNotIn('tnam:', title)

    def test_reference_variables_and_handler_list_return_preserve_recorded_structure(self):
        # equivalence here describes generated descriptors, not Things behavior.
        for form in ('bridge', 'native'):
            direct = self.capture(form)
            wrapped = self.capture(form, wrapper=True, alias=form == 'native', coerce=True)
            relevant = lambda text: [line for line in text.splitlines()
                                    if line.startswith(('core/crel', 'event_descriptor=', 'attribute subj=', 'attribute csig=', 'send_mode='))]
            self.assertEqual(relevant(direct), relevant(wrapped))

    def test_cocoa_wrapper_experiment_is_blocked_before_creation(self):
        # the recorder denies local ASObjC events too. This experiment cannot
        # establish equivalence of the full production Cocoa wrapper path.
        event = self.capture('bridge', wrapper=True, cocoa=True)
        self.assertNotIn('core/crel', event)


@unittest.skipUnless(sys.platform == 'darwin', 'AppleScript gates need macOS')
class NativeControlGates(unittest.TestCase):
    def invoke(self, request):
        result = subprocess.run(['/usr/bin/osascript', str(CONTROL)], input=json.dumps(request).encode(),
                                capture_output=True, timeout=15,
                                env={**os.environ, 'THINGS_ALLOW_WRITES': 'false'})
        self.assertEqual(result.returncode, 0, 'Control must return sanitized JSON')
        body = json.loads(result.stdout)
        self.assertFalse(body['dispatch_attempted'])
        self.assertFalse(body['acknowledged'])
        self.assertEqual(body['outcome'], 'not_attempted')
        return body

    def test_readonly_execute_gate_rejects_before_project_lookup(self):
        body = self.invoke({'project_id': 'synthetic-project',
                            'title': 'THINGS3-EVERYWHERE-NATIVE-PROJECT-CONTROL-AABBCCDDEEFF',
                            'execution': 'execute'})
        self.assertEqual(body['error_number'], 7101)

    def test_invalid_and_additional_inputs_rejected_before_lookup(self):
        valid = {'project_id': 'synthetic-project',
                 'title': 'THINGS3-EVERYWHERE-NATIVE-PROJECT-CONTROL-AABBCCDDEEFF', 'execution': 'preview'}
        for request in ({}, {**valid, 'project_id': 'bad"; code'}, {**valid, 'title': 'wrong'},
                        {**valid, 'notes': 'unsupported'}, {**valid, 'execution': 'other'},
                        {**valid, 'title': None}, {**valid, 'project_id': ['wrong type']}):
            self.assertEqual(self.invoke(request)['error_number'], 7200)
