"""Shared-folder requests with a software approver and synthetic Things; no real prompt or app."""

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import unittest

from things3_everywhere.adapter import ThingsAppleScriptAdapter
from things3_everywhere.errors import BridgeError
from things3_everywhere.folder_bridge import (MAX_REQUEST_BYTES, READ_TOOLS, REQUEST_SECONDS, RESPONSE_SECONDS,
                                              FolderBridge, check_folder)
from things3_everywhere.local_approval import Approvals
from things3_everywhere.permissions import CAPABILITIES, SessionPolicy
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import METHODS

from creation_fixture import CreationTransport
from test_assistant_approval import SoftwareApprover
from test_creation import FakeProjectURL
from temp_support import temp_folder

BUY = {'tool': 'things_create_task', 'arguments': {'fields': {'title': 'Buy milk'}}}


class FolderBridgeTests(unittest.TestCase):
    def setUp(self):
        self.folder = temp_folder(self).resolve()
        self.approver = SoftwareApprover()
        self.approvals = Approvals(self.approver, folder=temp_folder(self))
        self.transport = CreationTransport()
        self.env, self.lines, self.services = {}, [], []
        self.bridge = FolderBridge(self.folder, self.service, approvals=self.approvals, say=self.lines.append)
        opened = self.bridge.opened()
        opened.__enter__()
        self.addCleanup(opened.__exit__, None, None, None)

    def service(self, read_only):
        self.services.append(read_only)
        policy = SessionPolicy({'THINGS_PERMISSION_PROFILE': 'read-only'} if read_only else self.env)
        adapter = ThingsAppleScriptAdapter(policy, transport=self.transport)
        adapter.url_transport = FakeProjectURL(self.transport, adapter.prepare_creation)
        return ThingsService(adapter, policy)

    def writes(self):
        return [p for op, p in self.transport.calls if op == 'create']

    def put(self, value, name='a', age=0):
        path = self.folder / f'request-{name}.json'
        path.write_text(value if isinstance(value, str) else json.dumps(value))
        if age:
            os.utime(path, (path.stat().st_mtime - age,) * 2)
        return path

    def answer(self, name='a'):
        return json.loads((self.folder / f'response-{name}.json').read_text())

    def ask(self, value, name='a', age=0):
        path = self.put(value, name, age)
        self.assertEqual(self.bridge.poll(), 1)
        self.assertFalse(path.exists(), 'a request is removed so it cannot run twice')
        return self.answer(name)

    # normal use ----------------------------------------------------------------

    def test_reads_are_answered_without_a_prompt_on_a_read_only_service(self):
        body = self.ask({'reads': [{'tool': 'things_list_collections', 'arguments': {'kind': 'project'}}]})
        self.assertEqual([r['tool'] for r in body['results']], ['things_list_collections'])
        self.assertEqual((self.services, self.approver.prompts, self.writes()), ([True], [], []))
        self.assertEqual((self.folder / 'response-a.json').stat().st_mode & 0o777, 0o600)

    def test_one_touch_id_covers_a_whole_request_and_it_runs_once(self):
        body = self.ask({'steps': [BUY, BUY]})
        self.assertEqual((body['status'], body['outcome'], body['approval']), ('done', 'completed', 'touch_id'))
        self.assertEqual((len(self.approver.prompts), len(self.writes())), (1, 2))
        self.assertEqual(self.bridge.poll(), 0)
        self.assertEqual(len(self.writes()), 2)

    def test_declining_or_previewing_writes_nothing(self):
        self.assertEqual(self.ask({'steps': [BUY], 'preview': True})['changes'], ['Create task "Buy milk" in Inbox'])
        self.assertEqual(self.approver.prompts, [])
        for answer, code in (('deny', 'APPROVAL_DENIED'), ('cancel', 'APPROVAL_CANCELED')):
            self.approver.answer = answer
            body = self.ask({'steps': [BUY]}, answer)
            self.assertEqual((body['status'], body['error']['code']), ('failed', code))
        self.assertEqual(self.writes(), [])

    def test_a_session_needs_touch_id_then_covers_only_what_it_names(self):
        self.approver.answer = 'deny'
        self.assertEqual(self.ask({'session': {'capabilities': ['create_tasks']}})['error']['code'], 'APPROVAL_DENIED')
        self.approver.answer = 'approve'
        self.assertEqual(self.ask({'session': {'capabilities': ['create_tasks'], 'minutes': 5}})['session'], 'active')
        self.assertEqual(len(self.approver.prompts), 2)
        self.assertEqual(self.ask({'steps': [BUY]})['approval'], 'session')
        self.assertEqual(len(self.approver.prompts), 2)
        self.ask({'session': {'capabilities': ['complete_tasks'], 'minutes': 5}})
        self.approver.answer = 'deny'
        self.assertEqual(self.ask({'steps': [BUY]})['error']['code'], 'APPROVAL_DENIED')
        self.assertEqual(len(self.writes()), 1)

    def test_a_read_only_environment_stays_locked(self):
        self.env = {'THINGS_PERMISSION_PROFILE': 'read-only'}
        for request in ({'steps': [BUY]}, {'session': {'capabilities': ['create_tasks']}}):
            self.assertEqual(self.ask(request)['error']['code'], 'READ_ONLY')
        self.assertEqual((self.approver.prompts, self.writes()), ([], []))

    # what a file may not do ------------------------------------------------------

    def test_only_named_reads_are_reachable(self):
        for tool in sorted(set(METHODS) - set(READ_TOOLS)) + ['nope', None]:
            self.assertEqual(self.ask({'reads': [{'tool': tool, 'arguments': {}}]})['error']['code'], 'INVALID_INPUT', tool)
        executed = {'tool': BUY['tool'], 'arguments': {**BUY['arguments'], 'execution': 'execute'}}
        self.assertEqual(self.ask({'steps': [executed]})['error']['code'], 'INVALID_INPUT')
        self.assertEqual((self.approver.prompts, self.writes()), ([], []))

    def test_malformed_requests_are_answered_not_run(self):
        for value in ([], 'null', {}, {'steps': [BUY], 'reads': []}, {'reads': []}, {'reads': [{}] * 11},
                      {'steps': [BUY], 'preview': 'yes'}, {'steps': [BUY], 'approved': True},
                      {'session': {'capabilities': 'create_tasks'}}, {'session': {'capabilities': [{}]}},
                      {'session': {'capabilities': ['everything']}}, {'reads': [{'tool': 'things_inbox', 'arguments': []}]},
                      ' ' * (MAX_REQUEST_BYTES + 1)):
            self.assertEqual(self.ask(value)['error']['code'], 'INVALID_INPUT', str(value)[:60])
        self.assertEqual((self.approver.prompts, self.writes()), ([], []))

    def test_a_half_written_file_waits_then_fails_and_an_old_one_expires(self):
        path = self.put('{"steps": [')
        self.assertEqual(self.bridge.poll(), 0)
        self.assertTrue(path.exists())
        self.assertEqual(self.ask('{"steps": [', age=10)['error']['code'], 'INVALID_INPUT')
        self.assertEqual(self.ask({'steps': [BUY]}, age=REQUEST_SECONDS + 5)['error']['code'], 'REQUEST_EXPIRED')
        self.assertEqual((self.approver.prompts, self.writes()), ([], []))

    def test_links_pipes_and_folders_are_ignored(self):
        outside = temp_folder(self) / 'secret.json'
        outside.write_text(json.dumps({'steps': [BUY]}))
        (self.folder / 'request-link.json').symlink_to(outside)
        os.link(outside, self.folder / 'request-hard.json')
        os.mkfifo(self.folder / 'request-pipe.json')
        (self.folder / 'request-dir.json').mkdir()
        (self.folder / 'request-..json').write_text('{}')
        (self.folder / 'other.json').write_text('{}')
        self.assertEqual(self.bridge.poll(), 0)
        self.assertTrue(outside.exists())
        self.assertEqual(self.writes(), [])

    def test_an_answer_replaces_a_planted_link_instead_of_following_it(self):
        target = temp_folder(self) / 'target'
        target.write_text('untouched')
        (self.folder / 'response-a.json').symlink_to(target)
        self.ask({'steps': [BUY], 'preview': True})
        self.assertEqual(target.read_text(), 'untouched')
        self.assertFalse((self.folder / 'response-a.json').is_symlink())

    def test_a_crash_midway_leaves_a_working_answer_and_no_request(self):
        def die(*_):
            raise KeyboardInterrupt
        self.bridge._answer = die
        path = self.put({'steps': [BUY]})
        with self.assertRaises(KeyboardInterrupt):
            self.bridge.poll()
        self.assertEqual(self.answer()['status'], 'working')
        self.assertFalse(path.exists())

    def test_unexpected_errors_are_private_and_do_not_stop_the_watch(self):
        self.bridge.service = lambda read_only: (_ for _ in ()).throw(RuntimeError('private detail'))
        body = self.ask({'reads': [{'tool': 'things_inbox'}]})
        self.assertEqual(body['status'], 'failed')
        self.assertNotIn('private detail', json.dumps(body) + ''.join(self.lines))

    # privacy and setup -----------------------------------------------------------

    def test_answers_expire_and_nothing_private_is_printed(self):
        self.ask({'steps': [BUY]})
        self.assertNotIn('Buy milk', ''.join(self.lines))
        path = self.folder / 'response-a.json'
        os.utime(path, (path.stat().st_mtime - RESPONSE_SECONDS - 5,) * 2)
        self.bridge.poll()
        self.assertFalse(path.exists())

    def test_answers_go_when_the_watch_stops_and_one_watch_owns_a_folder(self):
        folder = temp_folder(self)
        first = FolderBridge(folder, self.service, approvals=self.approvals)
        with first.opened():
            (folder / 'response-x.json').write_text('{}')
            (folder / 'mine.txt').write_text('kept')
            with self.assertRaises(BridgeError) as caught:
                with FolderBridge(folder, self.service, approvals=self.approvals).opened():
                    pass
            self.assertEqual(caught.exception.code, 'ALREADY_WATCHING')
            self.assertTrue((folder / 'response-x.json').exists(), 'the refused watch leaves the first one alone')
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ['START-HERE.md', 'mine.txt', 'tools.json'])

    def test_closing_the_terminal_stops_the_watch_and_clears_answers(self):
        code = ('import sys; from things3_everywhere.folder_bridge import watch; '
                'watch(sys.argv[1], None, say=lambda line: print(line, flush=True))')
        for number in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
            folder = temp_folder(self)
            process = subprocess.Popen([sys.executable, '-c', code, str(folder)], stdout=subprocess.PIPE, text=True)
            self.addCleanup(process.stdout.close)
            self.addCleanup(process.kill)
            self.assertIn('Watching', process.stdout.readline())
            (folder / 'response-a.json').write_text('{}')
            process.send_signal(number)
            self.assertEqual(process.wait(timeout=30), 0)
            self.assertEqual(sorted(p.name for p in folder.iterdir()), ['START-HERE.md', 'tools.json'])

    def test_risky_folders_are_refused(self):
        import things3_everywhere
        package = Path(things3_everywhere.__file__).resolve().parent
        base = temp_folder(self)
        shared = base / 'shared'
        shared.mkdir()
        shared.chmod(0o777)
        link = base / 'link'
        link.symlink_to(self.folder)
        for path in (Path.home(), Path('/'), package, package.parent, shared, link, base / 'missing'):
            with self.assertRaises(BridgeError, msg=str(path)):
                check_folder(path)

    def test_the_guide_and_tool_list_match_what_is_reachable(self):
        listed = {t['name'] for t in json.loads((self.folder / 'tools.json').read_text())}
        self.assertEqual(listed, {'things_find', 'things_get', 'things_change'})
        self.assertLessEqual({'things_find', 'things_get'}, set(READ_TOOLS))
        guide = (self.folder / 'START-HERE.md').read_text()
        for capability in CAPABILITIES:
            self.assertIn(capability, guide)

    def test_every_example_in_the_guides_is_a_valid_request(self):
        import re
        import things3_everywhere
        from things3_everywhere.tools import validate_call
        package = Path(things3_everywhere.__file__).resolve().parent
        checked = 0
        for name in ('folder_guide.md', 'assistant_guide.md'):
            text = (package / name).read_text()
            for tool_input, tool in re.findall(r"echo '(.*?)' \| things3-everywhere call (\w+)", text):
                validate_call(tool, json.loads(tool_input))
                checked += 1
            for start in re.finditer(r'^    \{"(?:reads|steps)"', text, re.M):
                request, _ = json.JSONDecoder().raw_decode(text[start.end() - len(start[0]):].lstrip())
                if 'steps' in request:
                    validate_call('things_change', request)
                for read in request.get('reads', ()):
                    validate_call(read['tool'], read.get('arguments', {}))
                checked += 1
        self.assertGreaterEqual(checked, 9)


if __name__ == '__main__':
    unittest.main()
