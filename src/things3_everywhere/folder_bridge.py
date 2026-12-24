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
from platform import mac_ver
from time import sleep, time

from . import assistant, link_token
from .errors import BridgeError, unexpected_error
from .local_approval import DEFAULT_SESSION_MINUTES, ROOT, Approvals, iso
from .native_observer import wait_for_access
from .core_tools import NEW
from .tools import dispatch
from .watch_log import Log, open_file, overloaded, watching


READ_TOOLS = ('things_find', 'things_get', 'things_today', 'things_inbox', 'things_search', 'things_get_task', 'things_get_tasks',
              'things_query_tasks', 'things_list_collections', 'things_get_collection', 'things_get_headings',
              'things_get_checklist', 'things_tag_usage')
REQUEST = re.compile(r'request-([A-Za-z0-9_-]{1,40})\.json')
RESPONSE = re.compile(r'response-[A-Za-z0-9_-]{1,40}\.json')
STAGING = re.compile(r'\.(START-HERE\.md|tools\.json|status\.json|response-[A-Za-z0-9_-]{1,40}\.json)\.[0-9a-f]{8}')
MAX_REQUEST_BYTES = 100_000
MAX_READS = 10
SETTLE_SECONDS = 3
STATUS_SECONDS = 20
OWN_FILES = ('START-HERE.md', 'tools.json', 'status.json')
REQUEST_SECONDS = 15 * 60
RESPONSE_SECONDS = 30 * 60
SHAPE = ('Write one JSON object with exactly one of "reads", "steps" or "session"; '
         '"steps" may add "preview": true. See START-HERE.md.')


def _where(error):
    """The kind of fault and where it arose, without its message, which could hold private text."""
    at = error.__traceback__
    while at is not None and at.tb_next is not None:
        at = at.tb_next
    place = f' at {Path(at.tb_frame.f_code.co_filename).name}:{at.tb_lineno}' if at is not None else ''
    return type(error).__name__ + place


def _count(number, noun):
    return f'{number} {noun}' + ('' if number == 1 else 's')


