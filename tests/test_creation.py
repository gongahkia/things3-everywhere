"""Destination creation: real service/adapter, synthetic transport only."""
import copy
import contextlib
import io
import json
import subprocess
import shutil
import tempfile
import sys
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from applescript_test_support import app_free_handlers, requires_things_dictionary

from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere import cli
from things3_everywhere.cli import summarize
from things3_everywhere.errors import BridgeError
from things3_everywhere.safety import WritePolicy
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import dispatch
from things3_everywhere.transport import AppleScriptTransport, SCRIPT
from things3_everywhere.url_creation import ProjectURLTransport
from test_adapter import response


INBOX = {"kind": "builtin", "id": "Inbox"}
PROJECT = {"kind": "project", "id": "project-a"}
AREA = {"kind": "area", "id": "area-a"}


from creation_fixture import CreationTransport
from temp_support import temp_folder


class FakeProjectURL(ProjectURLTransport):
    """The real pre-dispatch destination checks; a synthetic dispatch replaces the URL and callback.

    The service delegates URL-backend destination validation to this transport, so the
    fake must keep the real contract: validate before and after reserving the receiver.
    """
    def __init__(self, transport, validate_destination):
        super().__init__(WritePolicy(True), validate_destination=validate_destination)
        self.transport = transport

    def create_task(self, fields, destination, *, execution="preview"):
        self._validate(destination, fields)  # before reserving the receiver
        self._validate(destination, fields)  # after reserving, immediately before dispatch
        return self.transport.call('create', {'fields': fields, 'destination': destination, 'execution': execution})['id']


# URL-backend execution: one service-delegated validation before and one after receiver reservation.
URL_VALIDATIONS = ['prepare_creation', 'prepare_creation']


