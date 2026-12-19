"""Touch ID approval for MCP clients, over a real in-memory MCP session.

A software P-256 key stands in for the Secure Enclave helper, so no real prompt can appear.
"""

from pathlib import Path
import hashlib
import json
from threading import Lock
from types import SimpleNamespace
import tempfile
import unittest

import anyio
from mcp.shared.memory import create_connected_server_and_client_session

from things3_everywhere.local_approval import Approvals, HelperApprover, MCPApproval, touch_id_ready
from things3_everywhere.permissions import SessionPolicy
from things3_everywhere.server import build_server

from test_assistant_approval import SoftwareApprover


TASK = {'fields': {'title': 'Fictional exact title'}, 'execution': 'execute'}


class MCPTouchIdTests(unittest.TestCase):
    def setUp(self):
        self.approver = SoftwareApprover()
        self.approvals = Approvals(self.approver, folder=Path(tempfile.mkdtemp()))
        self.forms, self.writes = [], []

    def service(self, method='auto', ready=True, env=None, approvals=None):
        policy = SessionPolicy(env or {})

        def create_task(fields, execution='preview', destination=None):
            if execution == 'execute':
                policy.creation_dispatch(fields, {'kind': 'builtin', 'id': 'Inbox'})
                self.writes.append(fields['title'])
            return {'outcome': 'verified' if execution == 'execute' else 'preview', 'execution_blockers': []}

        def complete_task(id, execution='preview'):
            if execution == 'execute':
                policy.dispatch('complete_tasks')
                self.writes.append(id)
            return {'outcome': 'verified' if execution == 'execute' else 'preview'}

        def get_task(id, include_notes=True, include_parent=False):
            return {'task': {'id': id, 'title': 'Pay rent'}}

        gate = MCPApproval(method, approvals=approvals or self.approvals, ready=lambda: ready)
        policy.local_approval = gate.active
        return SimpleNamespace(policy=policy, create_task=create_task, complete_task=complete_task,
                               get_task=get_task, _approval_gate=Lock(), mcp_approval=gate)

    def run_calls(self, service, body, *, forms=False):
        async def exercise():
            async def elicit(context, params):
                self.forms.append(params.message)
                from mcp.types import ElicitResult
                return ElicitResult(action='accept', content={'confirm': True})

            async with create_connected_server_and_client_session(
                build_server(service), elicitation_callback=elicit if forms else None,
            ) as session:
                async def call(name, args):
                    return (await session.call_tool(name, args)).structuredContent
                await body(call)
        anyio.run(exercise)

    def test_execute_shows_one_touch_id_window_bound_to_the_exact_request(self):
        async def body(call):
            self.assertEqual((await call('things_create_task', TASK))['outcome'], 'verified')
        self.run_calls(self.service(), body, forms=True)
        self.assertEqual(self.writes, ['Fictional exact title'])
        self.assertEqual(self.forms, [], 'Touch ID replaces the client form')
        self.assertEqual(len(self.approver.prompts), 1)
        prompt = self.approver.prompts[0]
        self.assertEqual(prompt['view']['rows'], [{'kind': 'create_tasks', 'text': 'Create task "Fictional exact title" in Inbox'}])
        self.assertEqual(prompt['payload']['kind'], 'mcp_request')
        expected = hashlib.sha256(json.dumps({'tool': 'things_create_task', 'arguments': TASK},
                                             sort_keys=True, ensure_ascii=True).encode()).hexdigest()
        self.assertEqual(prompt['payload']['request_hash'], expected)

    def test_declined_or_canceled_touch_id_writes_nothing(self):
        async def body(call):
            self.approver.answer = 'deny'
            self.assertEqual((await call('things_create_task', TASK))['error']['code'], 'APPROVAL_DENIED')
            self.approver.answer = 'cancel'
            self.assertEqual((await call('things_create_task', TASK))['error']['code'], 'APPROVAL_CANCELED')
        self.run_calls(self.service(), body)
        self.assertEqual(self.writes, [])

    def test_clients_without_forms_can_write_with_touch_id(self):
        async def body(call):
            self.assertEqual((await call('things_permissions', {}))['permissions']['approval_method'], 'touch_id')
            self.assertEqual((await call('things_complete_task', {'id': 'task-a', 'execution': 'execute'}))['outcome'],
                             'verified')
        self.run_calls(self.service(), body, forms=False)
        self.assertEqual(self.writes, ['task-a'])
        self.assertEqual(self.approver.prompts[0]['view']['rows'][0]['kind'], 'complete_tasks')

    def test_session_grant_takes_one_touch_id_then_covers_its_scope_only(self):
        async def body(call):
            granted = await call('things_permissions', {'action': 'request', 'capabilities': ['create_tasks'], 'minutes': 5})
            self.assertEqual(granted['permissions']['approved_capabilities'], ['create_tasks'])
            for _ in range(2):
                self.assertEqual((await call('things_create_task', TASK))['outcome'], 'verified')
            self.assertEqual((await call('things_complete_task', {'id': 'a', 'execution': 'execute'}))['error']['code'],
                             'PERMISSION_SCOPE')
        self.run_calls(self.service(), body)
        self.assertEqual(len(self.approver.prompts), 1)
        self.assertEqual(self.approver.prompts[0]['payload']['kind'], 'mcp_grant')
        self.assertEqual(self.approver.prompts[0]['view']['kind'], 'session')
        self.assertEqual(self.writes, ['Fictional exact title'] * 2)

    def test_auto_without_setup_falls_back_to_the_client_form(self):
        async def body(call):
            self.assertEqual((await call('things_permissions', {}))['permissions']['approval_method'], 'client_form')
            self.assertEqual((await call('things_create_task', TASK))['outcome'], 'verified')
        self.run_calls(self.service(ready=False), body, forms=True)
        self.assertEqual(len(self.forms), 1)
        self.assertEqual(self.approver.prompts, [])

    def test_form_method_and_required_touch_id_without_setup(self):
        async def form_body(call):
            self.assertEqual((await call('things_create_task', TASK))['outcome'], 'verified')
        self.run_calls(self.service(method='form'), form_body, forms=True)
        self.assertEqual((len(self.forms), self.approver.prompts), (1, []))

        missing = Path(tempfile.mkdtemp())
        unset = Approvals(HelperApprover(helper=missing / 'none', folder=missing), folder=missing)

        async def required_body(call):
            self.assertEqual((await call('things_create_task', TASK))['error']['code'], 'APPROVAL_NOT_SET_UP')
        self.run_calls(self.service(method='touch_id', ready=False, approvals=unset), required_body, forms=True)
        self.assertEqual(self.writes, ['Fictional exact title'])  # only the form-approved one

    def test_read_only_and_trusted_profiles_are_unchanged(self):
        async def body(call):
            self.assertEqual((await call('things_create_task', TASK))['error']['code'], 'READ_ONLY')
        self.run_calls(self.service(env={'THINGS_PERMISSION_PROFILE': 'read-only'}), body)

        async def trusted(call):
            self.assertEqual((await call('things_create_task', TASK))['outcome'], 'verified')
        self.run_calls(self.service(env={'THINGS_PERMISSION_PROFILE': 'trusted-session',
                                         'THINGS_WRITE_CAPABILITIES': 'create_tasks'}), trusted)
        self.assertEqual(self.approver.prompts, [], 'a pre-approved local scope needs no prompt')

    def test_method_parsing_and_readiness(self):
        self.assertEqual(MCPApproval('bogus', approvals=self.approvals).method, 'touch_id')
        self.assertFalse(MCPApproval('form', approvals=self.approvals, ready=lambda: True).active())
        self.assertTrue(MCPApproval('touch_id', approvals=self.approvals, ready=lambda: False).active())
        empty = Path(tempfile.mkdtemp())
        self.assertFalse(touch_id_ready(folder=empty, helper=empty / 'helper'))
        policy = SessionPolicy({})
        self.assertEqual(policy.preview_blocker('create_tasks'), 'APPROVAL_UNAVAILABLE')
        policy.local_approval = lambda: True
        self.assertEqual(policy.preview_blocker('create_tasks'), 'APPROVAL_REQUIRED')


if __name__ == '__main__':
    unittest.main()
