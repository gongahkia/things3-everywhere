"""`watch --check` with stand-ins for every part; nothing real is asked."""

from contextlib import contextmanager
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from things3_everywhere import link_token, local_approval
from things3_everywhere.errors import BridgeError
from things3_everywhere.folder_bridge import FolderBridge
from things3_everywhere.local_approval import Approvals
from things3_everywhere import watch_check
from things3_everywhere.watch_check import check
from things3_everywhere.watch_log import overloaded

from temp_support import temp_folder
from test_assistant_approval import SoftwareApprover


class CheckTests(unittest.TestCase):
    def setUp(self):
        self.folder = temp_folder(self)
        self.things = {'detected': True, 'build': '1', 'existing_task_build_reviewed': True}
        self.profile, self.reply, self.data_error, self.saved = None, (0, '3\n', ''), None, True
        self.busy = None
        self.auto = SimpleNamespace(status=lambda: {'autostart': 'off'}, wakes=lambda folder: False, errors='errors.log')  # never this Mac's own
        self.approval = {'helper_installed': True, 'key': 'ready', 'session': 'none'}
        for target, name, stand_in in ((link_token, 'saved', lambda: self.saved), (local_approval, 'status', lambda: self.approval),
                                       (watch_check, 'overloaded', lambda: self.busy),
                                       (watch_check, 'Autostart', lambda: self.auto)):
            patcher = patch.object(target, name, stand_in)
            patcher.start()
            self.addCleanup(patcher.stop)

    @contextmanager
    def snapshot(self):
        if self.data_error:
            raise self.data_error
        yield SimpleNamespace(db=SimpleNamespace(execute=lambda query: SimpleNamespace(fetchall=list)))

    def service(self, read_only):
        return SimpleNamespace(server_info=lambda: {'things': self.things}, policy=SimpleNamespace(startup_profile=self.profile),
                               _native=lambda: SimpleNamespace(snapshot=self.snapshot))

    def run_script(self, arguments, **_):
        if isinstance(self.reply, Exception):
            raise self.reply
        return subprocess.CompletedProcess(arguments, *self.reply)

    def check(self, folder=None):
        lines = []
        result, failed = check(folder or self.folder, self.service, say=lines.append, run=self.run_script)
        return '\n'.join(lines), result, failed

    def test_a_good_setup_only_notes_that_watch_is_not_running(self):
        said, result, failed = self.check()
        self.assertEqual((failed, result), (False, {'outcome': 'ready', 'ok': 6, 'notes': 1, 'problems': 0}))
        self.assertIn('watch: not running', said)

    def test_a_running_watch_is_seen_and_not_disturbed(self):
        bridge = FolderBridge(self.folder, self.service, approvals=Approvals(SoftwareApprover(), folder=temp_folder(self)))
        with bridge.opened():
            bridge.poll()
            said, result, _ = self.check()
            self.assertIn('watch: running', said)
            self.assertNotIn('never answered', said)
            self.assertEqual(result['notes'], 0)
            self.assertEqual(bridge.poll(), 0)

    def test_each_fault_is_a_problem_with_a_remedy_and_hides_nothing_else(self):
        faults = {
            'review-build': lambda: self.things.update(existing_task_build_reviewed=False),
            'THINGS_APP_PATH': lambda: self.things.update(detected=False),
            'DATA_ACCESS_WAITING': lambda: setattr(self, 'data_error', BridgeError('DATA_ACCESS_WAITING', 'x')),
            'Automation': lambda: setattr(self, 'reply', (1, '', 'not allowed (-1743)')),
            'did not answer': lambda: setattr(self, 'reply', subprocess.TimeoutExpired('osascript', 15)),
            'approval setup': lambda: self.approval.update(key='missing'),
        }
        for remedy, cause in faults.items():
            with self.subTest(remedy=remedy):
                self.setUp()
                cause()
                said, result, failed = self.check()
                self.assertTrue(failed)
                self.assertEqual(result['problems'], 1)
                self.assertIn(remedy, said)
                self.assertIn('Things token: saved', said)

    def test_what_only_limits_the_route_is_a_note(self):
        self.saved, self.profile, self.reply = False, 'read-only', (0, 'closed\n', '')
        self.approval['session'] = 'active'
        said, result, failed = self.check()
        self.assertFalse(failed)
        self.assertEqual(result['notes'], 5)
        for part in ('token set', 'locked to read-only', 'Things app: closed', 'session end'):
            self.assertIn(part, said)

    def test_a_busy_mac_is_a_note(self):
        self.assertIsNone(overloaded(lambda: (15.0, 0, 0), lambda: 8))
        self.busy = overloaded(lambda: (36.0, 0, 0), lambda: 8)
        said, result, failed = self.check()
        self.assertFalse(failed)
        self.assertIn('load 36 on 8 cores', said)

    def test_automatic_starting_is_reported(self):
        for state, wakes, problems, part in (('on', True, 0, 'asleep; a request starts it'), ('on', False, 0, 'for another folder'),
                                             ('broken', False, 1, 'not loaded by macOS'), ('failing', False, 1, 'errors.log')):
            with self.subTest(state=state, wakes=wakes):
                self.auto.status, self.auto.wakes = lambda state=state: {'autostart': state}, lambda folder, wakes=wakes: wakes
                said, result, _ = self.check()
                self.assertEqual(result['problems'], problems)
                self.assertIn(part, said)

    def test_files_are_counted_but_never_named(self):
        (self.folder / 'request-ring.json').write_text('{}')
        (self.folder / 'ring.json').write_text('{}')
        said, _, _ = self.check()
        self.assertIn('requests: 1 waiting', said)
        self.assertIn('files: 1 not named', said)
        self.assertNotIn('ring.json', said)
        self.assertTrue((self.folder / 'request-ring.json').exists())

    def test_a_bad_folder_or_a_crash_does_not_stop_the_other_checks(self):
        self.service = lambda read_only: (_ for _ in ()).throw(RuntimeError('private detail'))
        said, result, failed = self.check(self.folder / 'missing')
        self.assertTrue(failed)
        self.assertEqual(result['problems'], 3)
        self.assertIn('RuntimeError at test_watch_check.py', said)
        self.assertNotIn('private', said)


if __name__ == '__main__':
    unittest.main()