class CreationTests(unittest.TestCase):
    def setUp(self):
        self.transport = CreationTransport()
        self.adapter = ThingsAppleScriptAdapter(WritePolicy(True), transport=self.transport)
        self.adapter.url_transport = FakeProjectURL(self.transport, self.adapter.prepare_creation)
        self.service = ThingsService(self.adapter, WritePolicy(True))

    def call(self, destination=None, execution='preview', fields=None):
        return self.service.create_task(fields or {'title': 'Synthetic'}, execution, destination)

    def error(self, code, action):
        with self.assertRaises(BridgeError) as caught:
            action()
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def writes(self):
        return [p for op, p in self.transport.calls if op == 'create']

    def test_legacy_and_explicit_inbox_defaults(self):
        omitted = self.call()
        explicit = self.call(INBOX)
        self.assertEqual(omitted, explicit)
        self.assertEqual(omitted['fields'], {'title': 'Synthetic'})
        self.assertEqual(omitted['default_properties'], {'notes': '', 'tags': [], 'deadline': None, 'status': 'open'})
        self.assertEqual(self.writes(), [])

    def test_each_destination_single_dispatch_exact_id_content_and_placement(self):
        fields = {'title': 'Synthetic 雪 " \\', 'notes': 'first\nsecond 🐢 "\\',
                  'tags': ['Existing'], 'deadline': '2032-02-29'}
        for d in (None, INBOX, PROJECT, {'kind': 'project', 'id': 'project-b'}):
            self.transport.calls.clear()
            supported_fields = fields if d is None or d == INBOX else {'title': fields['title']}
            preview = self.call(d, fields=supported_fields)
            defaults = ({'status': 'open'} if d is None or d == INBOX
                        else {'notes': '', 'tags': [], 'deadline': None, 'status': 'open'})
            self.assertEqual(preview['default_properties'], defaults)
            self.assertEqual(self.writes(), [])
            result = self.call(d, 'execute', supported_fields)
            self.assertEqual(result['outcome'], 'verified')
            self.assertEqual(result['task']['recurrence'], 'unknown')
            self.assertEqual(len(self.writes()), 1)
            self.assertEqual(self.transport.calls[-1], ('inspect_creation', {'id': 'new-task', 'destination': d or INBOX}))
            self.assertEqual(result['destination'], d or INBOX)
            for k, value in {**defaults, **supported_fields}.items():
                self.assertEqual(result['task'][k], value)
            self.assertEqual(result['verified_properties'],
                             ['notes', 'tags', 'deadline', 'status', 'title', 'id', 'kind', 'destination'])

    def test_preview_readonly_and_enabled_never_dispatches(self):
        for enabled in (False, True):
            service = ThingsService(self.adapter, WritePolicy(enabled))
            for d in (INBOX, PROJECT, AREA):
                result = service.create_task({'title': 'Synthetic'}, destination=d)
                self.assertEqual(result['execution_blockers'], ([] if enabled else ['READ_ONLY']))
                self.assertFalse(result['mutated'])
        self.assertEqual(self.writes(), [])

    def test_invalid_destinations_and_fields_rejected_by_schema_and_service(self):
        for d in ({}, {'kind': 'project'}, {'kind': 'project', 'id': 'a', 'name': 'conflict'},
                  {'kind': 'tag', 'id': 'tag-a'}, {'kind': 'builtin', 'id': 'Today'},
                  {'kind': 'area', 'id': 'a"\n'}, {'kind': 'area', 'id': ''}):
            self.error('INVALID_INPUT', lambda: self.call(d))
            result, failed = dispatch(self.service, 'things_create_task', {'fields': {'title': 'T'}, 'destination': d})
            self.assertTrue(failed)
        for fields in ({'title': 'T', 'destination': PROJECT}, {'title': 'T', 'deadline': '2031-02-29'},
                       {'title': 'T', 'deadline': '2030-01-01T10:00:00'}, {'title': 'T', 'tags': ['a,b']},
                       {'title': 'T', 'tags': [' a']}, {'title': 'T', 'tags': ['a', 'a']}):
            _, failed = dispatch(self.service, 'things_create_task', {'fields': fields})
            self.assertTrue(failed)
        _, failed = dispatch(self.service, 'things_update_task', {'id': 'task', 'fields': {'title': 'T'}, 'destination': PROJECT})
        self.assertTrue(failed)
        self.assertEqual(self.writes(), [])

    def test_area_ids_are_typed_unique_and_duplicate_names_do_not_select(self):
        self.transport.containers['area-b'] = ('area', 'Same name', None)
        for dest in (AREA, {'kind': 'area', 'id': 'area-b'}):
            result = self.call(dest, 'execute')
            self.assertEqual(result['destination'], dest)
        for dest, code in (({'kind': 'area', 'id': 'absent'}, 'NOT_FOUND'),
                           ({'kind': 'area', 'id': 'project-a'}, 'ITEM_KIND_UNSUPPORTED')):
            before = len(self.writes())
            self.error(code, lambda: self.call(dest, 'execute'))
            self.assertEqual(len(self.writes()), before)
        original = self.transport.call
        def ambiguous(op, payload):
            if op == 'prepare_creation':
                raise BridgeError('IDENTITY_CONFLICT', 'Synthetic ambiguous area ID')
            return original(op, payload)
        self.transport.call = ambiguous
        self.error('IDENTITY_CONFLICT', lambda: self.call(AREA, 'execute'))
        self.assertEqual(len(self.writes()), 2)

    def test_missing_wrong_kind_and_ineligible_no_dispatch(self):
        for d, code in (({'kind': 'project', 'id': 'absent'}, 'NOT_FOUND'),
                        ({'kind': 'project', 'id': 'area-a'}, 'ITEM_KIND_UNSUPPORTED')):
            self.error(code, lambda: self.call(d, 'execute'))
        for status in ('completed', 'canceled', None):
            self.transport.containers['project-a'] = ('project', 'Name', status)
            self.error('DESTINATION_INELIGIBLE', lambda: self.call(PROJECT, 'execute'))
        self.assertEqual(self.writes(), [])

    def test_destination_and_tags_revalidated_after_preview(self):
        self.call(PROJECT, fields={'title': 'T', 'tags': ['Existing']})
        del self.transport.containers['project-a']
        self.error('NOT_FOUND', lambda: self.call(PROJECT, 'execute'))
        self.error('UNKNOWN_TAG', lambda: self.call(INBOX, 'execute', {'title': 'T', 'tags': ['Missing']}))
        self.assertEqual(self.writes(), [])

    def test_invalid_resolved_identity_status_or_missing_properties(self):
        for resolved in ({}, {**PROJECT, 'name': 'Name', 'status': 'completed', 'recurrence': 'unknown'},
                         {**AREA, 'name': 'Name', 'recurrence': 'unknown'}):
            self.transport.call = Mock(return_value={'destination': resolved})
            self.error('INVALID_RESPONSE', lambda: self.call(PROJECT, 'execute'))

    def test_wrong_or_unavailable_placement_never_verified_retains_id(self):
        for d, placement in ((PROJECT, {'project_id': 'other', 'area_id': None, 'inbox': False, 'inbox_matches': 0, 'project_matches': 0}),
                             (AREA, {'project_id': 'nested-project', 'area_id': 'area-a', 'inbox': False}),
                             (INBOX, {'project_id': None, 'area_id': None, 'inbox': False}),
                             (AREA, {'area_id': 'area-a'}), (PROJECT, None)):
            self.transport.override = {'placement': placement}
            if d == AREA:
                self.transport.created = {'kind': 'to do', 'row': ['new-task', 'Synthetic', '', 'open', [], None]}
                error = self.error('WRITE_UNVERIFIED', lambda: self.service._verify_written_task('new-task', {'title': 'Synthetic'}, destination=d))
            else:
                error = self.error('WRITE_UNVERIFIED', lambda: self.call(d, 'execute'))
            self.assertEqual(error.public()['id'], 'new-task')
            self.assertEqual(error.outcome, 'accepted_unverified')
            self.assertNotIn('id', summarize({'error': error.public()})['error'])
        self.assertEqual(len(self.writes()), 3)

    def test_missing_content_kind_or_mismatched_id_never_verified(self):
        for override in ({'kind': 'project'}, {'row': ['other', 'Synthetic', '', 'open', [], None]},
                         {'row': ['new-task', 'Synthetic', None, 'open', [], None]},
                         {'row': ['new-task', 'Synthetic', '', 'open', ['Inherited'], None]},
                         {'row': ['new-task', 'Synthetic', '', 'completed', [], None]}):
            self.transport.override = override
            self.error('WRITE_UNVERIFIED', lambda: self.call(PROJECT, 'execute'))
        self.assertEqual(len(self.writes()), 5)

    def test_failed_readback_is_accepted_unverified_without_retry(self):
        original = self.transport.call
        def call(op, payload):
            if op == 'inspect_creation':
                raise BridgeError('TIMEOUT', 'Synthetic timeout')
            return original(op, payload)
        self.transport.call = call
        error = self.error('WRITE_UNVERIFIED', lambda: self.call(PROJECT, 'execute'))
        self.assertEqual(error.affected_id, 'new-task')
        self.assertEqual(len(self.writes()), 1)

    def test_timeout_and_missing_or_malformed_id_no_retry_or_compensation(self):
        for receipt in ('', None, 'malformed private id'):
            self.transport.receipt = receipt
            self.transport.calls.clear()
            self.error('WRITE_UNVERIFIED', lambda: self.call(PROJECT, 'execute'))
            self.assertEqual(len(self.writes()), 1)
            self.assertNotIn('inspect_creation', [op for op, _ in self.transport.calls])
        self.transport.failure = BridgeError('TIMEOUT', 'Synthetic timeout', outcome='unknown')
        error = self.error('TIMEOUT', lambda: self.call(PROJECT, 'execute'))
        self.assertEqual(error.outcome, 'unknown')
        self.assertTrue(all(op in ('prepare_creation', 'create', 'inspect_creation') for op, _ in self.transport.calls))

    def test_readonly_at_service_adapter_and_transport_boundaries(self):
        for d in (INBOX, PROJECT, AREA):
            self.error('READ_ONLY', lambda: ThingsService(self.adapter).create_task({'title': 'T'}, 'execute', d))
            self.error('READ_ONLY', lambda: ThingsAppleScriptAdapter(transport=self.transport).create_task({'title': 'T'}, execution='execute', destination=d))
            run = Mock()
            self.error('READ_ONLY', lambda: AppleScriptTransport(run=run).call('create', {'fields': {'title': 'T'}, 'execution': 'execute', 'destination': d}))
            run.assert_not_called()
        self.assertEqual(self.transport.calls, [])

    def test_transport_preserves_destination_on_stdin_and_uncertain_errors(self):
        for d in (INBOX,):
            run = Mock(return_value=response({'ok': True, 'id': 'new-task'}))
            transport = AppleScriptTransport(WritePolicy(True), run=run, preflight=lambda: None)
            transport.call('create', {'fields': {'title': 'T'}, 'execution': 'execute', 'destination': d})
            self.assertEqual(json.loads(run.call_args.kwargs['input'])['destination'], d)
            self.assertNotIn(d['id'], str(run.call_args.args))
        for number, started, outcome in ((7116, False, 'not_attempted'), (7102, False, 'not_attempted'), (-1712, True, 'unknown')):
            run = Mock(return_value=response({'ok': False, 'error_number': number, 'write_started': started}))
            transport = AppleScriptTransport(WritePolicy(True), run=run, preflight=lambda: None)
            with self.assertRaises(BridgeError) as caught:
                transport.call('create', {'fields': {'title': 'T'}, 'execution': 'execute', 'destination': INBOX})
            self.assertEqual(caught.exception.outcome, outcome)
            run.assert_called_once()

    def test_real_cli_service_adapter_transport_preserve_project_and_resource(self):
        # fixed Inbox observation reproduces the live failure independently of the
        # requested parent. Nothing executes the runner's AppleScript command.
        observed = []
        url_calls = []
        class URL(ProjectURLTransport):
            def create_task(self, fields, destination, *, execution):
                self._validate(destination, fields)
                self._validate(destination, fields)
                url_calls.append((fields, destination, execution))
                return 'synthetic-created'
        def capture(command, **kwargs):
            payload = json.loads(kwargs['input'])
            observed.append((command, payload))
            if payload['operation'] == 'prepare_creation':
                return response({'ok': True, 'destination': {**PROJECT, 'name': 'Duplicate name',
                                'status': 'open', 'recurrence': 'unknown'}})
            if payload['operation'] == 'create':
                return response({'ok': True, 'id': 'synthetic-created'})
            if payload['operation'] == 'inspect_creation':
                return response({'ok': True, 'kind': 'to do',
                                 'row': ['synthetic-created', 'Synthetic', '', 'open', [], None],
                                 'placement': {'inbox': True, 'project_id': None, 'area_id': None, 'inbox_matches': 1, 'project_matches': 0}})
            self.fail('Unexpected transport operation')
        # command-line writes need an approved session; a software key stands in for Touch ID.
        from test_assistant_approval import SoftwareApprover
        from things3_everywhere.local_approval import Approvals
        from things3_everywhere.permissions import SessionPolicy
        approvals = Approvals(SoftwareApprover(), folder=temp_folder(self))
        approvals.start_session(['create_tasks'], 5)
        policy = SessionPolicy({})
        transport = AppleScriptTransport(policy, run=capture, preflight=lambda: None)
        adapter = ThingsAppleScriptAdapter(policy, transport=transport)
        adapter.url_transport = URL(policy, validate_destination=adapter.prepare_creation)
        service = ThingsService(adapter, policy)
        request = {'fields': {'title': 'Synthetic'}, 'destination': PROJECT, 'execution': 'execute'}
        output = io.StringIO()
        with patch.object(cli, 'live_service', return_value=service), \
                patch('things3_everywhere.assistant.Approvals', return_value=approvals), \
                patch('sys.argv', ['things3-everywhere', 'call', 'things_create_task']), \
                patch('sys.stdin', io.StringIO(json.dumps(request))), contextlib.redirect_stdout(output):
            with self.assertRaises(SystemExit) as exited:
                cli.main()
        self.assertEqual(exited.exception.code, 1)
        error = json.loads(output.getvalue())['error']
        self.assertEqual(error['outcome'], 'accepted_unverified')
        self.assertEqual(error['verification_stage'], 'destination_comparison')
        self.assertEqual(error['verification_code'], 'PLACEMENT_UNVERIFIED')
        self.assertEqual(error['id'], 'synthetic-created')
        self.assertEqual([p['operation'] for _, p in observed], URL_VALIDATIONS + ['inspect_creation'])
        self.assertEqual(url_calls, [(request['fields'], PROJECT, 'execute')])
        for command, payload in observed:
            self.assertEqual(command, ['/usr/bin/osascript', str(SCRIPT)])
            self.assertEqual(SCRIPT.resolve(), Path(cli.__file__).with_name('things.applescript').resolve())
            if payload['operation'] != 'inspect_creation':
                self.assertEqual(payload['destination'], PROJECT)
                self.assertEqual(payload['fields'], request['fields'])
        self.assertEqual(observed[-1][1], {'operation': 'inspect_creation', 'id': 'synthetic-created', 'destination': PROJECT})

    def test_inbox_disagreement_or_unavailable_membership_never_verified(self):
        for placement in ({'project_id': PROJECT['id'], 'area_id': None, 'inbox': True},
                          {'project_id': PROJECT['id'], 'area_id': None},
                          {'project_id': PROJECT['id'], 'area_id': None, 'inbox': None}):
            self.transport.calls.clear()
            self.transport.override = {'placement': placement}
            error = self.error('WRITE_UNVERIFIED', lambda: self.call(PROJECT, 'execute'))
            self.assertEqual(error.affected_id, 'new-task')
            self.assertEqual([op for op, _ in self.transport.calls], URL_VALIDATIONS + ['create', 'inspect_creation'])

    def test_readonly_verification_has_no_mutation_boundary_and_rejects_real_failure_pattern(self):
        # seed a fixed observation; no synthetic creation precedes this read.
        self.transport.created = {'kind': 'to do', 'row': ['new-task', 'Synthetic', '', 'open', [], None],
                                  'placement': {'project_id': None, 'area_id': None, 'inbox': True, 'inbox_matches': 1, 'project_matches': 0}}
        def forbidden(*args, **kwargs):
            self.fail('Read-only verifier reached a mutation')
        self.adapter.create_task = self.adapter.update_task = self.adapter.complete_task = forbidden
        expected = {'title': 'Synthetic', 'notes': '', 'tags': [], 'deadline': None, 'status': 'open'}
        error = self.error('WRITE_UNVERIFIED', lambda: self.service._verify_written_task(
            'new-task', expected, destination=PROJECT))
        self.assertEqual(error.public()['verification_stage'], 'destination_comparison')
        self.assertEqual(error.public()['verification_code'], 'PLACEMENT_UNVERIFIED')
        self.assertEqual(error.affected_id, 'new-task')
        self.assertEqual(self.transport.calls, [('inspect_creation', {'id': 'new-task', 'destination': PROJECT})])

    def test_readonly_verification_accepts_fixed_correct_observation(self):
        self.transport.created = {'kind': 'to do', 'row': ['new-task', 'Synthetic', '', 'open', [], None],
                                  'placement': {'project_id': PROJECT['id'], 'area_id': None, 'inbox': False, 'inbox_matches': 0, 'project_matches': 1}}
        result = self.service._verify_written_task('new-task', {'title': 'Synthetic', 'notes': '',
            'tags': [], 'deadline': None, 'status': 'open'}, destination=PROJECT)
        self.assertEqual(result['outcome'], 'verified')
        self.assertEqual(self.transport.calls, [('inspect_creation', {'id': 'new-task', 'destination': PROJECT})])

    def test_receipt_validation_and_content_mismatch_stages(self):
        error = self.error('WRITE_UNVERIFIED', lambda: self.service._verify_written_task('', {}, destination=PROJECT))
        self.assertEqual(error.public()['verification_stage'], 'receipt_validation')
        self.assertIsNone(error.affected_id)
        self.assertEqual(self.transport.calls, [])
        self.transport.created = {'kind': 'to do', 'row': ['new-task', 'Wrong title', '', 'open', [], None],
                                  'placement': {'project_id': PROJECT['id'], 'area_id': None, 'inbox': False, 'inbox_matches': 0, 'project_matches': 1}}
        error = self.error('WRITE_UNVERIFIED', lambda: self.service._verify_written_task(
            'new-task', {'title': 'Synthetic'}, destination=PROJECT))
        self.assertEqual(error.public()['verification_stage'], 'content_comparison')
        self.assertEqual(error.public()['verification_code'], 'POSTCONDITION_MISMATCH')
        self.assertEqual(error.affected_id, 'new-task')

    def test_readback_failures_keep_safe_stage_and_code(self):
        self.transport.failure = BridgeError('TIMEOUT', 'Synthetic transient failure')
        error = self.error('WRITE_UNVERIFIED', lambda: self.service._verify_written_task('new-task', {}, destination=PROJECT))
        self.assertEqual(error.public()['verification_stage'], 'task_readback')
        self.assertEqual(error.public()['verification_code'], 'TIMEOUT')
        self.assertEqual(error.affected_id, 'new-task')
        self.assertEqual(self.transport.calls, [('inspect_creation', {'id': 'new-task', 'destination': PROJECT})])

    def test_verification_diagnostics_suppress_unknown_codes_and_exception_contents(self):
        for failure in (RuntimeError('private task content /private/path'),
                        BridgeError('PRIVATE_TASK_CONTENT', 'private task content /private/path')):
            self.transport.failure = failure
            error = self.error('WRITE_UNVERIFIED', lambda: self.service._verify_written_task('new-task', {}, destination=PROJECT))
            public = error.public()
            self.assertEqual(public['verification_code'], 'UNCLASSIFIED')
            self.assertEqual(public['verification_stage'], 'task_readback')
            self.assertNotIn('PRIVATE_TASK_CONTENT', json.dumps(public))
            self.assertNotIn('/private/path', json.dumps(public))
            self.assertNotIn('private task content', json.dumps(public))

    def test_summary_does_not_leak_preview_fields_or_destination(self):
        result = summarize(self.call(PROJECT, fields={'title': 'Private', 'notes': 'Private notes'}))
        for private in ('Private', 'project-a', 'Same name'):
            self.assertNotIn(private, json.dumps(result))


class CreationScriptTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "darwin", "Pure AppleScript guard test requires macOS")
    def test_real_identity_tag_and_status_guards_without_things(self):
        source = SCRIPT.read_text()
        guards = app_free_handlers(source, 'requireCreationMatch', 'requireCreationTag', 'requireCreationStatus')
        for handler, arg, expected in (("requireCreationMatch", "0", "7115"),
                                       ("requireCreationMatch", "1", "accepted"),
                                       ("requireCreationMatch", "2", "7112"),
                                       ("requireCreationTag", "0", "7102"),
                                       ("requireCreationTag", "1", "accepted"),
                                       ("requireCreationTag", "2", "7102"),
                                       ("requireCreationStatus", '\"open\"', "accepted"),
                                       ("requireCreationStatus", '\"completed\"', "7116"),
                                       ("requireCreationStatus", '\"canceled\"', "7116"),
                                       ("requireCreationStatus", '\"unknown\"', "7116")):
            script = guards + f'\non run\ntry\nmy {handler}({arg})\nreturn "accepted"\non error number n\nreturn n as text\nend try\nend run\n'
            process = subprocess.run(["/usr/bin/osascript", "-e", script], capture_output=True, timeout=10)
            self.assertEqual(process.returncode, 0)
            self.assertEqual(process.stdout.decode().strip(), expected)