def _read_line(tool, arguments, body, failed):
    """What was asked and how much was found, without titles, notes or search words."""
    word = re.compile(r'[a-z_]{1,30}')  # anything else could be free text
    asked = ', '.join((key if word.fullmatch(key) else 'unknown') + (
        f'={value}' if key in ('list', 'status', 'count_by', 'kind') and isinstance(value, str) and word.fullmatch(value) else '')
                      for key, value in arguments.items())
    if failed:
        found = 'failed: ' + str(body.get('error', {}).get('code', 'unknown'))
    elif type(body.get('total', body.get('count'))) is int:
        found = _count(body.get('total', body.get('count')), 'result')
    else:
        found = 'answered'
    return f"{tool}{f' ({asked})' if asked else ''}: {found}"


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
    def __init__(self, folder, service, approvals=None, clock=time, say=lambda line: None, log=None, wakes=False, access=None):
        """service(read_only=bool) returns a fresh service for one request."""
        self.path = check_folder(folder)
        self.service, self.clock = service, clock
        self.log = log or Log(say, clock=clock)
        self.ignored, self.approved, self.number = set(), None, 0
        self.told = None
        self.access, self.readable, self.denied = access, access is None, False
        self.wakes = wakes  # macOS starts the bridge again when a request appears
        self.approvals = approvals or Approvals()
        self.approvals.notice = self._noticed
        self.asked = None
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
                if self.wakes:
                    self.beat('asleep')
                else:
                    try:
                        os.unlink('status.json', dir_fd=self.fd)
                    except OSError:
                        pass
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

    def _rewrite(self, name, data):
        """Change our own file in place: that leaves the folder itself unchanged, so macOS is not told to start another watch."""
        try:
            descriptor = os.open(name, os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self.fd)
        except OSError:
            return False
        with os.fdopen(descriptor, 'wb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1:
                return False
            stream.write(data)
            stream.truncate()
        return True

    def _stat(self, name):
        return os.stat(name, dir_fd=self.fd, follow_symlinks=False)

    def _prune(self, everything=False):
        for name in os.listdir(self.fd):
            # a half-written answer can stay behind when the watch is stopped at that very moment.
            if RESPONSE.fullmatch(name) or STAGING.fullmatch(name):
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

    # log ----------------------------------------------------------------------

    def _noticed(self, event):
        if event == 'asking':
            self.asked = self.clock()
            self.log.line('wait', 'Approval window opened on this Mac. Nothing changes until you approve.')
        else:
            self.log.line('good', f'You approved with Touch ID or your password, {_count(round(self.clock() - self.asked), "second")} after it opened')
            self.approved = self.clock()

    def _ignored(self, name):
        """Say once why a file gets no answer: a wrong name is the usual reason an assistant waits forever."""
        if name not in self.ignored and len(self.ignored) < 100:
            self.ignored.add(name)
            self.log.line('bad', f'Ignored a file: {name[:80]}. Requests are ordinary files named request-NAME.json, '
                          'where NAME is up to 40 letters, digits, - or _', shared='Ignored a file with a name or type that is not a request')

    def describe(self):
        """The setup a fault usually comes from. Never the token, and nothing from Things itself."""
        try:
            service = self.service(read_only=False)
            info = service.server_info()
            things = info.get('things', {})
            self.log.detail(f"bridge {info.get('package_version')}, commit {str(info.get('source', {}).get('revision_at_start', {}).get('commit'))[:7]}, "
                            f"Python {info.get('python_version')}, macOS {mac_ver()[0]}")
            self.log.detail(f"Things build {things.get('build')}, " + ('reviewed for changes' if things.get('existing_task_build_reviewed') else
                                                                      'NOT reviewed: changes to existing items are refused; run review-build'))
            self.log.detail('changes ' + ('locked to read-only by the environment' if service.policy.startup_profile == 'read-only' else 'allowed with approval'))
        except Exception as error:
            self.log.detail(f'setup could not be read: {_where(error)}')
        try:
            session = 'active' if self.approvals.session_status().get('session') != 'none' else 'none'
            self.log.detail(f"Things token {'saved' if link_token.saved() else 'not saved: This Evening, checklists, copies and order are refused'}, timed session {session}")
        except Exception as error:
            self.log.detail(f'token or session could not be read: {_where(error)}')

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
        results, failures, lines = [], 0, []
        for read in reads:
            body, failed = dispatch(service, read['tool'], read.get('arguments', {}))
            failures += failed
            lines.append((failed, '- ' + _read_line(read['tool'], read.get('arguments', {}), body, failed)))
            results.append({'tool': read['tool'], 'result': body})
        self.log.line('bad' if failures else 'note', f"Answered {_count(len(reads), 'read')}" + (f', {failures} failed' if failures else ''))
        for failed, line in lines:
            self.log.line('bad', line) if failed else self.log.detail(line)
        return {'status': 'failed' if failures else 'done', 'results': results}

    def _steps(self, steps, preview):
        service = self.service(read_only=False)
        if not preview:
            assistant._require_writable(service)
        started = self.clock()
        planned = assistant.plan(service, {'steps': steps}, self.approvals)
        checked = f'checked against Things in {self.clock() - started:.1f} s; needs: ' + (', '.join(planned['capabilities']) or 'nothing')
        if preview:
            self.log.line('note', f"Previewed {_count(len(planned['changes']), 'change')}; nothing written", *self._changes(planned['changes']))
            self.log.detail(checked)
            return {'status': 'done', 'outcome': 'previewed', 'mutated': False,
                    'changes': planned['changes'], 'previews': planned['previews']}
        self.log.line('ask', f"The assistant asked to make {_count(len(planned['changes']), 'change')}:", *self._changes(planned['changes']))
        self.log.detail(checked)
        if planned['approval'] == 'covered_by_session':
            self.log.line('wait', 'No approval window: the timed session you approved covers this')
        self.approved, started = None, self.clock()
        applied = assistant.apply(service, planned['plan_id'], self.approvals)
        results = applied['results']
        good = sum(entry['outcome'] in ('verified', 'unchanged') for entry in results)
        self.log.line('good' if applied['outcome'] == 'completed' else 'bad', ('Done' if applied['outcome'] == 'completed' else 'Stopped') + f': {good} of {len(results)} confirmed in Things',
                  *(f"- {entry['outcome'].replace('_', ' ')}: {entry['change']}{self._why(entry)}" for entry in results
                    if entry['outcome'] not in ('verified', 'unchanged')))
        if any('TIMEOUT' in str(((entry.get('error') or (entry.get('result') or {}).get('error') or {})).get('code')) for entry in results) and overloaded():
            self.log.line('wait', overloaded())
        self.log.detail(f'written and read back in {self.clock() - (self.approved or started):.1f} s')
        for entry in results:
            error = entry.get('error') or (entry.get('result') or {}).get('error') or {}
            self.log.detail(f"step {entry['step']}: {entry['outcome']}" + (f", id {entry['id']}" if entry.get('id') else '') + ''.join(
                f', {key} {value}' for key, value in ((key, error.get(key) or entry.get(key)) for key in (
                    'code', 'outcome', 'verification_stage', 'verification_code', 'writes_done', 'writes_planned')) if error and value is not None))
        return {'status': 'done' if applied['outcome'] == 'completed' else 'failed',
                **{key: applied[key] for key in ('outcome', 'approval', 'results', 'note')}}

    @staticmethod
    def _changes(changes):
        return [('- ' if number == 0 else '  ') + line for change in changes for number, line in enumerate(change.splitlines())]

    @staticmethod
    def _why(entry):
        error = entry.get('error') or (entry.get('result') or {}).get('error') or {}
        return f" ({error['code']}: {error.get('message', '')})" if error.get('code') else ''

    def _session(self, session):
        if (not isinstance(session, dict) or set(session) - {'capabilities', 'minutes'}
                or not isinstance(session.get('capabilities'), list)
                or not all(isinstance(c, str) for c in session['capabilities'])):
            raise BridgeError('INVALID_INPUT', '"session" needs "capabilities" (a list) and optional "minutes".')
        assistant._require_writable(self.service(read_only=False))
        self.log.line('ask', 'The assistant asked for a timed session')
        with self.approvals.exclusive():
            started = self.approvals.start_session(session['capabilities'],
                                                   session.get('minutes', DEFAULT_SESSION_MINUTES))
        self.log.line('good', 'Session started: changes it covers will not ask again. End it early with: things3-everywhere session end')
        return {'status': 'done', **started}

    def _allowed(self):
        """Before the first request: macOS may ask the person whether this program may read Things."""
        if not self.readable:
            try:
                self.access(lambda: self.log.line('wait', 'macOS is asking whether Python may access data from other apps. Click Allow.'))
            except BridgeError as error:
                self.denied = error.code == 'DATA_ACCESS_DENIED'
                raise
            self.readable = True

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

    def beat(self, state):
        """Lets the assistant see that someone is listening before it writes a request, and whether it is worth waiting."""
        now = self.clock()
        if self.told is None or self.told[0] != state or not 0 <= now - self.told[1] < STATUS_SECONDS:
            data = _json({'state': state, 'updated_at': iso(now), 'updated_every_seconds': STATUS_SECONDS})
            if self.told is None or not self._rewrite('status.json', data):
                self._write('status.json', data)
            self.told = state, now

    def poll(self):
        """Answer every waiting request once, oldest first. Returns how many were answered."""
        self._prune()
        self.beat('ready')
        waiting = []
        for name in os.listdir(self.fd):
            if REQUEST.fullmatch(name):
                try:
                    waiting.append((self._stat(name).st_mtime_ns, name))
                except FileNotFoundError:
                    pass
            elif not (name.startswith('.') or name in OWN_FILES or RESPONSE.fullmatch(name)):
                self._ignored(name)
        answered = 0
        for written, name in sorted(waiting):
            began = self.clock()
            answer = 'response-' + REQUEST.fullmatch(name)[1] + '.json'
            try:
                try:
                    ready, request = self._take(name)
                except OSError:
                    self._ignored(name)
                    continue  # a link, pipe, folder or vanished file is never a request.
                if not ready:
                    continue
                self.number += 1  # an assistant may name a request after a task, so the shared log only counts them
                waited = f'picked up {max(0, began - written / 1e9):.1f} s after it was written'
                self.log.detail(f'{name}: {waited}', f'request {self.number}: {waited}')
                # if the watch dies midway, this says the outcome is unknown.
                self._write(answer, _json({'status': 'working', 'note': 'Waiting for Things or for Touch ID on the Mac. '
                                           'If this never changes, do not send it again; ask the person to check Things.'}))
                self.busy = True
                self.beat('working')
                self._allowed()
                body = self._answer(request)
            except BridgeError as error:
                body = {'status': 'failed', 'error': error.public()}
                self.log.line('bad', f'Not done: {error.message} ({error.code})', shared=f'Not done: {error.code}')
                self.log.detail(f'outcome {error.outcome}')
            except Exception as error:
                body = {'status': 'failed', 'error': unexpected_error().public()}
                self.log.line('bad', 'Not done: unexpected error')
                self.log.detail(_where(error))
            self._write(answer, _json(body))
            took = f"{body['status']}, {self.clock() - began:.1f} s in all"
            self.log.detail(f'{answer}: {took}', f'request {self.number}: {took}')
            self.busy = False
            answered += 1
        self.beat('ready')
        return answered


def _json(value):
    return json.dumps(value, ensure_ascii=True, indent=2).encode('ascii') + b'\n'


def _stop(*_):
    raise KeyboardInterrupt


def watch(folder, service, *, say, interval=1.0, verbose=False, color=False, log_file=None, idle=None, wakes=False):
    """`idle`: minutes without a request after which to stop, or 0 for never. macOS starts it that way, so it must leave the
    folder untouched when nothing is waiting: its own changes there would start it again, without end."""
    path = check_folder(folder)
    if idle is not None and not any(REQUEST.fullmatch(name) for name in os.listdir(path)):
        return {'outcome': 'nothing_waiting'}
    if idle is not None and watching(path):
        return {'outcome': 'already_watching'}  # one the person opened; it answers
    log = Log(say, verbose=verbose, color=color, file=open_file(log_file, folder) if log_file else None)
    bridge = FolderBridge(folder, service, log=log, wakes=wakes, access=wait_for_access)
    # closing the Terminal window must also remove the answers.
    for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(number, _stop)
    with bridge.opened():
        log.line('good', f'Watching {bridge.path}', shared='Started watching')
        log.line('note', 'Reads are answered straight away; every change needs your approval. Press Control-C to stop.')
        if log_file:
            log.line('note', 'A log without task names is also kept in the file you named.')
        if verbose or log_file:
            bridge.describe()
        last = time()
        try:
            while True:
                if bridge.poll():
                    last = time()
                if bridge.denied and wakes:
                    log.line('note', 'Stopped. The next request starts it again, and macOS asks again.')
                    return {'outcome': 'access_denied'}  # macOS keeps a refusal for as long as this process runs
                if idle and time() - last > idle * 60:
                    log.line('note', f'Stopped after {idle} quiet minutes. The next request starts it again.' if wakes else f'Stopped after {idle} quiet minutes.')
                    return {'outcome': 'idle'}
                sleep(interval)
        except KeyboardInterrupt:
            if bridge.busy:
                log.line('bad', 'Stopped during a request. Check Things before asking for it again.')
            log.line('note', 'Stopped. Answers were removed from the folder.')
    return {'outcome': 'stopped_watching'}
