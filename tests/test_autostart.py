"""Automatic starting with a stand-in for launchctl; no job is ever installed."""

import json
from pathlib import Path
import plistlib
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from things3_everywhere.autostart import Autostart
from things3_everywhere.errors import BridgeError
from things3_everywhere.folder_bridge import FolderBridge, watch
from things3_everywhere.local_approval import Approvals

from temp_support import temp_folder
from test_assistant_approval import SoftwareApprover


class AutostartTests(unittest.TestCase):
    def setUp(self):
        self.folder, self.home = temp_folder(self).resolve(), temp_folder(self)
        self.jobs, self.asked, self.refuse, self.exit = set(), [], False, 0
        self.auto = Autostart('test.watch', self.home / 'agents', self.home / 'logs' / 'w.log', run=self.launchctl,
                              env={'THINGS_ALLOW_WRITES': 'false', 'SECRET': 'x'}, wait=lambda seconds: None)

    def launchctl(self, arguments, **_):
        action = arguments[1]
        self.asked.append(action)
        ok, text = True, ''
        if action == 'bootstrap':
            ok = not self.refuse
            if ok:
                self.jobs.add(plistlib.loads(Path(arguments[3]).read_bytes())['Label'])
        elif action == 'bootout':
            self.jobs.discard(arguments[2].split('/')[-1])
        elif action == 'print':
            ok = arguments[2].split('/')[-1] in self.jobs
            text = f'x = {{\n\tstate = not running\n\tlast exit code = {self.exit}\n}}'
        return subprocess.CompletedProcess(arguments, 0 if ok else 1, text, '')

    def state(self):
        return json.loads((self.folder / 'status.json').read_text())['state']

    def test_on_watches_only_that_folder_and_keeps_a_lock(self):
        self.assertEqual(self.auto.on(self.folder)['autostart'], 'on')
        job = plistlib.loads(self.auto.plist.read_bytes())
        self.assertEqual(job['WatchPaths'], [str(self.folder)])
        self.assertEqual(job['ProgramArguments'][:6], [sys.executable, '-m', 'things3_everywhere.cli', 'watch', '--idle', '0'])
        self.assertIn('kickstart', self.asked)
        self.assertEqual(job['EnvironmentVariables'], {'THINGS_ALLOW_WRITES': 'false'})
        self.assertFalse({'KeepAlive', 'RunAtLoad', 'StartInterval'} & set(job), 'it only ever runs for a request')
        self.assertEqual(self.auto.plist.stat().st_mode & 0o777, 0o600)
        self.assertTrue(self.auto.wakes(self.folder))
        self.assertFalse(self.auto.wakes(self.home))
        self.assertEqual(self.state(), 'asleep')
        self.assertTrue((self.folder / 'START-HERE.md').exists())

    def test_off_leaves_nothing_behind_and_can_be_repeated(self):
        self.auto.on(self.folder)
        for _ in range(2):
            self.assertEqual(self.auto.off(), {'autostart': 'off'})
        self.assertEqual((self.jobs, list((self.home / 'agents').iterdir())), (set(), []))
        self.assertFalse((self.folder / 'status.json').exists())

    def test_moving_to_another_folder_stops_the_first(self):
        other = temp_folder(self).resolve()
        self.auto.on(self.folder)
        self.auto.on(other)
        self.assertEqual(self.auto.folder(), other)
        self.assertFalse((self.folder / 'status.json').exists())

    def test_a_refused_job_leaves_it_off(self):
        self.refuse = True
        with self.assertRaises(BridgeError):
            self.auto.on(self.folder)
        self.assertEqual(self.auto.status(), {'autostart': 'off'})
        self.assertFalse((self.folder / 'status.json').exists())

    def test_an_accepted_job_that_cannot_start_is_turned_off_again(self):
        self.exit = 1
        with self.assertRaises(BridgeError) as caught:
            self.auto.on(self.folder)
        self.assertIn('could not start', caught.exception.message)
        self.assertEqual((self.auto.status(), self.jobs), ({'autostart': 'off'}, set()))

    def test_a_later_failure_is_reported_with_where_to_look(self):
        self.auto.on(self.folder)
        self.exit = 1
        status = self.auto.status()
        self.assertEqual((status['autostart'], status['errors']), ('failing', str(self.auto.errors)))

    def test_one_the_person_opened_is_left_to_answer(self):
        (self.folder / 'request-a.json').write_text('{}')
        with FolderBridge(self.folder, None, approvals=Approvals(SoftwareApprover(), folder=self.home / 'a')).opened():
            self.assertEqual(watch(self.folder, None, say=lambda line: None, idle=1), {'outcome': 'already_watching'})
        self.assertTrue((self.folder / 'request-a.json').exists())

    def test_started_by_macos_it_prints_no_task_names(self):
        box = self.folder / 'box'
        box.mkdir(mode=0o700)
        (box / 'request-a.json').write_text('{}')
        code = ('import sys; from unittest.mock import patch; from things3_everywhere import cli, folder_bridge; '
                'folder_bridge.watch = lambda *a, say, **k: (say("Buy milk"), {"outcome": "idle"})[1]; '
                'sys.argv = ["x", "watch", "--idle", "0", *sys.argv[1:]]; cli.main()')
        for extra, shown in ((['--log', str(self.home / 'w.log')], False), ([], True)):
            process = subprocess.run([sys.executable, '-c', code, *extra, str(box)], capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual((process.returncode, 'milk' in process.stderr), (0, shown), process.stderr)

    def test_a_risky_folder_or_a_running_watch_is_refused_and_nothing_is_installed(self):
        with self.assertRaises(BridgeError):
            self.auto.on(Path.home())
        with FolderBridge(self.folder, None, approvals=Approvals(SoftwareApprover(), folder=self.home / 'a')).opened():
            with self.assertRaises(BridgeError) as caught:
                self.auto.on(self.folder)
        self.assertEqual(caught.exception.code, 'ALREADY_WATCHING')
        self.assertFalse(self.auto.plist.exists())

    def test_a_job_macos_forgot_is_reported(self):
        self.auto.on(self.folder)
        self.jobs.clear()
        self.assertEqual(self.auto.status()['autostart'], 'broken')
        self.assertFalse(self.auto.wakes(self.folder))

    def test_started_with_nothing_waiting_it_leaves_the_folder_untouched(self):
        # otherwise its own changes would start it again, for ever.
        (self.folder / 'other.txt').write_text('x')
        before = self.folder.stat().st_mtime_ns, sorted(p.name for p in self.folder.iterdir())
        self.assertEqual(watch(self.folder, None, say=lambda line: None, idle=1), {'outcome': 'nothing_waiting'})
        self.assertEqual((self.folder.stat().st_mtime_ns, sorted(p.name for p in self.folder.iterdir())), before)

    def test_a_refusal_ends_it_so_that_macos_can_ask_again_but_quiet_does_not(self):
        (self.folder / 'request-a.json').write_text('{"reads": [{"tool": "things_inbox"}]}')
        refuse = Mock(side_effect=BridgeError('DATA_ACCESS_DENIED', 'no'))
        with patch('things3_everywhere.folder_bridge.wait_for_access', refuse), patch('things3_everywhere.folder_bridge.signal.signal'):
            self.assertEqual(watch(self.folder, None, say=lambda line: None, idle=0, wakes=True), {'outcome': 'access_denied'})
        self.assertEqual(self.state(), 'asleep')
        (self.folder / 'request-a.json').write_text('{')
        clock = iter(range(0, 10**9, 10**6))
        with patch('things3_everywhere.folder_bridge.time', lambda: next(clock)), patch('things3_everywhere.folder_bridge.signal.signal'), \
                patch('things3_everywhere.folder_bridge.sleep', side_effect=[None, None, KeyboardInterrupt]):
            self.assertEqual(watch(self.folder, None, say=lambda line: None, idle=0, wakes=True), {'outcome': 'stopped_watching'})

    def test_a_running_watch_updates_its_status_without_changing_the_folder(self):
        now = [1_000_000.0]
        bridge = FolderBridge(self.folder, None, approvals=Approvals(SoftwareApprover(), folder=self.home / 'a'), clock=lambda: now[0], wakes=True)
        with bridge.opened():
            bridge.poll()
            before, first = self.folder.stat().st_mtime_ns, (self.folder / 'status.json').read_text()
            now[0] += 60
            bridge.poll()
            self.assertEqual(self.folder.stat().st_mtime_ns, before)
            self.assertNotEqual((self.folder / 'status.json').read_text(), first)
            target = self.home / 'target'
            target.write_text('untouched')
            (self.folder / 'status.json').unlink()
            (self.folder / 'status.json').symlink_to(target)
            now[0] += 60
            bridge.poll()
            self.assertEqual(target.read_text(), 'untouched')
        self.assertEqual(self.state(), 'asleep')


if __name__ == '__main__':
    unittest.main()
