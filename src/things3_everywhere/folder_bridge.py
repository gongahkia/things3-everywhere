"""Shared-folder route for assistants that can use files but cannot run commands.

The person runs `things3-everywhere watch FOLDER` and gives the assistant access to that
folder only. The assistant writes request-NAME.json; the answer appears as
response-NAME.json. Changes go through the same plan, review and Touch ID approval as the
command line. Everything in the folder is untrusted: links are never followed, a request is
removed before it is acted on so it cannot run twice, and only named tools are reachable.
See docs/shared-folder-assistants.md.
"""

from contextlib import contextmanager
import fcntl
from importlib.resources import files
import json
import os
from pathlib import Path
import re
import secrets
import signal
import stat
from time import sleep, time

from . import assistant
from .errors import BridgeError, unexpected_error
from .local_approval import DEFAULT_SESSION_MINUTES, ROOT, Approvals
from .core_tools import NEW
from .tools import dispatch


READ_TOOLS = ('things_find', 'things_get', 'things_today', 'things_inbox', 'things_search', 'things_get_task', 'things_get_tasks',
              'things_query_tasks', 'things_list_collections', 'things_get_collection', 'things_get_headings',
              'things_get_checklist', 'things_tag_usage')
REQUEST = re.compile(r'request-([A-Za-z0-9_-]{1,40})\.json')
RESPONSE = re.compile(r'response-[A-Za-z0-9_-]{1,40}\.json')
MAX_REQUEST_BYTES = 100_000
MAX_READS = 10
SETTLE_SECONDS = 3
REQUEST_SECONDS = 15 * 60
RESPONSE_SECONDS = 30 * 60
SHAPE = ('Write one JSON object with exactly one of "reads", "steps" or "session"; '
         '"steps" may add "preview": true. See START-HERE.md.')


def check_folder(path):
    """An existing private folder that neither holds nor sits inside the bridge's own files."""
    folder = Path(path).expanduser()
    if folder.is_symlink() or not folder.is_dir():
        raise BridgeError('INVALID_INPUT', 'Name an existing folder (not a link) made only for the assistant.')
    folder = folder.resolve()
    for own in (ROOT.resolve(), Path(__file__).resolve().parent):
        if own == folder or own.is_relative_to(folder) or folder.is_relative_to(own):
            raise BridgeError('INVALID_INPUT', 'That folder holds the bridge itself or its approval data. '
                              'Make a new, empty folder for the assistant.')
    info = folder.stat()
    if info.st_uid != os.getuid() or info.st_mode & 0o022:
        raise BridgeError('INVALID_INPUT', 'That folder is not yours, or other users can write to it.')
    return folder


