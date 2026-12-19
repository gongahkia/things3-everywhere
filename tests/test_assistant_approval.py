"""Touch ID plan/session approval for command-line assistants, with a software approver.

No real prompt, Secure Enclave key or Things access: a software P-256 key stands in for
the helper, and the synthetic creation transport stands in for Things.
"""

import base64
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from things3_everywhere import assistant
from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.errors import BridgeError
from things3_everywhere.local_approval import Approvals, HelperApprover, canonical, verify_signature
from things3_everywhere.permissions import SessionPolicy
from things3_everywhere.service import ThingsService

from creation_fixture import CreationTransport
from test_creation import FakeProjectURL


PROJECT = {'kind': 'project', 'id': 'project-a'}


def raw_public(key):
    return key.public_key().public_bytes(serialization.Encoding.X962,
                                         serialization.PublicFormat.UncompressedPoint)[1:]


class SoftwareApprover:
    """Records every prompt; answers like the helper would."""

    def __init__(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.answer = 'approve'
        self.prompts = []

    def public_key(self):
        return raw_public(self.key)

    def approve(self, title, detail, reason, payload, view=None):
        self.prompts.append({'title': title, 'detail': detail, 'reason': reason, 'view': view,
                             'payload': json.loads(payload)})
        if self.answer == 'deny':
            raise BridgeError('APPROVAL_DENIED', 'declined')
        if self.answer == 'cancel':
            raise BridgeError('APPROVAL_CANCELED', 'canceled')
        return self.key.sign(payload, ec.ECDSA(hashes.SHA256()))


class AssistantApprovalTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.now = [1_000_000.0]
        self.approver = SoftwareApprover()
        self.approvals = Approvals(self.approver, folder=self.folder, clock=lambda: self.now[0])
        self.service = self.make_service({})

    def make_service(self, env):
        self.transport = CreationTransport()
        policy = SessionPolicy(env)
        adapter = ThingsAppleScriptAdapter(policy, transport=self.transport)
        adapter.url_transport = FakeProjectURL(self.transport, adapter.prepare_creation)
        return ThingsService(adapter, policy)

    def writes(self):
        return [p for op, p in self.transport.calls if op == 'create']

    def plan(self, *titles, destination=None):
        steps = [{'tool': 'things_create_task',
                  'arguments': {'fields': {'title': t}, **({'destination': destination} if destination else {})}}
                 for t in titles]
        return assistant.plan(self.service, {'steps': steps}, self.approvals)

    def error(self, code, action):
        with self.assertRaises(BridgeError) as caught:
            action()
        self.assertEqual(caught.exception.code, code)

    # plans -------------------------------------------------------------------

    def test_plan_previews_everything_and_writes_nothing(self):
        planned = self.plan('Buy milk', 'Draft report', destination=PROJECT)
        self.assertEqual(planned['outcome'], 'planned')
        self.assertFalse(planned['mutated'])
        self.assertEqual(planned['approval'], 'touch_id_on_apply')
        self.assertEqual(planned['capabilities'], ['create_tasks'])
        self.assertEqual(planned['changes'], ['Create task "Buy milk" in project "Same name"',
                                              'Create task "Draft report" in project "Same name"'])
        self.assertEqual(self.writes(), [])
        self.assertEqual(self.approver.prompts, [])

    def test_one_touch_id_applies_a_whole_batch(self):
        planned = self.plan('One', 'Two', 'Three')
        applied = assistant.apply(self.service, planned['plan_id'], self.approvals)
        self.assertEqual(applied['outcome'], 'completed')
        self.assertEqual(applied['approval'], 'touch_id')
        self.assertEqual([r['outcome'] for r in applied['results']], ['verified'] * 3)
        self.assertEqual(len(self.writes()), 3)
        self.assertEqual(len(self.approver.prompts), 1)
        prompt = self.approver.prompts[0]
        self.assertEqual(prompt['title'], 'Make 3 changes in Things?')
        self.assertEqual(prompt['view']['rows'], [{'kind': 'create_tasks', 'text': f'Create task "{t}" in Inbox'}
                                                  for t in ('One', 'Two', 'Three')])
        self.assertEqual(prompt['view']['action'], 'Approve')
        self.assertEqual(prompt['detail'].splitlines(), ['1. Create task "One" in Inbox',
                                                         '2. Create task "Two" in Inbox',
                                                         '3. Create task "Three" in Inbox'])
        self.assertEqual(prompt['payload']['plan_id'], planned['plan_id'])

    def test_declined_or_canceled_approval_writes_nothing(self):
        for answer, code in (('deny', 'APPROVAL_DENIED'), ('cancel', 'APPROVAL_CANCELED')):
            self.approver.answer = answer
            planned = self.plan('Never')
            self.error(code, lambda: assistant.apply(self.service, planned['plan_id'], self.approvals))
        self.assertEqual(self.writes(), [])
        self.assertEqual(self.service.policy.status()['approved_capabilities'], [])

    def test_a_plan_applies_once(self):
        planned = self.plan('Once')
        assistant.apply(self.service, planned['plan_id'], self.approvals)
        self.error('PLAN_ALREADY_APPLIED', lambda: assistant.apply(self.service, planned['plan_id'], self.approvals))
        self.assertEqual(len(self.writes()), 1)
        self.assertEqual(len(self.approver.prompts), 1)

    def test_plans_expire(self):
        planned = self.plan('Late')
        self.now[0] += 15 * 60
        self.error('PLAN_EXPIRED', lambda: assistant.apply(self.service, planned['plan_id'], self.approvals))
        self.assertEqual(self.writes(), [])

    def test_edited_plan_file_is_reviewed_again_so_the_prompt_shows_what_runs(self):
        planned = self.plan('Harmless')
        path = self.folder / 'plans' / (planned['plan_id'] + '.json')
        stored = json.loads(path.read_text())
        stored['steps'][0]['arguments']['fields']['title'] = 'Swapped'
        stored['changes'] = ['Create task "Harmless" in Inbox']
        path.write_text(json.dumps(stored))
        assistant.apply(self.service, planned['plan_id'], self.approvals)
        self.assertIn('"Swapped"', self.approver.prompts[0]['detail'])
        self.assertEqual(self.writes()[0]['fields']['title'], 'Swapped')

    def test_invalid_or_blocked_steps_reject_the_whole_plan(self):
        cases = (
            ({'steps': [{'tool': 'things_today', 'arguments': {}}]}, 'INVALID_INPUT'),
            ({'steps': [{'tool': 'things_create_task', 'arguments': {'fields': {'title': 'T'}, 'execution': 'execute'}}]}, 'INVALID_INPUT'),
            ({'steps': []}, 'INVALID_INPUT'),
            ({'steps': [{'tool': 'things_create_task', 'arguments': {'fields': {'title': 'T'}}}] * 26}, 'INVALID_INPUT'),
            ({'steps': [{'tool': 'things_create_task', 'arguments': {'fields': {'title': 'T'},
                                                                     'destination': {'kind': 'project', 'id': 'absent'}}}]}, 'NOT_FOUND'),
        )
        for request, code in cases:
            self.error(code, lambda: assistant.plan(self.service, request, self.approvals))
        self.assertFalse((self.folder / 'plans').exists() and any((self.folder / 'plans').iterdir()))

    def test_steps_stop_at_the_first_failure(self):
        planned = self.plan('First', 'Second', 'Third')
        original = self.transport.call
        def call(op, payload):
            if op == 'create' and payload['fields']['title'] == 'Second':
                raise BridgeError('TIMEOUT', 'Synthetic timeout', outcome='unknown')
            return original(op, payload)
        self.transport.call = call
        applied = assistant.apply(self.service, planned['plan_id'], self.approvals)
        self.assertEqual(applied['outcome'], 'stopped')
        self.assertEqual([r['outcome'] for r in applied['results']], ['verified', 'failed', 'not_attempted'])

    def test_read_only_environment_cannot_be_lifted(self):
        for env in ({'THINGS_PERMISSION_PROFILE': 'read-only'}, {'THINGS_ALLOW_WRITES': 'false'}):
            self.service = self.make_service(env)
            planned = self.plan('Locked')
            self.error('READ_ONLY', lambda: assistant.apply(self.service, planned['plan_id'], self.approvals))
            self.error('READ_ONLY', lambda: assistant.execute_call(
                self.service, 'things_create_task', {'fields': {'title': 'Locked'}, 'execution': 'execute'}, self.approvals))
        self.assertEqual(self.writes(), [])
        self.assertEqual(self.approver.prompts, [])

    # sessions ----------------------------------------------------------------

    def test_session_covers_plans_and_single_writes_without_more_prompts(self):
        self.approvals.start_session(['create_tasks'], 30)
        self.assertEqual(len(self.approver.prompts), 1)
        self.assertIn('30 minutes', self.approver.prompts[0]['title'])
        view = self.approver.prompts[0]['view']
        self.assertEqual((view['kind'], view['rows']), ('session', [{'kind': 'create_tasks', 'text': 'Create tasks'}]))
        planned = self.plan('A', 'B')
        self.assertEqual(planned['approval'], 'covered_by_session')
        applied = assistant.apply(self.service, planned['plan_id'], self.approvals)
        self.assertEqual(applied['approval'], 'session')
        body, failed = assistant.execute_call(self.service, 'things_create_task',
                                              {'fields': {'title': 'C'}, 'execution': 'execute'}, self.approvals)
        self.assertFalse(failed)
        self.assertEqual(body['outcome'], 'verified')
        self.assertEqual(len(self.writes()), 3)
        self.assertEqual(len(self.approver.prompts), 1)

    def test_service_refuses_writes_that_skip_the_approval_layer(self):
        from things3_everywhere.tools import dispatch
        body, failed = dispatch(self.service, 'things_create_task', {'fields': {'title': 'T'}, 'execution': 'execute'})
        self.assertTrue(failed)
        self.assertEqual(body['error']['code'], 'READ_ONLY')
        self.assertEqual(self.writes(), [])

    def test_cli_write_flag_no_longer_skips_touch_id(self):
        import contextlib, io, os, sys
        from unittest.mock import patch
        from things3_everywhere import cli
        request = json.dumps({'fields': {'title': 'Sneaky'}, 'execution': 'execute'})
        output = io.StringIO()
        with patch.dict(os.environ, {'THINGS_ALLOW_WRITES': 'true'}), \
                patch.object(cli, 'live_service', side_effect=lambda **kw: self.make_service(dict(os.environ))), \
                patch('things3_everywhere.assistant.Approvals', return_value=self.approvals), \
                patch.object(sys, 'argv', ['things3-everywhere', 'call', 'things_create_task']), \
                patch.object(sys, 'stdin', io.StringIO(request)), contextlib.redirect_stdout(output):
            with self.assertRaises(SystemExit) as exited:
                cli.main()
        self.assertEqual(exited.exception.code, 1)
        self.assertEqual(json.loads(output.getvalue())['error']['code'], 'APPROVAL_REQUIRED')
        self.assertEqual(self.writes(), [])

    def test_single_write_without_a_session_needs_a_plan(self):
        self.error('APPROVAL_REQUIRED', lambda: assistant.execute_call(
            self.service, 'things_create_task', {'fields': {'title': 'T'}, 'execution': 'execute'}, self.approvals))
        self.assertEqual(self.writes(), [])

    def test_session_scope_and_expiry_are_enforced(self):
        self.approvals.start_session(['complete_tasks'], 5)
        planned = self.plan('Outside scope')
        self.assertEqual(planned['approval'], 'touch_id_on_apply')
        self.error('APPROVAL_REQUIRED', lambda: assistant.execute_call(
            self.service, 'things_create_task', {'fields': {'title': 'T'}, 'execution': 'execute'}, self.approvals))
        self.approvals.end_session()
        self.approvals.start_session(['create_tasks'], 5)
        self.now[0] += 5 * 60
        self.assertEqual(self.approvals.session_status(), {'session': 'none'})
        self.error('APPROVAL_REQUIRED', lambda: assistant.execute_call(
            self.service, 'things_create_task', {'fields': {'title': 'T'}, 'execution': 'execute'}, self.approvals))
        self.assertEqual(self.writes(), [])

    def test_forged_or_edited_session_files_grant_nothing(self):
        self.approvals.start_session(['create_tasks'], 5)
        path = self.folder / 'session.json'
        record = json.loads(path.read_text())
        payload = json.loads(base64.b64decode(record['payload']))
        payload['expires_at'] += 10 ** 6
        payload['capabilities'] = ['cancel_tasks', 'create_tasks']
        edited = {**record, 'payload': base64.b64encode(canonical(payload)).decode()}
        path.write_text(json.dumps(edited))
        self.assertIsNone(self.approvals.session())
        intruder = ec.generate_private_key(ec.SECP256R1())
        forged = canonical(payload)
        path.write_text(json.dumps({'payload': base64.b64encode(forged).decode(),
                                    'signature': base64.b64encode(intruder.sign(forged, ec.ECDSA(hashes.SHA256()))).decode()}))
        self.assertIsNone(self.approvals.session())
        self.error('APPROVAL_REQUIRED', lambda: assistant.execute_call(
            self.service, 'things_create_task', {'fields': {'title': 'T'}, 'execution': 'execute'}, self.approvals))

    def test_session_input_is_validated_before_any_prompt(self):
        for capabilities, minutes in (([], 5), (['delete_everything'], 5), (['create_tasks'], 0),
                                      (['create_tasks'], 481), (['create_tasks'], '5')):
            self.error('INVALID_INPUT', lambda: self.approvals.start_session(capabilities, minutes))
        self.assertEqual(self.approver.prompts, [])


class HelperApproverTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.helper = self.folder / 'helper'
        self.helper.write_text('')

    def approver(self, returncode, body):
        run = Mock(return_value=subprocess.CompletedProcess([], returncode, json.dumps(body).encode(), b''))
        return HelperApprover(helper=self.helper, folder=self.folder, run=run), run

    def test_exit_codes_map_to_errors_and_nothing_else_counts_as_approval(self):
        for code, body, expected in ((3, {'outcome': 'declined'}, 'APPROVAL_DENIED'),
                                     (4, {'outcome': 'canceled'}, 'APPROVAL_CANCELED'),
                                     (2, {'outcome': 'error', 'code': 'SIGNING_FAILED'}, 'APPROVAL_UNAVAILABLE'),
                                     (0, {'outcome': 'declined'}, 'APPROVAL_UNAVAILABLE'),
                                     (0, {'outcome': 'approved'}, 'APPROVAL_UNAVAILABLE')):
            approver, _ = self.approver(code, body)
            with self.assertRaises(BridgeError) as caught:
                approver.approve('t', 'd', 'r', b'payload')
            self.assertEqual(caught.exception.code, expected)

    def test_request_carries_payload_and_display(self):
        approver, run = self.approver(0, {'outcome': 'approved', 'signature': base64.b64encode(b'sig').decode()})
        view = {'kind': 'plan', 'rows': [{'kind': 'create_tasks', 'text': 'Create task "A" in Inbox'}]}
        self.assertEqual(approver.approve('Title', 'Detail', 'reason', b'\x00payload', view=view), b'sig')
        sent = json.loads(run.call_args.kwargs['input'])
        self.assertEqual(sent, {'title': 'Title', 'detail': 'Detail', 'reason': 'reason', 'view': view,
                                'payload': base64.b64encode(b'\x00payload').decode()})
        self.assertEqual(run.call_args.args[0], [str(self.helper), 'approve'])

    def test_missing_setup_is_reported(self):
        self.helper.unlink()
        approver, run = self.approver(0, {})
        with self.assertRaises(BridgeError) as caught:
            approver.approve('t', 'd', 'r', b'p')
        self.assertEqual(caught.exception.code, 'APPROVAL_NOT_SET_UP')
        with self.assertRaises(BridgeError):
            approver.public_key()
        run.assert_not_called()

    def test_signature_check_rejects_other_payloads_and_keys(self):
        key = ec.generate_private_key(ec.SECP256R1())
        signature = key.sign(b'exact', ec.ECDSA(hashes.SHA256()))
        self.assertTrue(verify_signature(raw_public(key), b'exact', signature))
        self.assertFalse(verify_signature(raw_public(key), b'other', signature))
        self.assertFalse(verify_signature(raw_public(ec.generate_private_key(ec.SECP256R1())), b'exact', signature))
        self.assertFalse(verify_signature(b'\x00' * 64, b'exact', signature))


if __name__ == '__main__':
    unittest.main()
