"""Permission admission, final dispatch, and real MCP form exchanges with a synthetic adapter."""

from threading import Event, Lock, Thread
from types import SimpleNamespace
import unittest

import anyio
from mcp.shared.memory import create_connected_server_and_client_session
from mcp.types import ElicitResult

from things3_everywhere.permissions import PermissionRejected, SessionPolicy
from things3_everywhere.server import build_server
from things3_everywhere.url_creation import AddAttempt, CallbackAddress, prepare_add


class PolicyTests(unittest.TestCase):
    def test_explicit_false_and_invalid_profiles_cannot_be_upgraded(self):
        for env in ({'THINGS_ALLOW_WRITES': 'false', 'THINGS_PERMISSION_PROFILE': 'interactive'},
                    {'THINGS_ALLOW_WRITES': 'FALSE'}, {'THINGS_PERMISSION_PROFILE': 'trusted-session'}):
            policy = SessionPolicy(env)
            self.assertEqual(policy.status()['profile'], 'read-only')
            with self.assertRaises(PermissionRejected):
                policy.request_scope(['create_tasks'])
            with self.assertRaises(PermissionRejected):
                policy.reduce('interactive')

    def test_expiry_and_restart_do_not_reuse_authority(self):
        now = [0]
        policy = SessionPolicy({}, clock=lambda: now[0])
        policy.grant(policy.request_scope(['create_tasks']), ['create_tasks'], 1)
        permit, needs_form = policy.plan('create_tasks', 1)
        self.assertFalse(needs_form)
        with policy.use(permit):
            with self.assertRaises(PermissionRejected):
                SessionPolicy({}).dispatch('create_tasks')
            now[0] = 60
            with self.assertRaisesRegex(PermissionRejected, 'expired'):
                policy.dispatch('create_tasks')
        self.assertTrue(policy.status()['expired'])
        self.assertEqual(SessionPolicy({}).status()['profile'], 'interactive')

    def test_revocation_linearizes_at_the_final_claim(self):
        policy = SessionPolicy({'THINGS_PERMISSION_PROFILE': 'trusted-session',
                                'THINGS_WRITE_CAPABILITIES': 'create_tasks'})
        permit, _ = policy.plan('create_tasks', 2)
        claimed, revoked = Event(), Event()
        outcomes = []

        def worker():
            with policy.use(permit):
                outcomes.append(policy.dispatch('create_tasks'))
                claimed.set()
                if revoked.wait(2):
                    try:
                        policy.dispatch('create_tasks')
                    except PermissionRejected as error:
                        outcomes.append(error.code)

        thread = Thread(target=worker)
        thread.start()
        self.assertTrue(claimed.wait(2))
        policy.reduce()
        revoked.set()
        thread.join(2)
        self.assertEqual(outcomes, [True, 'PERMISSION_REVOKED'])

    def test_permission_rejection_in_url_dispatch_is_definitively_pre_dispatch(self):
        policy = SessionPolicy({'THINGS_ALLOW_WRITES': 'true'})
        permit, _ = policy.plan('create_tasks', 1)
        address = CallbackAddress(34567, 'a' * 64)
        request = prepare_add({'title': 'Synthetic'}, {'kind': 'project', 'id': 'synthetic-project'}, address)
        attempt = AddAttempt(request, policy)

        def sender(_):
            policy.reduce()
            policy.creation_dispatch(request.fields, {'kind': 'project', 'id': 'synthetic-project'})

        with policy.use(permit), self.assertRaises(PermissionRejected):
            attempt.dispatch_once(sender, execution='execute')
        self.assertFalse(attempt.dispatched)
        self.assertEqual(attempt.result.outcome, 'not_attempted')

    def test_second_connection_and_cross_capability_dispatch_fail(self):
        policy = SessionPolicy({'THINGS_ALLOW_WRITES': 'true'})
        policy.bind(SimpleNamespace(client_params=None))
        with self.assertRaises(PermissionRejected):
            policy.bind(SimpleNamespace(client_params=None))
        permit, _ = policy.plan('create_tasks', 1)
        with policy.use(permit), self.assertRaises(PermissionRejected):
            policy.dispatch('complete_tasks')


class FormTests(unittest.TestCase):
    def test_sdk_forms_and_privilege_escalation(self):
        async def exercise():
            policy = SessionPolicy({})
            actions = iter([
                ElicitResult(action='decline'), ElicitResult(action='cancel'),
                ElicitResult(action='accept', content={'confirm': True}),
                ElicitResult(action='accept', content={'confirm': True}),
            ])
            forms, writes = [], []

            async def elicit(context, params):
                forms.append(params.message)
                return next(actions)

            def create_task(fields, execution='preview'):
                if execution == 'execute':
                    policy.creation_dispatch(fields, {'kind': 'builtin', 'id': 'Inbox'})
                    writes.append(fields['title'])
                return {'outcome': 'verified' if execution == 'execute' else 'preview'}

            service = SimpleNamespace(policy=policy, create_task=create_task, _approval_gate=Lock())
            async with create_connected_server_and_client_session(
                build_server(service), elicitation_callback=elicit,
            ) as session:
                async def call(name, args):
                    return (await session.call_tool(name, args)).structuredContent

                task = {'fields': {'title': 'Fictional exact title'}, 'execution': 'execute'}
                self.assertTrue((await call('things_permissions', {}))['permissions']['client_form_approval'])
                self.assertEqual((await call('things_create_task', {'fields': task['fields']}))['outcome'], 'preview')
                self.assertEqual((await call('things_permissions', {'action': 'request',
                    'capabilities': ['complete_tasks'], 'approved': True}))['error']['code'], 'INVALID_INPUT')
                self.assertEqual((await call('things_create_task', task))['error']['code'], 'APPROVAL_DENIED')
                self.assertEqual((await call('things_create_task', task))['error']['code'], 'APPROVAL_CANCELED')
                self.assertEqual((await call('things_create_task', task))['outcome'], 'verified')
                session_scope = await call('things_permissions', {'action': 'request',
                    'capabilities': ['create_tasks'], 'minutes': 5})
                self.assertEqual(session_scope['permissions']['approved_capabilities'], ['create_tasks'])
                self.assertEqual((await call('things_complete_task',
                    {'id': 'synthetic-id', 'execution': 'execute'}))['error']['code'], 'PERMISSION_SCOPE')
                self.assertEqual((await call('things_create_task', task))['outcome'], 'verified')
                await call('things_permissions', {'action': 'read_only'})
                self.assertEqual((await call('things_create_task', task))['error']['code'], 'READ_ONLY')
            self.assertEqual(writes, ['Fictional exact title'] * 2)
            self.assertEqual(len(forms), 4)
            self.assertIn('Fictional exact title', forms[0])
            self.assertIn('5 minutes', forms[-1])

        anyio.run(exercise)

    def test_no_form_client_can_use_only_local_scope(self):
        async def exercise():
            for env, expected in (({}, 'APPROVAL_UNAVAILABLE'), (
                {'THINGS_PERMISSION_PROFILE': 'trusted-session', 'THINGS_WRITE_CAPABILITIES': 'create_tasks'},
                'PERMISSION_SCOPE',
            )):
                service = SimpleNamespace(policy=SessionPolicy(env))
                async with create_connected_server_and_client_session(build_server(service)) as session:
                    result = await session.call_tool('things_complete_task', {'id': 'synthetic-id', 'execution': 'execute'})
                    self.assertEqual(result.structuredContent['error']['code'], expected)
        anyio.run(exercise)
