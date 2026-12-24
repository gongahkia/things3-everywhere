"""Lets macOS start `watch` when a file appears in the assistant's folder, and only then.

One launchd job for one folder. It holds no task data and runs nothing until the folder changes;
`watch --idle 0` then answers what is waiting and stays on until logout.
"""

import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys
from time import sleep

from .errors import BridgeError

LABEL = 'com.things3everywhere.watch'
AGENTS = Path('~/Library/LaunchAgents').expanduser()
LOG = Path('~/Library/Logs/things3-everywhere-watch.log').expanduser()
IDLE_MINUTES = 0  # stay on until logout: macOS asks again to let Python read Things each time it starts
START_SECONDS = 60  # macOS may first ask the person to let Python use the folder
# A lock set where the person turns this on must also hold when macOS starts it.
CARRIED = ('THINGS_ALLOW_WRITES', 'THINGS_PERMISSION_PROFILE', 'THINGS_APP_PATH', 'THINGS_TOOLSET')


class Autostart:
    def __init__(self, label=LABEL, agents=AGENTS, log=LOG, idle=IDLE_MINUTES, run=subprocess.run, env=os.environ, wait=sleep):
        self.label, self.log, self.idle, self._run, self.env, self._wait = label, Path(log), idle, run, env, wait
        self.errors = self.log.with_suffix('.errors.log')
        self.plist = Path(agents) / f'{label}.plist'
        self.domain = f'gui/{os.getuid()}'

    def _launchctl(self, *arguments):
        """What it printed, or None if it failed."""
        try:
            process = self._run(['/bin/launchctl', *arguments], capture_output=True, text=True, timeout=20, check=False)
        except (OSError, subprocess.SubprocessError):
            return None
        return process.stdout if process.returncode == 0 else None

    def _last(self):
        """(running, last exit code or None if it never finished), or None when not loaded."""
        text = self._launchctl('print', f'{self.domain}/{self.label}')
        if text is None:
            return None
        code = re.search(r'^\tlast exit code = (\d+)', text, re.M)
        return bool(re.search(r'^\tstate = running', text, re.M)), int(code[1]) if code else None

    def folder(self):
        """The folder the installed job is for, or None."""
        try:
            return Path(plistlib.loads(self.plist.read_bytes())['WatchPaths'][0])
        except (OSError, KeyError, IndexError, TypeError, ValueError, plistlib.InvalidFileException):
            return None

    def loaded(self):
        return self._last() is not None

    def wakes(self, folder):
        """Whether a request in this folder starts the bridge."""
        return self.folder() == Path(folder).expanduser().resolve() and self.loaded()

    def status(self):
        folder = self.folder()
        if folder is None:
            return {'autostart': 'off'}
        last = self._last()
        state = 'broken' if last is None else 'failing' if not last[0] and last[1] else 'on'
        return {'autostart': state, 'folder': str(folder), 'log': str(self.log), **({'errors': str(self.errors)} if state == 'failing' else {})}

    def _starts(self):
        """Runs the job once. macOS can accept a job and still not let it read its own files, as on the Desktop."""
        if self._launchctl('kickstart', f'{self.domain}/{self.label}') is None:
            return False
        for _ in range(START_SECONDS * 2):
            last = self._last()
            if last is None:
                return False
            if last[1] is not None and not last[0]:
                return last[1] == 0
            self._wait(0.5)
        return False

    def _unload(self):
        self._launchctl('bootout', f'{self.domain}/{self.label}')
        for _ in range(20):
            if not self.loaded():
                return
            self._wait(0.25)
        raise BridgeError('AUTOSTART_FAILED', 'macOS did not stop the earlier job. Try again in a minute.')

    def on(self, folder):
        from .folder_bridge import FolderBridge, check_folder
        folder = check_folder(folder)
        before = self.folder()
        self._unload()
        if before is not None and before != folder:
            self._forget(before)
        # leaves the instructions and an "asleep" status behind, so the assistant knows it can wake the bridge.
        with FolderBridge(folder, None, wakes=True).opened():
            pass
        job = {'Label': self.label, 'WatchPaths': [str(folder)],
               # Python itself, not the command: macOS refuses a background script the Desktop, but lets Python ask.
               'ProgramArguments': [sys.executable, '-m', 'things3_everywhere.cli', 'watch', '--idle', str(self.idle), '--log', str(self.log), str(folder)],
               'EnvironmentVariables': {key: self.env[key] for key in CARRIED if key in self.env},
               'StandardOutPath': '/dev/null', 'StandardErrorPath': str(self.errors)}
        self.plist.parent.mkdir(parents=True, exist_ok=True)
        self.log.parent.mkdir(parents=True, exist_ok=True)
        self.errors.unlink(missing_ok=True)
        os.close(os.open(self.errors, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        staging = self.plist.with_name(f'.{self.plist.name}.{os.getpid()}')
        descriptor = os.open(staging, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(descriptor, 'wb') as stream:
            plistlib.dump(job, stream)
        os.replace(staging, self.plist)
        self._launchctl('enable', f'{self.domain}/{self.label}')
        accepted = self._launchctl('bootstrap', self.domain, str(self.plist)) is not None
        if not accepted or not self._starts():
            self.off()
            raise BridgeError('AUTOSTART_FAILED', 'Automatic starting is off: ' + (
                f'macOS accepted the job, but the bridge could not start. If macOS asked to let Python use the folder, allow it and try again. Details: {self.errors}'
                if accepted else 'macOS did not accept the job.'))
        return self.status()

    def off(self):
        folder = self.folder()
        self._unload()
        self.plist.unlink(missing_ok=True)
        if folder is not None:
            self._forget(folder)
        return self.status()

    @staticmethod
    def _forget(folder):
        """A status that says "asleep" would be untrue now. A running watch rewrites its own."""
        try:
            path = Path(folder) / 'status.json'
            if path.is_symlink() or b'"asleep"' in path.read_bytes()[:500]:
                path.unlink()
        except OSError:
            pass