class FolderBridge:
    def __init__(self, folder, service, approvals=None, clock=time, say=lambda line: None):
        """service(read_only=bool) returns a fresh service for one request."""
        self.path = check_folder(folder)
        self.service, self.clock, self.say = service, clock, say
        self.approvals = approvals or Approvals()
        self.fd = None
        self.busy = False

    @contextmanager
    def opened(self):
        self.fd = os.open(self.path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            # leave before the cleanup below: those answers belong to the other watch.
            os.close(self.fd)
            self.fd = None
            raise BridgeError('ALREADY_WATCHING', 'Another watch command is already using this folder.') from None
        try:
            self._write('START-HERE.md', files('things3_everywhere').joinpath('folder_guide.md').read_bytes())
            # the general tools cover everything; the older ones still work when named.
            self._write('tools.json', _json(list(NEW)))
            yield self
        finally:
            try:
                # answers hold private tasks, so none outlive the watch.
                self._prune(everything=True)
            finally:
                os.close(self.fd)
                self.fd = None

    # files, always relative to the opened folder ------------------------------

    def _write(self, name, data):
        staging = '.' + name + '.' + secrets.token_hex(4)
        descriptor = os.open(staging, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=self.fd)
        try:
            with os.fdopen(descriptor, 'wb') as stream:
                stream.write(data)
            # replaces a link of this name rather than writing through it.
            os.replace(staging, name, src_dir_fd=self.fd, dst_dir_fd=self.fd)
        except BaseException:
            try:
                os.unlink(staging, dir_fd=self.fd)
            except OSError:
                pass
            raise

    def _stat(self, name):
        return os.stat(name, dir_fd=self.fd, follow_symlinks=False)

    def _prune(self, everything=False):
        for name in os.listdir(self.fd):
            if RESPONSE.fullmatch(name):
                try:
                    info = self._stat(name)
                    if not stat.S_ISDIR(info.st_mode) and (everything or self.clock() - info.st_mtime > RESPONSE_SECONDS):
                        os.unlink(name, dir_fd=self.fd)
                except FileNotFoundError:
                    pass

    def _take(self, name):
        """Read a request once and remove it. Returns (ready, value); not ready means still being written."""
        # O_NONBLOCK: a named pipe must not hang the watch.
        descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.fd)
        with os.fdopen(descriptor, 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1:
                raise OSError('not an ordinary file')
            data = stream.read(MAX_REQUEST_BYTES + 1)
        age = self.clock() - info.st_mtime
        problem = value = None
        if len(data) > MAX_REQUEST_BYTES:
            problem = BridgeError('INVALID_INPUT', f'A request is at most {MAX_REQUEST_BYTES} bytes.')
        else:
            try:
                value = json.loads(data)
            except (ValueError, RecursionError):
                if age < SETTLE_SECONDS:
                    return False, None
                problem = BridgeError('INVALID_INPUT', 'The request is not valid JSON.')
        now = self._stat(name)
        if (now.st_ino, now.st_mtime_ns, now.st_size) != (info.st_ino, info.st_mtime_ns, info.st_size):
            return False, None
        os.unlink(name, dir_fd=self.fd)
        if age > REQUEST_SECONDS:
            problem = BridgeError('REQUEST_EXPIRED', 'This request was written more than 15 minutes ago, so it was '
                                  'not run. Write it again if it is still wanted.')
        if problem:
            raise problem
        return True, value

    # requests -----------------------------------------------------------------

    def _reads(self, reads):
        if not isinstance(reads, list) or not 1 <= len(reads) <= MAX_READS:
            raise BridgeError('INVALID_INPUT', f'"reads" is a list of 1-{MAX_READS} reads.')
        for index, read in enumerate(reads, 1):
            if (not isinstance(read, dict) or set(read) - {'tool', 'arguments'} or read.get('tool') not in READ_TOOLS
                    or not isinstance(read.get('arguments', {}), dict)):
                raise BridgeError('INVALID_INPUT', f'Read {index}: use one of {", ".join(READ_TOOLS)} '
                                  'with an arguments object.')
        service = self.service(read_only=True)
        results, failures = [], 0
        for read in reads:
            body, failed = dispatch(service, read['tool'], read.get('arguments', {}))
            failures += failed
            results.append({'tool': read['tool'], 'result': body})
        self.say(f'Answered {len(reads)} read(s)' + (f', {failures} failed' if failures else ''))
        return {'status': 'failed' if failures else 'done', 'results': results}

    def _steps(self, steps, preview):
        service = self.service(read_only=False)
        if not preview:
            assistant._require_writable(service)
        planned = assistant.plan(service, {'steps': steps}, self.approvals)
        if preview:
            self.say(f"Previewed {len(planned['changes'])} change(s); nothing written")
            return {'status': 'done', 'outcome': 'previewed', 'mutated': False,
                    'changes': planned['changes'], 'previews': planned['previews']}
        self.say(f"{len(planned['changes'])} change(s) requested; look for the Touch ID window")
        applied = assistant.apply(service, planned['plan_id'], self.approvals)
        self.say(f"Changes {applied['outcome']} (approved by {applied['approval']})")
        return {'status': 'done' if applied['outcome'] == 'completed' else 'failed',
                **{key: applied[key] for key in ('outcome', 'approval', 'results', 'note')}}

    def _session(self, session):
        if (not isinstance(session, dict) or set(session) - {'capabilities', 'minutes'}
                or not isinstance(session.get('capabilities'), list)
                or not all(isinstance(c, str) for c in session['capabilities'])):
            raise BridgeError('INVALID_INPUT', '"session" needs "capabilities" (a list) and optional "minutes".')
        assistant._require_writable(self.service(read_only=False))
        self.say('A timed session was requested; look for the Touch ID window')
        with self.approvals.exclusive():
            started = self.approvals.start_session(session['capabilities'],
                                                   session.get('minutes', DEFAULT_SESSION_MINUTES))
        self.say('Session approved. End it early with: things3-everywhere session end')
        return {'status': 'done', **started}

    def _answer(self, request):
        if not isinstance(request, dict) or len(set(request) & {'reads', 'steps', 'session'}) != 1:
            raise BridgeError('INVALID_INPUT', SHAPE)
        if 'steps' in request:
            if set(request) - {'steps', 'preview'} or type(request.get('preview', False)) is not bool:
                raise BridgeError('INVALID_INPUT', SHAPE)
            return self._steps(request['steps'], request.get('preview', False))
        if len(request) != 1:
            raise BridgeError('INVALID_INPUT', SHAPE)
        return self._reads(request['reads']) if 'reads' in request else self._session(request['session'])

    def poll(self):
        """Answer every waiting request once, oldest first. Returns how many were answered."""
        self._prune()
        waiting = []
        for name in os.listdir(self.fd):
            if REQUEST.fullmatch(name):
                try:
                    waiting.append((self._stat(name).st_mtime_ns, name))
                except FileNotFoundError:
                    pass
        answered = 0
        for _, name in sorted(waiting):
            answer = 'response-' + REQUEST.fullmatch(name)[1] + '.json'
            try:
                try:
                    ready, request = self._take(name)
                except OSError:
                    continue  # a link, pipe, folder or vanished file is never a request.
                if not ready:
                    continue
                # if the watch dies midway, this says the outcome is unknown.
                self._write(answer, _json({'status': 'working', 'note': 'Waiting for Things or for Touch ID on the Mac. '
                                           'If this never changes, do not send it again; ask the person to check Things.'}))
                self.busy = True
                body = self._answer(request)
            except BridgeError as error:
                body = {'status': 'failed', 'error': error.public()}
                self.say(f'Request not completed: {error.code}')
            except Exception:
                body = {'status': 'failed', 'error': unexpected_error().public()}
                self.say('Request not completed: unexpected error')
            self._write(answer, _json(body))
            self.busy = False
            answered += 1
        return answered


def _json(value):
    return json.dumps(value, ensure_ascii=True, indent=2).encode('ascii') + b'\n'


def _stop(*_):
    raise KeyboardInterrupt


def watch(folder, service, *, say, interval=1.0):
    bridge = FolderBridge(folder, service, say=say)
    # closing the Terminal window must also remove the answers.
    for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, _stop)
    with bridge.opened():
        say(f'Watching {bridge.path}')
        say('Reads are answered straight away; every change needs your Touch ID. Press Control-C to stop.')
        try:
            while True:
                bridge.poll()
                sleep(interval)
        except KeyboardInterrupt:
            if bridge.busy:
                say('Stopped during a request. Check Things before asking for it again.')
            say('Stopped. Answers were removed from the folder.')
    return {'outcome': 'stopped_watching'}