@requires_things_dictionary
@unittest.skipUnless(shutil.which("clang"), "Apple Event capture requires clang")
class CreationEventTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.root = Path(cls.temporary.name)
        cls.capture = cls.root / "capture"
        compiled = subprocess.run(["clang", "-Wno-deprecated-declarations", "-framework", "Carbon",
                                   str(Path(__file__).with_name("capture_applescript.c")), "-o", str(cls.capture)],
                                  capture_output=True, timeout=30)
        if compiled.returncode:
            raise AssertionError("Offline Apple-event recorder did not compile")

    def event(self, kind, deadline=False):
        # execute the production command fragment with synthetic references and an
        # OSA send callback that rejects every event. No create reaches Things.
        source = SCRIPT.read_text()
        fragment = source.split("                    set writeStarted to true\n", 1)[1].split(
            "                    response's setObject:createdID", 1)[0]
        reference = ('list "Inbox"' if kind == "builtin" else f'{kind} id "synthetic-{kind}"')
        script = 'tell application id "com.culturedcode.ThingsMac"\n'
        script += f'    set creationContainer to a reference to {reference}\nend tell\n'
        script += 'set fieldKeys to {"title", "notes", "tags"' + (', "deadline"' if deadline else '') + '}\n'
        script += 'set newTitle to "Synthetic"\nset newNotes to "Synthetic notes"\nset newTags to ""\nset newDeadline to missing value\n'
        script += fragment
        path = self.root / "synthetic.applescript"
        path.write_text(script)
        result = subprocess.run([str(self.capture), str(path)], capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, "Offline event capture failed")
        lines = result.stdout.splitlines()
        self.assertEqual(len(lines), 2, result.stdout)
        self.assertTrue(lines[0].startswith("core/crel "), result.stdout)
        self.assertEqual(lines[1], "execution_status=-1753", "Capture must reject the event")
        self.assertIn("kocl=type(tstk)", lines[0])
        return lines[0]

    def test_project_make_inserts_into_child_collection_of_exact_typed_id(self):
        for deadline in (False, True):
            event = self.event("project", deadline)
            self.assertIn("insh=insl{kobj:obj {form:enum(indx),want:type(tstk)", event)
            self.assertIn("from:obj {form:enum(ID  ),want:type(tspt),seld:utxt[synthetic-project]", event)
            self.assertNotIn("Inbox", event)
            self.assertEqual("dued:" in event, deadline)

    def test_area_make_inserts_into_child_collection_of_exact_typed_id(self):
        event = self.event("area")
        self.assertIn("insh=insl{kobj:obj {form:enum(indx),want:type(tstk)", event)
        self.assertIn("from:obj {form:enum(ID  ),want:type(tsaa),seld:utxt[synthetic-area]", event)
        self.assertNotIn("Inbox", event)

    def test_inbox_make_uses_inbox_child_collection(self):
        event = self.event("builtin")
        self.assertIn("insh=insl{kobj:obj {form:enum(indx),want:type(tstk)", event)
        self.assertIn("from:obj {form:enum(name),want:type(tsls),seld:utxt[Inbox]", event)
