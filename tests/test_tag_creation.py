from copy import deepcopy
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from things3_everywhere.errors import BridgeError
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import dispatch, TOOL_DEFINITIONS
from things3_everywhere.tag_creation import request_value, preflight_record, tag_record, _attempt
from things3_everywhere.transport import AppleScriptTransport, dictionary_summary
from things3_everywhere.safety import WritePolicy
from things3_everywhere.workspace import checked_rows, WorkspaceReads
from tag_creation_fixture import TagFixture
from tag_native_fixture import native_tag

TITLE = 'Synthetic 雪 🐢 tag'
REQUEST = {'fields': {'title': TITLE}}
NATIVE = {'operation': 'create_tag', **REQUEST, 'execution': 'execute'}


class TagCreationTests(unittest.TestCase):
    def setUp(self):
        self.f = TagFixture()
        self.service = ThingsService(self.f.adapter, self.f.policy)

    def code(self, expected, fn):
        with self.assertRaises(BridgeError) as caught:
            fn()
        self.assertEqual(caught.exception.code, expected)
        return caught.exception

    def test_exact_unicode_title_and_limits(self):
        for title in (TITLE, 'x'*80, '🐢'*80, 'e\u0301'):
            self.assertEqual(request_value({'title': title}), {'fields': {'title': title}})
        self.assertEqual(len('Things3 Everywhere Tranche 33 tag acceptance — 20261118 — 9be42c'), 64)

    def test_invalid_titles_and_unknown_fields(self):
        for title in ('', ' ', 'x'*81, ' a', 'a ', 'a,b', 'a\nb', 'a\rb', 'a\u2028b', 'a\x85b', '\x00', '\ud800', None, 3):
            with self.subTest(title=repr(title)):
                self.code('INVALID_INPUT', lambda: request_value({'title': title}))
        for key in ('parent', 'parent_tag_id', 'notes', 'tags', 'deadline', 'children', 'when', 'url'):
            self.code('UNSUPPORTED_FIELD', lambda: request_value({'title': TITLE, key: ''}))
        for fields in (None, [], {}, 'name'):
            self.code('INVALID_INPUT', lambda: request_value(fields))
        for args in ({**REQUEST, 'parent_tag_id': 'other'}, {'fields': {'title': TITLE, 'parent': 'other'}}, {**REQUEST, 'raw': 'x'}):
            self.assertTrue(dispatch(self.service, 'things_create_tag', args)[1])
        self.assertEqual(self.f.calls, [])

    def test_preview_no_dispatch_with_either_policy(self):
        for enabled in (False, True):
            f = TagFixture(enabled); service = ThingsService(f.adapter, f.policy)
            p = service.create_tag(**REQUEST)
            self.assertEqual(p['normalized_request'], REQUEST)
            self.assertEqual(p['expected_properties'], {'name': TITLE, 'parent_tag_id': None})
            self.assertEqual(p['execution_blockers'], [] if enabled else ['READ_ONLY'])
            self.assertFalse(p['mutated'])
            self.assertEqual(f.dispatches, 0)
            self.assertEqual([r['operation'] for r in f.calls], ['prepare_tag'])

    def test_readonly_execution_never_reaches_native(self):
        f = TagFixture(False)
        self.code('READ_ONLY', lambda: ThingsService(f.adapter, f.policy).create_tag(**REQUEST, execution='execute'))
        self.assertEqual(f.calls, [])

    def test_one_dispatch_exact_returned_identity(self):
        result = self.service.create_tag(**REQUEST, execution='execute')
        self.assertEqual(result['outcome'], 'verified')
        self.assertEqual(result['id'], 'created-tag')
        self.assertEqual(result['tag'], {'kind': 'tag', 'id': 'created-tag', 'name': TITLE, 'parent_tag_id': None,
                         'class_code': 'tstg', 'typed_matches': 1, 'membership': 'application_tags'})
        self.assertEqual(self.f.dispatches, 1)
        self.assertEqual([r['operation'] for r in self.f.calls], ['prepare_tag', 'create_tag', 'inspect_tag'])

    def test_duplicate_and_ambiguous_names_block_without_dispatch(self):
        for name, code in ((TITLE, 'TAG_NAME_EXISTS'), (TITLE.swapcase(), 'TAG_NAME_AMBIGUOUS')):
            self.f.tags = {'old': {'name': name}}
            p = self.service.create_tag(**REQUEST)
            self.assertIn(code, p['execution_blockers'])
            self.code(code, lambda: self.service.create_tag(**REQUEST, execution='execute'))
        self.assertEqual(self.f.dispatches, 0)

    def test_final_native_collision_stops_before_make(self):
        self.f.final_collision = True
        e = self.code('TAG_NAME_AMBIGUOUS', lambda: self.service.create_tag(**REQUEST, execution='execute'))
        self.assertEqual(e.outcome, 'not_attempted')
        self.assertEqual(self.f.dispatches, 0)

    def test_incomplete_malformed_or_over_budget_preflight(self):
        base = {'scanned_count': 0, 'exact_name_matches': 0, 'ambiguous_name_matches': 0, 'scope': 'application_tags', 'complete': True}
        for change in ({'complete': False}, {'scanned_count': 501}, {'scanned_count': True}, {'exact_name_matches': 1}, {'scope': 'other'}, {'extra': 1}):
            self.f.preflight_override = {'ok': True, 'preflight': {**base, **change}}
            self.code('INVALID_RESPONSE', lambda: self.service.create_tag(**REQUEST, execution='execute'))
        self.assertEqual(self.f.dispatches, 0)

    def test_collection_read_errors_stop_without_dispatch(self):
        for native, expected in ((-1743, 'PERMISSION_DENIED'), (-1708, 'UNSUPPORTED_INTERFACE'), (-1728, 'PROPERTY_UNAVAILABLE'), (7111, 'SNAPSHOT_LIMIT'), (7206, 'TAG_HIERARCHY_INVALID')):
            self.f.preflight_override = {'ok': False, 'error_number': native}
            self.code(expected, lambda: self.service.create_tag(**REQUEST, execution='execute'))
        self.assertEqual(self.f.dispatches, 0)

    def test_missing_or_invalid_creation_id_retains_acknowledgment(self):
        for id in (None, '', 'bad/id', 9):
            f = TagFixture();f.returned_id=id
            e = self.code('WRITE_UNVERIFIED', lambda: ThingsService(f.adapter, f.policy).create_tag(**REQUEST, execution='execute'))
            self.assertEqual(e.outcome, 'accepted_unverified')
            self.assertIsNone(e.affected_id)
            self.assertEqual(f.dispatches, 1)

    def test_valid_wrong_id_never_recovers_by_name(self):
        self.f.returned_id='wrong-tag'
        e = self.code('WRITE_UNVERIFIED', lambda: self.service.create_tag(**REQUEST, execution='execute'))
        self.assertEqual(e.affected_id, 'wrong-tag')
        self.assertEqual(self.f.calls[-1], {'id': 'wrong-tag', 'operation': 'inspect_tag'})
        self.assertEqual(self.f.dispatches, 1)

    def test_timeout_after_possible_dispatch_has_no_retry(self):
        self.f.native_error = subprocess.TimeoutExpired(['synthetic'], 20)
        e=self.code('TIMEOUT', lambda: self.service.create_tag(**REQUEST, execution='execute'))
        self.assertEqual(e.outcome, 'unknown')
        self.assertEqual(self.f.dispatches, 1)
        self.assertEqual(len(self.f.calls), 2)

    def test_acknowledged_native_error_preserves_valid_id(self):
        self.f.create_override={'ok':False,'write_started':True,'creation_acknowledged':True,'id':'created-tag','error_number':7104}
        e=self.code('WRITE_UNVERIFIED', lambda:self.service.create_tag(**REQUEST,execution='execute'))
        self.assertEqual(e.outcome,'accepted_unverified');self.assertEqual(e.affected_id,'created-tag')
        self.assertEqual(self.f.dispatches,1)

    def test_malformed_ack_and_unexpected_failure_do_not_retry(self):
        self.f.create_override={'ok':True,'write_started':True}
        e=self.code('WRITE_UNCERTAIN',lambda:self.service.create_tag(**REQUEST,execution='execute'))
        self.assertEqual(e.outcome,'unknown');self.assertEqual(self.f.dispatches,1)
        self.f.tags.clear()
        self.f.native_error=RuntimeError('PRIVATE')
        e=self.code('WRITE_UNCERTAIN',lambda:self.service.create_tag(**REQUEST,execution='execute'))
        self.assertEqual(e.outcome,'unknown');self.assertNotIn('PRIVATE',str(e))

    def test_typed_identity_name_and_parent_failures(self):
        valid={'ok':True,'tag':{'kind':'tag','id':'created-tag','name':TITLE,'parent_tag_id':None},'class_code':'tstg','typed_matches':1,'membership':'application_tags'}
        changes=[{'class_code':c} for c in ('tstk','tslt','tspt','tsaa','cobj')]
        changes += [{'typed_matches':n} for n in (0,2,True)] + [{'membership':'other'}]
        for change in changes+[{'tag':{**valid['tag'],key:value}} for key,value in [('id','wrong'),('kind','task'),('name','Wrong'),('parent_tag_id','parent')]]:
            with self.subTest(change=change):
                self.f.tags.clear()
                self.f.override={**valid,**change}
                e=self.code('WRITE_UNVERIFIED',lambda:self.service.create_tag(**REQUEST,execution='execute'))
                self.assertEqual(e.outcome,'accepted_unverified');self.assertEqual(e.affected_id,'created-tag')
        self.f.tags.clear()
        self.f.override={'ok':False,'error_number':-1708}
        self.code('WRITE_UNVERIFIED',lambda:self.service.create_tag(**REQUEST,execution='execute'))

    def test_missing_parent_is_error_not_absence(self):
        row={'kind':'tag','id':'created-tag','name':TITLE}
        self.code('INVALID_RESPONSE',lambda:tag_record({'tag':row,'class_code':'tstg','typed_matches':1,'membership':'application_tags'},'created-tag'))

    def test_attempt_slot_and_shared_write_lock_fail_closed(self):
        _attempt.acquire()
        try:self.code('TAG_CREATION_BUSY',lambda:self.service.create_tag(**REQUEST))
        finally:_attempt.release()
        from threading import Thread, Event
        held, release = Event(), Event()
        def hold():
            with self.service._writes:
                held.set()
                release.wait(5)
        worker = Thread(target=hold)
        worker.start()
        self.assertTrue(held.wait(5))
        try:self.code('TAG_CREATION_BUSY',lambda:self.service.create_tag(**REQUEST))
        finally:
            release.set()
            worker.join(5)
        self.assertEqual(self.f.calls,[])
        self.assertEqual(self.service.create_tag(**REQUEST)['outcome'],'preview')

    def test_missing_dispatcher_rejects_before_tag_preflight(self):
        from things3_everywhere.adapter import ThingsAppleScriptAdapter
        adapter = ThingsAppleScriptAdapter(self.f.policy, transport=self.f.transport)
        service = ThingsService(adapter, self.f.policy)
        for availability in ([False], [True, False]):
            with self.subTest(availability=availability), patch('os.access', side_effect=availability):
                self.code('SCRIPT_UNAVAILABLE', lambda: service.create_tag(**REQUEST, execution='execute'))
        self.assertEqual(self.f.calls, [])

    def test_missing_native_interface_rejects_before_subprocess(self):
        f=TagFixture();f.transport.preflight=lambda:{}
        self.code('UNSUPPORTED_INTERFACE',lambda:ThingsService(f.adapter,f.policy).create_tag(**REQUEST))
        self.assertEqual(f.calls,[])

    def test_transport_rejects_raw_fields_and_default_write(self):
        for op,args in [('prepare_tag',{'fields':{'title':TITLE,'parent':'x'}}),('inspect_tag',{'id':'tag','raw':1}),('create_tag',REQUEST)]:
            with self.assertRaises(BridgeError):self.f.transport.call(op,args)
        self.assertEqual(self.f.calls,[])

    def test_permission_failure_no_retry_and_sanitized_errors(self):
        self.f.create_override={'ok':False,'write_started':False,'error_number':-1743}
        e=self.code('PERMISSION_DENIED',lambda:self.service.create_tag(**REQUEST,execution='execute'))
        self.assertEqual(e.outcome,'not_attempted')
        self.assertEqual(len(self.f.calls),2)

    def test_old_public_contracts_preserved_exactly(self):
        from contract_fixture import before_tag_creation
        from hashlib import sha256
        self.assertEqual(sha256(json.dumps(before_tag_creation(TOOL_DEFINITIONS), sort_keys=True).encode()).hexdigest(),
                         '61217680e57e8430430746fe9254e6423875baefb1a6681a884c61f23c373df4')

    def test_metadata_preserves_restrictions_and_tag_provenance(self):
        from things3_everywhere.capabilities import operation_capabilities
        ops=operation_capabilities(WritePolicy(False))['operations']
        self.assertEqual(len(ops),63)
        self.assertNotIn('unsupported.create_tag',ops)
        self.assertEqual(ops['create.tag']['acceptance'], 'live_verified')
        self.assertEqual(ops['create.tag']['evidence_scope'], 'tranche33_top_level')
        self.assertEqual(ops['create.tag']['execution_blockers'],['READ_ONLY'])
        self.assertEqual(ops['create.tag']['constraints']['organization'],'unsupported')
        self.assertEqual(ops['discover.collections']['constraints']['tag_hierarchy'],'checked;live_roots')
        self.assertIn('RECURRENCE_UNSAFE',ops['existing.complete']['execution_blockers'])
        self.assertIn('SCHEDULING_UNVERIFIED',ops['create.scheduled']['execution_blockers'])

    def test_synthetic_mcp_checker_has_no_live_mode(self):
        import os,sys
        r=subprocess.run([sys.executable,'scripts/check_tag_creation.py','--fake'],capture_output=True,timeout=60,
            env={**os.environ,'PYTHONPATH':'src','THINGS_ALLOW_WRITES':'false'})
        self.assertEqual(r.returncode,0,r.stderr.decode())
        report=json.loads(r.stdout)
        self.assertEqual(report['status'],'PASS')
        self.assertEqual(report['tools'],23)
        self.assertEqual(report['operations'],63)
        self.assertEqual(report['real_creation_attempts'],0)
        self.assertNotIn('--live',Path('scripts/check_tag_creation.py').read_text())
