"""Typed details through mocked public responses and production pure native guards."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock

from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.details import collection_record, collection_request, parent_record
from things3_everywhere.errors import BridgeError
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import dispatch, TOOL_DEFINITIONS
from things3_everywhere.transport import AppleScriptTransport, SCRIPT

PROJECT = {'kind': 'project', 'id': 'project-a', 'name': 'Synthetic project',
           'status': 'open', 'area_id': 'area-a', 'deadline': '2030-04-05', 'tags': ['Observed']}
AREA = {'kind': 'area', 'id': 'area-a', 'name': 'Synthetic area', 'tags': []}
ROW = ['task-a', 'Synthetic task', 'Private synthetic notes', 'open', [], None]


class DetailTests(unittest.TestCase):
    def setUp(self):
        self.response = {'ok': True, 'collection': deepcopy(PROJECT)}
        self.calls = []
        def run(args, **kwargs):
            self.assertEqual(args, ['/usr/bin/osascript', str(SCRIPT)])
            self.assertEqual(kwargs['env']['THINGS_ALLOW_WRITES'], 'false')
            request = json.loads(kwargs['input'])
            self.assertIn(request['operation'], ('get_collection', 'get_task_parent', 'get'))
            self.calls.append(request)
            return subprocess.CompletedProcess(args, 0, json.dumps(self.response).encode(), b'PRIVATE_DIAGNOSTIC')
        self.run = Mock(side_effect=run)
        self.adapter = ThingsAppleScriptAdapter(transport=AppleScriptTransport(run=self.run, preflight=lambda: None))
        self.service = ThingsService(self.adapter)

    def call(self, kind='project', id='project-a', **kwargs):
        return dispatch(self.service, 'things_get_collection', {'kind': kind, 'id': id, **kwargs})

    def test_project_identity_and_properties(self):
        body, error = self.call()
        self.assertFalse(error)
        for key, value in PROJECT.items():
            self.assertEqual(body['collection'][key], value)
        self.assertEqual(body['collection']['membership'], 'application_projects')
        self.assertEqual(len(self.calls), 1)

    def test_default_does_not_request_notes(self):
        body, error = self.call()
        self.assertFalse(error)
        self.assertFalse(self.calls[0]['include_notes'])
        self.assertNotIn('notes', body['collection'])
        self.assertEqual(body['collection']['field_availability']['notes'], 'not_requested')

    def test_explicit_project_notes(self):
        self.response['collection']['notes'] = 'Synthetic\n雪 "quotes"'
        body, error = self.call(include_notes=True)
        self.assertFalse(error)
        self.assertEqual(body['collection']['notes'], self.response['collection']['notes'])
        self.assertTrue(self.calls[0]['include_notes'])

    def test_empty_project_fields_are_fetched_empty(self):
        self.response['collection'].update(notes='', deadline=None, area_id=None, tags=[])
        body, error = self.call(include_notes=True)
        self.assertFalse(error)
        self.assertEqual(body['collection']['notes'], '')
        self.assertIsNone(body['collection']['deadline'])

    def test_area_has_only_supported_fields(self):
        self.response['collection'] = deepcopy(AREA)
        for requested in (False, True):
            body, error = self.call('area', 'area-a', include_notes=requested)
            self.assertFalse(error)
            c = body['collection']
            for field in ('notes', 'deadline', 'status', 'area_id'):
                self.assertNotIn(field, c)
                self.assertEqual(c['field_availability'][field], 'unsupported')

    def test_wrong_returned_kind(self):
        self.response['collection']['kind'] = 'area'
        self.assertTrue(self.call()[1])

    def test_mismatched_exact_id(self):
        self.response['collection']['id'] = 'PROJECT-A'
        self.assertTrue(self.call()[1])

    def test_missing_property_is_not_empty(self):
        del self.response['collection']['deadline']
        self.assertTrue(self.call()[1])

    def test_unrequested_notes_are_rejected(self):
        self.response['collection']['notes'] = 'PRIVATE_CONTENT'
        body, error = self.call()
        self.assertTrue(error)
        self.assertNotIn('PRIVATE_CONTENT', json.dumps(body))

    def test_no_child_enumeration_or_unknown_properties(self):
        self.response['collection']['tasks'] = ['PRIVATE_CONTENT']
        self.assertTrue(self.call()[1])
        self.assertEqual(self.calls[0], {'kind': 'project', 'id': 'project-a', 'include_notes': False, 'operation': 'get_collection'})

    def test_native_errors_are_sanitized(self):
        for number, code in ((7115, 'NOT_FOUND'), (7112, 'IDENTITY_CONFLICT'),
                             (7104, 'ITEM_KIND_UNSUPPORTED'), (7105, 'INVALID_RESPONSE'),
                             (-1728, 'PROPERTY_UNAVAILABLE'), (-1743, 'PERMISSION_DENIED'),
                             (-1712, 'TIMEOUT'), (7113, 'PROPERTY_LIMIT')):
            self.response = {'ok': False, 'error_number': number, 'message': 'PRIVATE_CONTENT'}
            body, error = self.call()
            self.assertTrue(error)
            self.assertEqual(body['error']['code'], code)
            self.assertNotIn('PRIVATE', json.dumps(body))

    def test_notes_character_budget(self):
        self.response['collection']['notes'] = 'x' * 20001
        self.assertTrue(self.call(include_notes=True)[1])

    def test_total_response_budget(self):
        self.response['collection'].update(tags=['雪' * 500] * 100, notes='雪' * 20000)
        self.assertTrue(self.call(include_notes=True)[1])

    def test_tag_budget(self):
        self.response['collection']['tags'] = ['A'] * 101
        self.assertTrue(self.call()[1])

    def test_invalid_arguments_do_not_dispatch(self):
        for args in ({'kind': 'task', 'id': 'a'}, {'kind': 'area'},
                     {'kind': 'project', 'id': 'a', 'include_notes': 1},
                     {'kind': 'area', 'id': 'bad id'}, {'kind': 'project', 'id': 'a', 'sql': 'PRIVATE'}):
            self.assertTrue(dispatch(self.service, 'things_get_collection', args)[1])
        self.run.assert_not_called()

    def test_project_status_variants(self):
        for status in ('open', 'completed', 'canceled'):
            self.response['collection']['status'] = status
            self.assertFalse(self.call()[1])

    def test_task_default_contract(self):
        self.response = {'ok': True, 'row': ROW}
        body, error = dispatch(self.service, 'things_get_task', {'id': 'task-a'})
        self.assertFalse(error)
        self.assertEqual(set(body), {'task'})
        self.assertEqual(self.calls[0], {'operation': 'get', 'id': 'task-a', 'include_notes': True})

    def test_task_direct_parents_and_none(self):
        for parent in ({'project_id': 'project-a', 'area_id': None},
                       {'project_id': None, 'area_id': 'area-a'},
                       {'project_id': None, 'area_id': None}):
            self.response = {'ok': True, 'row': ROW, 'parent_context': parent}
            body, error = dispatch(self.service, 'things_get_task', {'id': 'task-a', 'include_parent': True})
            self.assertFalse(error)
            self.assertEqual(body['parent_context'], parent)
            self.assertEqual(self.calls[-1]['operation'], 'get_task_parent')

    def test_no_inherited_area_confusion(self):
        self.response = {'ok': True, 'row': ROW, 'parent_context': {'project_id': 'project-a', 'area_id': 'area-a'}}
        self.assertTrue(dispatch(self.service, 'things_get_task', {'id': 'task-a', 'include_parent': True})[1])

    def test_missing_task_identity_is_not_an_unavailable_parent(self):
        self.response = {'ok': False, 'error_number': 7118}
        body, error = dispatch(self.service, 'things_get_task', {'id': 'absent', 'include_parent': True})
        self.assertTrue(error)
        self.assertEqual(body['error']['code'], 'NOT_FOUND')

    def test_task_parent_mismatched_id(self):
        self.response = {'ok': True, 'row': ROW, 'parent_context': {'project_id': None, 'area_id': None}}
        self.assertTrue(dispatch(self.service, 'things_get_task', {'id': 'other', 'include_parent': True})[1])

    def test_invalid_parent_records(self):
        for record in (None, {}, {'project_id': 'a'}, {'project_id': None, 'area_id': 'bad id'}):
            with self.assertRaises(BridgeError):
                parent_record(record)

    def test_seventeen_tools_and_readonly_annotation(self):
        self.assertEqual(len(TOOL_DEFINITIONS), 24)
        d = next(t for t in TOOL_DEFINITIONS if t['name'] == 'things_get_collection')
        self.assertTrue(d['annotations']['readOnlyHint'])
        self.assertFalse(d['annotations']['destructiveHint'])

    @unittest.skipUnless(sys.platform == 'darwin', 'Needs AppleScript')
    def test_production_typed_identity_and_task_guards_without_things(self):
        source = SCRIPT.read_text()
        handlers = '\n'.join(source[source.index('on '+name+'('):source.index('end '+name)+len('end '+name)]
                             for name in ('requireCreationMatch', 'requireCollectionIdentity', 'requireHandoffKind', 'requireHandoffMembership'))
        probes = '''
set probes to {{"project", «class tspt», 1, "a", "a", 0}, {"area", «class tsaa», 1, "a", "a", 0}, {"project", «class tslt», 1, "a", "a", 7104}, {"project", «class tstk», 1, "a", "a", 7104}, {"area", «class tspt», 1, "a", "a", 7104}, {"project", «class tspt», 0, "a", "a", 7115}, {"area", «class tsaa», 2, "a", "a", 7112}, {"project", «class tspt», 1, "A", "a", 7105}}
repeat with p in probes
    set observed to 0
    try
        my requireCollectionIdentity(item 1 of p, item 2 of p, item 3 of p, item 4 of p, item 5 of p)
    on error number n
        set observed to n
    end try
    if observed is not item 6 of p then error "typed guard failed"
end repeat
repeat with c in {«class tstk», «class tslt»}
    my requireHandoffKind(contents of c, 1)
end repeat
repeat with counts in {{1, 0}, {0, 1}, {1, 1}}
    my requireHandoffMembership(item 1 of counts, item 2 of counts, false)
end repeat
repeat with counts in {{0, 0}, {2, 0}, {0, 2}}
    set rejected to false
    try
        my requireHandoffMembership(item 1 of counts, item 2 of counts, false)
    on error
        set rejected to true
    end try
    if not rejected then error "membership guard failed"
end repeat
set rejected to false
try
    my requireHandoffMembership(1, 0, true)
on error
    set rejected to true
end try
if not rejected then error "project wrapper guard failed"
return "PASS"
'''
        result = subprocess.run(['/usr/bin/osascript', '-'], input=handlers+probes, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), 'PASS')

    @unittest.skipUnless(sys.platform == 'darwin', 'Needs AppleScript and Foundation')
    def test_native_parent_dictionary_and_direct_area_projection(self):
        source = SCRIPT.read_text()
        handler = source[source.index('on taskParent('):source.index('end taskParent')+len('end taskParent')]
        handler = handler.replace('tell application id "com.culturedcode.ThingsMac"', '').replace('    end tell', '')
        handler = handler.replace('my nullableID(project of t)', 'item 1 of t').replace('my nullableID(area of t)', 'item 2 of t')
        probes = '''
set n to current application's NSNull's |null|()
repeat with p in {{"project-a", "inherited-area", "project-a", n}, {n, "area-a", n, "area-a"}, {n, n, n, n}}
    set d to my taskParent({item 1 of p, item 2 of p})
    set expected to current application's NSMutableDictionary's dictionary()
    expected's setObject:(item 3 of p) forKey:"project_id"
    expected's setObject:(item 4 of p) forKey:"area_id"
    if not ((d's isEqualToDictionary:expected) as boolean) then error "parent mismatch"
end repeat
return "PASS"
'''
        result = subprocess.run(['/usr/bin/osascript', '-'], input='use framework "Foundation"\n'+handler+probes,
                                text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), 'PASS')
