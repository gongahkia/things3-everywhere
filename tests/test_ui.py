"""Synthetic UI contracts; no real show, selection change or activation."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import Mock

from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.capabilities import operation_capabilities
from things3_everywhere.safety import WritePolicy
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import TOOL_DEFINITIONS, dispatch
from things3_everywhere.transport import AppleScriptTransport, SCRIPT
from things3_everywhere.ui import selected_response
from test_batch import found
from test_projections import handler


class UITests(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.ids = ['task-a']
        self.override = None
        def run(argv, **kwargs):
            self.assertEqual(argv, ['/usr/bin/osascript', str(SCRIPT)])
            request = json.loads(kwargs['input'])
            self.requests.append(request)
            if request['operation'] == 'selected_tasks':
                body = {'ok': True, 'results': [found(id, notes=request['include_notes']) for id in self.ids]}
            else:
                body = {'ok': True, 'kind': request['kind'], 'id': request['id'],
                        'shown': request['operation'] == 'show_item'}
            return subprocess.CompletedProcess(argv, 0, json.dumps(self.override if self.override is not None else body).encode(), b'PRIVATE_UI')
        self.runner = Mock(side_effect=run)
        self.transport = AppleScriptTransport(run=self.runner, preflight=lambda: None)
        self.adapter = ThingsAppleScriptAdapter(transport=self.transport)
        self.service = ThingsService(self.adapter)

    def show(self, **args):
        return dispatch(self.service, 'things_show_item', {'kind': 'task', 'id': 'task-a', **args})

    def selected(self, **args):
        return dispatch(self.service, 'things_get_selected_tasks', args)

    def test_task_preview_no_ui_action_or_notes(self):
        body, failed = self.show()
        self.assertFalse(failed)
        self.assertFalse(body['mutated'])
        self.assertFalse(body['ui_action_attempted'])
        self.assertEqual(body['execution_blockers'], ['EXPLICIT_USER_INTENT_REQUIRED'])
        self.assertEqual(self.requests, [{'operation': 'prepare_show', 'kind': 'task', 'id': 'task-a', 'execution': 'preview'}])

    def test_project_and_area_previews(self):
        for kind in ('project', 'area'):
            body, failed = self.show(kind=kind, id=kind + '-a')
            self.assertFalse(failed)
            self.assertEqual(body['target'], {'kind': kind, 'id': kind + '-a'})
            self.assertFalse(body['ui_action_attempted'])

    def test_explicit_show_is_single_dispatch_without_write_access(self):
        body, failed = self.show(execution='show')
        self.assertFalse(failed)
        self.assertEqual(body['outcome'], 'shown')
        self.assertFalse(body['mutated'])
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.requests[0]['operation'], 'show_item')
        self.assertFalse(self.service.policy.enabled)

    def test_mismatched_or_malformed_navigation_receipt_unknown_and_no_retry(self):
        expected = {'ok': True, 'kind': 'task', 'id': 'task-a', 'shown': True}
        for change in ({'kind': 'project'}, {'id': 'TASK-A'}, {'shown': False}, {'shown': 1}, {'extra': 'PRIVATE_UI'}):
            self.override = {**expected, **change}
            self.runner.reset_mock()
            body, failed = self.show(execution='show')
            self.assertTrue(failed)
            self.assertEqual(body['error']['outcome'], 'unknown')
            self.assertFalse(body['error']['retry_safe'])
            self.assertEqual(self.runner.call_count, 1)

    def test_navigation_lookup_failures_block_before_ui(self):
        for number, code in ((7118, 'NOT_FOUND'), (7115, 'NOT_FOUND'), (7104, 'ITEM_KIND_UNSUPPORTED'),
                             (7105, 'INVALID_RESPONSE'), (7106, 'TASK_LOOKUP_AMBIGUOUS'), (7112, 'IDENTITY_CONFLICT')):
            self.override = {'ok': False, 'error_number': number, 'ui_started': False}
            body, failed = self.show(execution='show')
            self.assertTrue(failed)
            self.assertEqual(body['error']['code'], code)
            self.assertEqual(body['error']['outcome'], 'not_attempted')

    def test_failed_and_ambiguous_navigation_no_retry(self):
        for override in ({'ok': False, 'error_number': -1712, 'ui_started': True},
                         {'ok': False, 'error_number': 9999},
                         {'ok': False, 'error_number': 9999, 'ui_started': True}):
            self.override = override
            self.runner.reset_mock()
            body, failed = self.show(execution='show')
            self.assertTrue(failed)
            self.assertEqual(body['error']['outcome'], 'unknown')
            self.assertEqual(self.runner.call_count, 1)

    def test_navigation_process_timeout_no_retry(self):
        self.runner.side_effect = subprocess.TimeoutExpired('PRIVATE_UI', 20)
        body, failed = self.show(execution='show')
        self.assertTrue(failed)
        self.assertEqual(body['error']['outcome'], 'unknown')
        self.assertEqual(self.runner.call_count, 1)
        self.assertNotIn('PRIVATE_UI', json.dumps(body))

    def test_ui_schema_invalid_inputs_fail_before_transport(self):
        for args in ({'kind': 'builtin'}, {'kind': 'selected to do'}, {'id': 'bad id'}, {'id': ''},
                     {'execution': 'execute'}, {'execution': None}, {'approved': True}, {'allow_writes': True}):
            self.assertTrue(self.show(**args)[1])
        for args in ({'include_notes': 1}, {'include_notes': None}, {'limit': 25}, {'id': 'a'}):
            self.assertTrue(self.selected(**args)[1])
        self.assertEqual(self.requests, [])

    def test_transport_navigation_execution_cannot_be_smuggled(self):
        for op, execution in (('prepare_show', 'show'), ('show_item', 'preview')):
            with self.assertRaises(Exception):
                self.transport.call(op, {'kind': 'task', 'id': 'task-a', 'execution': execution})
        self.assertEqual(self.requests, [])

    def test_missing_dictionary_interface_fails_before_dispatch(self):
        self.transport.preflight = lambda: {}
        for call in (self.show, self.selected):
            body, failed = call()
            self.assertTrue(failed)
            self.assertEqual(body['error']['code'], 'UNSUPPORTED_INTERFACE')
        self.assertEqual(self.requests, [])

    def test_no_selected_to_dos_is_explicit_and_not_collection_claim(self):
        self.ids = []
        body, failed = self.selected()
        self.assertFalse(failed)
        self.assertEqual(body['tasks'], [])
        self.assertEqual(body['selection_state'], 'no_selected_to_dos')
        self.assertIn('project or area', ' '.join(body['limitations']))

    def test_one_ordinary_task_default_projection(self):
        body, failed = self.selected()
        self.assertFalse(failed)
        self.assertEqual(body['tasks'][0]['id'], 'task-a')
        self.assertNotIn('notes', body['tasks'][0])
        self.assertEqual(body['notes_state'], 'not_requested')
        self.assertTrue(body['ui_dependent'])
        self.assertEqual(self.requests, [{'operation': 'selected_tasks', 'include_notes': False}])

    def test_multiple_and_maximum_selection(self):
        for count in (2, 25):
            self.ids = [f'task-{i}' for i in range(count)]
            body, failed = self.selected()
            self.assertFalse(failed)
            self.assertEqual([t['id'] for t in body['tasks']], self.ids)
            self.assertEqual(body['count'], count)

    def test_oversized_selection_fails_without_truncation(self):
        self.ids = [f'task-{i}' for i in range(26)]
        body, failed = self.selected()
        self.assertTrue(failed)
        self.assertEqual(body['error']['code'], 'SELECTION_LIMIT')
        self.assertNotIn('tasks', body)

    def test_duplicate_selected_ids_fail(self):
        self.ids = ['task-a', 'task-a']
        body, failed = self.selected()
        self.assertTrue(failed)
        self.assertEqual(body['error']['code'], 'INVALID_RESPONSE')

    def test_contradictory_and_missing_identity_fail(self):
        for entry in ({**found(), 'kind': 'project'}, {**found(), 'kind': 'area'},
                      {**found(), 'id': None}, {**found(), 'row': ['different', 'title', 'open', [], None]}):
            self.override = {'ok': True, 'results': [entry]}
            self.assertTrue(self.selected()[1])

    def test_notes_projection_preserves_unicode_and_multiline(self):
        body, failed = self.selected(include_notes=True)
        self.assertFalse(failed)
        self.assertEqual(body['tasks'][0]['notes'], 'Synthetic\n雪 🐢')
        self.assertTrue(self.requests[0]['include_notes'])

    def test_unrequested_notes_rejected(self):
        self.override = {'ok': True, 'results': [found(notes=True)]}
        self.assertTrue(self.selected()[1])

    def test_missing_requested_notes_rejected(self):
        self.override = {'ok': True, 'results': [found()]}
        self.assertTrue(self.selected(include_notes=True)[1])

    def test_selection_notes_and_property_budgets(self):
        for entries in ([found(notes=True, text='x' * 20001)],
                        [found(f'task-{i}', notes=True, text='雪' * 20000) for i in range(10)]):
            self.override = {'ok': True, 'results': entries}
            body, failed = self.selected(include_notes=True)
            self.assertTrue(failed)
            self.assertEqual(body['error']['code'], 'SELECTION_LIMIT')
            self.assertNotIn('tasks', body)

    def test_malformed_selection_response_rejected(self):
        for response in ({}, {'ok': True, 'results': None}, {'ok': True, 'results': [None]},
                         {'ok': True, 'results': [], 'extra': 'PRIVATE_UI'}):
            self.override = response
            self.assertTrue(self.selected()[1])

    def test_stale_permission_unavailable_selection_not_empty_success(self):
        for number, code in ((-1728, 'SELECTION_UNAVAILABLE'), (-1743, 'PERMISSION_DENIED'),
                             (-600, 'APP_UNAVAILABLE'), (-1712, 'TIMEOUT'), (7104, 'ITEM_KIND_UNSUPPORTED'),
                             (7106, 'TASK_LOOKUP_AMBIGUOUS'), (7113, 'SELECTION_LIMIT')):
            self.override = {'ok': False, 'error_number': number, 'message': 'PRIVATE_UI'}
            body, failed = self.selected()
            self.assertTrue(failed)
            self.assertEqual(body['error']['code'], code)
            self.assertNotIn('tasks', body)
            self.assertNotIn('PRIVATE_UI', json.dumps(body))

    def test_malformed_or_contradictory_selected_records_reject_whole_read(self):
        entry = found()
        variants = [None, {}, {'ok': True, 'results': None},
                    {'ok': True, 'results': [found(), found()]},
                    {'ok': True, 'results': [{**entry, 'kind': 'project'}]},
                    {'ok': True, 'results': [{**entry, 'id': 'other'}]},
                    {'ok': True, 'results': [{**entry, 'id': None}]},
                    {'ok': True, 'results': [found(notes=True)]},
                    {'ok': True, 'results': [entry], 'private': 'PRIVATE_UI'}]
        for value in variants:
            self.runner.side_effect = None
            self.runner.return_value = subprocess.CompletedProcess([], 0, json.dumps(value).encode(), b'PRIVATE_UI')
            body, failed = self.selected()
            self.assertTrue(failed)
            self.assertEqual(body['error']['code'], 'INVALID_RESPONSE')
            self.assertNotIn('tasks', body)
            self.assertNotIn('PRIVATE_UI', json.dumps(body))

    def test_selected_notes_bounds_and_transport_failure_are_explicit(self):
        for entries in ([found(notes=True, text='x' * 20001)],
                        [found(f'task-{i}', notes=True, text='雪' * 20000) for i in range(10)]):
            self.override = {'ok': True, 'results': entries}
            body, failed = self.selected(include_notes=True)
            self.assertTrue(failed)
            self.assertEqual(body['error']['code'], 'SELECTION_LIMIT')
            self.assertNotIn('tasks', body)
        self.runner.side_effect = None
        self.runner.return_value = subprocess.CompletedProcess([], 0, b' ' * 2000001, b'PRIVATE_UI')
        body, failed = self.selected()
        self.assertTrue(failed)
        self.assertEqual(body['error']['code'], 'SELECTION_LIMIT')

    def test_annotations_and_capabilities_separate_ui_and_mutation(self):
        definitions = {t['name']: t for t in TOOL_DEFINITIONS}
        nav = definitions['things_show_item']
        self.assertEqual(nav['annotations'], {'readOnlyHint': False, 'destructiveHint': False,
                                             'idempotentHint': False, 'openWorldHint': False})
        self.assertIn('explicit user', nav['description'])
        self.assertTrue(definitions['things_get_selected_tasks']['annotations']['readOnlyHint'])
        for enabled in (False, True):
            ops = operation_capabilities(WritePolicy(enabled))['operations']
            for kind in ('task', 'project', 'area'):
                op = ops['navigate.' + kind]
                self.assertEqual(op['authorization'], 'explicit_user_action')
                self.assertEqual(op['execution_blockers'], ['EXPLICIT_USER_INTENT_REQUIRED'])
                self.assertFalse(op['constraints']['write_opt_in_required'])
                self.assertFalse(op['constraints']['recurrence_prerequisite'])
            self.assertFalse(ops['read.selected_tasks']['constraints']['ui_action'])

    def test_source_has_one_show_no_edit_or_mutation_in_new_paths(self):
        source = SCRIPT.read_text()
        selection = handler(source, 'selectedTasks')
        block = source.split('if operation is "prepare_show"')[1].split('else if operation is "create"')[0]
        self.assertEqual(block.count('to show targetItem'), 1)
        for text in (selection, handler(source, 'navigationTarget'), block):
            for forbidden in ('activate', 'edit ', 'make new', 'move ', 'delete ', 'set status', 'schedule '):
                self.assertNotIn(forbidden, text)
        self.assertIn('is running', block)
        self.assertIn('requireUIUnique', selection)

    def test_cli_selection_and_navigation_summary_omits_ids(self):
        from things3_everywhere.cli import summarize
        body, _ = self.selected()
        self.assertNotIn('task-a', json.dumps(summarize(body)))
        body, _ = self.show()
        self.assertNotIn('task-a', json.dumps(summarize(body)))

    def test_fifteen_tranche22_definitions_remain_byte_equivalent(self):
        from hashlib import sha256
        from copy import deepcopy
        definitions = [deepcopy(t) for t in TOOL_DEFINITIONS if t['name'] not in
                       {'things_show_item', 'things_get_selected_tasks'}]
        from test_scheduling import normalize_activation_definitions
        from contract_fixture import before_manual_clear
        definitions = before_manual_clear(definitions)
        normalize_activation_definitions(definitions)
        self.assertEqual(len(definitions), 15)
        self.assertEqual(sha256(json.dumps(definitions, sort_keys=True).encode()).hexdigest(),
                         '09a509ed350e305a848c41ca0778cc999ba686e17b53e16a605d4251f3151290')

    def test_selected_mcp_result_budget_includes_both_copies(self):
        import anyio
        from mcp import types
        from things3_everywhere.server import build_server
        response = {'ok': True, 'results': [found(f'task-{i}', notes=True, text='\x01' * 13000) for i in range(25)]}
        body = selected_response(response, True)
        service = Mock()
        service.get_selected_tasks.return_value = body
        server = build_server(service)
        request = types.CallToolRequest(params=types.CallToolRequestParams(
            name='things_get_selected_tasks', arguments={'include_notes': True}))
        async def invoke():
            return await server.request_handlers[types.CallToolRequest](request)
        result = anyio.run(invoke).root
        self.assertTrue(result.isError)
        self.assertEqual(result.structuredContent['error']['code'], 'SELECTION_LIMIT')

    def test_no_manual_session_is_created(self):
        self.show()
        self.selected()
        self.assertEqual(self.service.server_info()['handoffs']['active_sessions'], 0)


@unittest.skipUnless(sys.platform == 'darwin', 'Requires AppleScript and Foundation')
class NativeUITests(unittest.TestCase):
    def native(self, body):
        source = SCRIPT.read_text()
        selection = handler(source, 'selectedTasks')
        selection = selection.replace('tell application id "com.culturedcode.ThingsMac"', '').replace('    end tell', '')
        selection = selection.replace('count of selected to dos', 'count of selectedItemsFixture')
        selection = selection.replace('set selectedItems to selected to dos', 'set selectedItems to selectedItemsFixture')
        selection = selection.replace('class of selectedTask', 'my fixtureClass(selectedTask)')
        selection = selection.replace('id of selectedTask', 'item 1 of selectedTask')
        target = handler(source, 'navigationTarget')
        projected = handler(source, 'projectedTaskRow').replace('tell application id "com.culturedcode.ThingsMac"', '').replace('    end tell', '')
        replacements = {'id of t': 'item 1 of t', 'name of t': 'item 2 of t',
                        'notes of t': 'my observedNotes(t)', 'status of t': 'item 4 of t',
                        'name of tags of t': 'item 5 of t', 'my dateText(due date of t)': 'item 6 of t'}
        for old in sorted(replacements, key=len, reverse=True):
            projected = projected.replace(old, replacements[old])
        script = '''use framework "Foundation"
property showCount : 0
property failShow : false
property appRunning : true
on observedShow(t)
    set showCount to showCount + 1
    if failShow then error number -1712
end observedShow
property selectedItemsFixture : {}
property noteReads : 0
property failNotes : false
property lookupError : 0
property lookupCount : 1
property selectedClass : «class tslt»
on fixtureClass(t)
    return selectedClass
end fixtureClass
on observedNotes(t)
    set noteReads to noteReads + 1
    if failNotes then error number -1728
    return item 3 of t
end observedNotes
on batchTaskMatches(targetID)
    if targetID is "project-a" or targetID is "area-a" then error number 7104
    if targetID is "missing" then error number 7118
    if lookupError is not 0 then error number lookupError
    set matches to {}
    repeat lookupCount times
        set end of matches to {targetID, "Synthetic", "雪" & linefeed & "🐢", "open", {}, current application's NSNull's |null|()}
    end repeat
    return matches
end batchTaskMatches
on scopedContainer(request)
    set k to (request's objectForKey:"kind") as text
    if ((request's objectForKey:"id") as text) is not k & "-a" then error number 7104
    return k
end scopedContainer
''' + projected + '\n' + selection + '\n' + target + '\n' + '\n'.join(handler(source, name) for name in (
            'requireUIUnique', 'requireSelectionCount', 'requireHandoffKind', 'checkedBatchRow',
            'requireHandoffMembership', 'requireCollectionIdentity', 'requireCreationMatch')) + '''
on run
    set request to current application's NSMutableDictionary's dictionary()
    request's setObject:false forKey:"include_notes"
    set selectedItemsFixture to {{"task-a"}}
''' + body + '\nend run'
        self.assertNotIn('tell application', script)
        self.assertNotIn('notes of', script)
        result = subprocess.run(['/usr/bin/osascript', '-'], input=script, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), 'PASS')

    def test_selected_tstk_and_tslt_ordinary_identity_and_notes_nonaccess(self):
        self.native('''
    set failNotes to true
    repeat with k in {«class tstk», «class tslt»}
        set selectedClass to contents of k
        set entries to my selectedTasks(request)
        if (entries's |count|() as integer) is not 1 then error "wrong count"
        if noteReads is not 0 then error "notes read"
    end repeat
    return "PASS"
''')

    def test_explicit_notes_and_empty_selection(self):
        self.native('''
    request's setObject:true forKey:"include_notes"
    set entries to my selectedTasks(request)
    if noteReads is not 1 then error "wrong notes count"
    set row to (entries's objectAtIndex:0)'s objectForKey:"row"
    if (row's objectAtIndex:2) as text is not "雪" & linefeed & "🐢" then error "notes changed"
    set selectedItemsFixture to {}
    set entries to my selectedTasks(request)
    if (entries's |count|() as integer) is not 0 then error "wrong empty count"
    return "PASS"
''')

    def test_25_and_26_selection_count_before_notes(self):
        self.native('''
    set selectedItemsFixture to {}
    repeat with i from 1 to 25
        set end of selectedItemsFixture to {"task-" & i}
    end repeat
    set entries to my selectedTasks(request)
    if (entries's |count|() as integer) is not 25 then error "wrong maximum"
    set end of selectedItemsFixture to {"task-26"}
    set observed to 0
    try
        my selectedTasks(request)
    on error number code
        set observed to code
    end try
    if observed is not 7113 or noteReads is not 0 then error "oversize not rejected"
    return "PASS"
''')

    def test_duplicate_selection_and_duplicate_membership_rejected(self):
        self.native('''
    repeat with duplicateSelection in {true, false}
        set selectedItemsFixture to {{"task-a"}}
        set lookupCount to 1
        if contents of duplicateSelection then
            set end of selectedItemsFixture to {"task-a"}
        else
            set lookupCount to 2
        end if
        set observed to 0
        try
            my selectedTasks(request)
        on error number code
            set observed to code
        end try
        if observed is not 7106 then error "duplicate not rejected"
    end repeat
    return "PASS"
''')

    def test_project_wrapper_unsupported_object_and_missing_id(self):
        self.native('''
    repeat with k in {«class tspt», «class tsaa», «class tslt»}
        set selectedClass to contents of k
        set selectedItemsFixture to {{"project-a"}}
        set observed to 0
        try
            my selectedTasks(request)
        on error number code
            set observed to code
        end try
        if observed is not 7104 then error "project or wrong class admitted"
    end repeat
    set selectedClass to «class tslt»
    set selectedItemsFixture to {{missing value}}
    set observed to 0
    try
        my selectedTasks(request)
    on error number code
        set observed to code
    end try
    if observed is not 7105 then error "missing ID admitted"
    return "PASS"
''')

    def test_navigation_typed_targets_and_duplicate_guard(self):
        self.native('''
    repeat with k in {"task", "project", "area"}
        request's setObject:(contents of k) forKey:"kind"
        request's setObject:((contents of k) & "-a") forKey:"id"
        my navigationTarget(request)
    end repeat
    request's setObject:"task" forKey:"kind"
    request's setObject:"project-a" forKey:"id"
    set observed to 0
    try
        my navigationTarget(request)
    on error number code
        set observed to code
    end try
    if observed is not 7104 then error "project coerced into task"
    request's setObject:"task-a" forKey:"id"
    set lookupCount to 2
    set observed to 0
    try
        my navigationTarget(request)
    on error number code
        set observed to code
    end try
    if observed is not 7106 then error "duplicate target admitted"
    return "PASS"
''')

    def test_actual_collection_identity_guard_rejects_coercion_and_mismatch(self):
        self.native('''
    my requireCollectionIdentity("project", «class tspt», 1, "project-a", "project-a")
    my requireCollectionIdentity("area", «class tsaa», 1, "area-a", "area-a")
    repeat with scenario in {1, 2, 3}
        set observed to 0
        try
            if (contents of scenario) is 1 then my requireCollectionIdentity("project", «class tslt», 1, "project-a", "project-a")
            if (contents of scenario) is 2 then my requireCollectionIdentity("area", «class tsaa», 1, "AREA-A", "area-a")
            if (contents of scenario) is 3 then my requireCollectionIdentity("area", «class tsaa», 2, "area-a", "area-a")
        on error number code
            set observed to code
        end try
        if observed is 0 then error "identity not rejected"
    end repeat
    return "PASS"
''')

    def test_production_dispatch_preview_show_and_ambiguous_failure_without_ui(self):
        source = SCRIPT.read_text()
        branch = source[source.index('            if operation is "prepare_show"'):source.index('            else if operation is "create"')]
        branch += '\nend if\n'
        branch = branch.replace('(application id "com.culturedcode.ThingsMac" is running)', 'appRunning')
        branch = branch.replace('tell application id "com.culturedcode.ThingsMac" to show targetItem', 'my observedShow(targetItem)')
        self.native('''
    request's setObject:"task" forKey:"kind"
    request's setObject:"task-a" forKey:"id"
    repeat with op in {"prepare_show", "show_item"}
        set operation to contents of op
        request's setObject:"preview" forKey:"execution"
        if operation is "show_item" then request's setObject:"show" forKey:"execution"
        set response to current application's NSMutableDictionary's dictionary()
        set uiStarted to false
''' + branch + '''
        if operation is "prepare_show" and showCount is not 0 then error "preview showed item"
        if operation is "show_item" and showCount is not 1 then error "wrong show count"
    end repeat
    set showCount to 0
    set failShow to true
    set observed to 0
    try
''' + branch + '''
    on error number code
        set observed to code
    end try
    if observed is not -1712 or showCount is not 1 or not uiStarted then error "retry or uncertainty lost"
    set operation to "selected_tasks"
    set appRunning to false
    set observed to 0
    try
''' + branch + '''
    on error number code
        set observed to code
    end try
    if observed is not -600 then error "closed app launched"
    return "PASS"
''')


class UIProtocolTests(unittest.TestCase):
    def test_synthetic_sdk_ui_check_is_counts_only(self):
        result = subprocess.run([sys.executable, 'scripts/check_ui.py', '--fake'], capture_output=True,
                                text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        body = json.loads(result.stdout)
        self.assertEqual(body['status'], 'PASS')
        self.assertEqual(body['checks']['tools'], 35)
        self.assertEqual(body['checks']['live_ui_actions'], 0)
        for private in ('synthetic-a', 'Original notes', 'PRIVATE_LOG_SENTINEL', 'project-a'):
            self.assertNotIn(private, result.stdout + result.stderr)

    def test_mcp_selection_budget_covers_both_content_copies(self):
        import anyio
        from mcp import types
        from things3_everywhere.server import build_server
        ids = [f'task-{i}' for i in range(25)]
        body = selected_response({'ok': True, 'results': [found(id, notes=True, text='\x01' * 13000) for id in ids]}, True)
        service = Mock()
        service.get_selected_tasks.return_value = body
        server = build_server(service)
        request = types.CallToolRequest(params=types.CallToolRequestParams(
            name='things_get_selected_tasks', arguments={'include_notes': True}))
        async def run():
            return await server.request_handlers[types.CallToolRequest](request)
        response = anyio.run(run).root
        self.assertTrue(response.isError)
        self.assertEqual(response.structuredContent['error']['code'], 'SELECTION_LIMIT')
        self.assertNotIn('tasks', response.structuredContent)
