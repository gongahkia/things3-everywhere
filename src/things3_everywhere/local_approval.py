"""Touch ID approval for command-line assistants: one-batch plans and timed sessions.

An assistant that can run commands (but cannot host MCP forms) proposes changes as a
plan, then applies it. Applying needs either a Touch ID approval of that exact plan or
an active session that a Touch ID approval granted earlier. Approvals are signed by a
Secure Enclave key that requires user presence, so the assistant cannot mint one.

Threat model: this stops an assistant that uses the documented commands, including one
misled by task content, from writing without the person's Touch ID. It is not a sandbox
against a caller that deliberately edits this code, its files or Things directly.
"""

import base64
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
from time import time

from .errors import BridgeError
from .permissions import CAPABILITIES


ROOT = Path.home() / 'Library/Application Support/Things3Everywhere'
APPROVAL_DIR = ROOT / 'approval'
HELPER = ROOT / 'bin/things3e-approve'
HELPER_SOURCE = Path(__file__).with_name('approval_helper.swift')
PLAN_SECONDS = 15 * 60
PROMPT_SECONDS = 2 * 120 + 30
DEFAULT_SESSION_MINUTES = 30
MAX_SESSION_MINUTES = 8 * 60
PLAN_ID = re.compile(r'[0-9a-f]{16}')

CAPABILITY_TEXT = {
    'create_tasks': 'create tasks', 'create_projects': 'create projects', 'create_areas': 'create areas',
    'create_tags': 'create tags', 'edit_tasks': 'edit task titles, notes and tags',
    'schedule_tasks': 'change when tasks are scheduled', 'change_deadlines': 'change deadlines',
    'move_tasks': 'move tasks between projects and areas', 'complete_tasks': 'complete tasks',
    'cancel_tasks': 'cancel tasks', 'reopen_tasks': 'reopen tasks',
    'delete_tasks': "delete tasks (moved to Things' Trash)",
    'delete_projects': "delete projects and everything in them (moved to Things' Trash)",
    'restore_tasks': "put tasks back from Things' Trash",
    'restore_projects': "put projects back from Things' Trash",
    'edit_projects': 'edit project names, notes, tags, deadlines and schedules',
    'complete_projects': 'complete projects, with their open tasks',
    'cancel_projects': 'cancel projects, with their open tasks',
    'reopen_projects': 'reopen projects',
    'move_projects': 'move projects into or out of areas',
    'edit_areas': 'rename areas and change their tags',
    'edit_tags': 'rename tags and put them under other tags',
}


def session_view(capabilities, subtitle):
    return {'kind': 'session', 'subtitle': subtitle,
            'rows': [{'kind': c, 'text': CAPABILITY_TEXT[c][0].upper() + CAPABILITY_TEXT[c][1:]}
                     for c in capabilities],
            'footnote': 'Each change is still checked and read back. You can end this early.',
            'action': 'Allow'}


APPROVAL_METHODS = ('auto', 'touch_id', 'form')


def touch_id_ready(folder=APPROVAL_DIR, helper=HELPER):
    try:
        return helper.is_file() and len((folder / 'key.pub').read_bytes()) == 64
    except OSError:
        return False


class MCPApproval:
    """How an MCP server asks for approval: Touch ID when set up (auto), always (touch_id), or the
    client's form (form). An unknown method fails closed to touch_id."""

    def __init__(self, method='auto', approvals=None, ready=touch_id_ready):
        self.method = method if method in APPROVAL_METHODS else 'touch_id'
        self.approvals = approvals or Approvals()
        self.ready = ready

    def active(self):
        return self.method == 'touch_id' or (self.method == 'auto' and self.ready())


def _duration(minutes):
    hours, rest = divmod(minutes, 60)
    if not hours:
        return f'{minutes} minute' + ('s' if minutes != 1 else '')
    text = f'{hours} hour' + ('s' if hours != 1 else '')
    return text + (f' {rest} min' if rest else '')


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode('ascii')


def iso(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat(timespec='seconds')


def verify_signature(public_raw, payload, signature):
    """ECDSA P-256/SHA-256 over payload, as CryptoKit's Secure Enclave key signs it."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    try:
        key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), b'\x04' + public_raw)
        key.verify(signature, payload, ec.ECDSA(hashes.SHA256()))
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


class HelperApprover:
    """The Secure Enclave helper at its fixed install path. Paths are not taken from the
    environment, so a caller cannot point the bridge at a different key or helper."""

    def __init__(self, helper=HELPER, folder=APPROVAL_DIR, run=subprocess.run):
        self.helper, self.folder, self.run = helper, folder, run

    def public_key(self):
        try:
            raw = (self.folder / 'key.pub').read_bytes()
        except OSError:
            raw = b''
        if len(raw) != 64:
            raise BridgeError('APPROVAL_NOT_SET_UP', 'Touch ID approval is not set up. Run: things3-everywhere approval setup')
        return raw

    def approve(self, title, detail, reason, payload, view=None):
        if not self.helper.is_file():
            raise BridgeError('APPROVAL_NOT_SET_UP', 'Touch ID approval is not set up. Run: things3-everywhere approval setup')
        request = json.dumps({'title': title, 'detail': detail, 'reason': reason, 'view': view,
                              'payload': base64.b64encode(payload).decode('ascii')})
        try:
            process = self.run([str(self.helper), 'approve'], input=request.encode('utf-8'),
                               capture_output=True, timeout=PROMPT_SECONDS, check=False)
            body = json.loads(process.stdout or b'{}')
        except subprocess.TimeoutExpired:
            raise BridgeError('APPROVAL_EXPIRED', 'The Touch ID approval timed out. Nothing was written.') from None
        except (OSError, ValueError):
            raise BridgeError('APPROVAL_UNAVAILABLE', 'The Touch ID helper could not run. Nothing was written.') from None
        if process.returncode == 3:
            raise BridgeError('APPROVAL_DENIED', 'The person declined. Nothing was written; do not retry unless asked.')
        if process.returncode == 4:
            raise BridgeError('APPROVAL_CANCELED', 'The approval was canceled or timed out. Nothing was written.')
        if process.returncode != 0 or body.get('outcome') != 'approved':
            raise BridgeError('APPROVAL_UNAVAILABLE', 'Touch ID approval failed ({}). Nothing was written.'.format(
                body.get('code', 'UNKNOWN') if isinstance(body, dict) else 'UNKNOWN'))
        try:
            return base64.b64decode(body['signature'], validate=True)
        except (KeyError, TypeError, ValueError):
            raise BridgeError('APPROVAL_UNAVAILABLE', 'The Touch ID helper returned no signature. Nothing was written.') from None


class Approvals:
    def __init__(self, approver=None, folder=APPROVAL_DIR, clock=time):
        self.approver = approver or HelperApprover(folder=folder)
        self.folder, self.clock = folder, clock
        self.notice = lambda event: None  # told 'asking' and 'approved', for a log

    # storage ---------------------------------------------------------------

    def _ensure(self, path):
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        return path

    def _write(self, path, value):
        self._ensure(path.parent)
        staging = path.with_name('.' + path.name + '.' + secrets.token_hex(4))
        descriptor = os.open(staging, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(canonical(value))
        os.replace(staging, path)

    def _read(self, path):
        try:
            value = json.loads(path.read_bytes())
        except (OSError, ValueError):
            return None
        return value if isinstance(value, dict) else None

    @contextmanager
    def exclusive(self):
        """Serialize approvals and writes across separate CLI processes."""
        self._ensure(self.folder)
        with open(self.folder / 'lock', 'a') as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)

    # signing ---------------------------------------------------------------

    def _sign(self, payload, *, title, detail, reason, view):
        public = self.approver.public_key()
        encoded = canonical(payload)
        self.notice('asking')
        signature = self.approver.approve(title, detail, reason, encoded, view=view)
        if not verify_signature(public, encoded, signature):
            raise BridgeError('APPROVAL_INVALID', 'The approval signature did not verify. Nothing was written.')
        self.notice('approved')
        return {'payload': base64.b64encode(encoded).decode('ascii'),
                'signature': base64.b64encode(signature).decode('ascii')}

    def _verified(self, record):
        if record is None:
            return None
        try:
            payload = base64.b64decode(record['payload'], validate=True)
            signature = base64.b64decode(record['signature'], validate=True)
            public = self.approver.public_key()
        except (KeyError, TypeError, ValueError, BridgeError):
            return None
        if not verify_signature(public, payload, signature):
            return None
        try:
            value = json.loads(payload)
        except ValueError:
            return None
        return value if isinstance(value, dict) else None

    # sessions --------------------------------------------------------------

    def start_session(self, capabilities, minutes):
        capabilities = sorted(set(capabilities))
        if not capabilities or not set(capabilities) <= set(CAPABILITIES):
            raise BridgeError('INVALID_INPUT', 'Name one or more capabilities: ' + ', '.join(CAPABILITIES) + '.')
        if type(minutes) is not int or not 1 <= minutes <= MAX_SESSION_MINUTES:
            raise BridgeError('INVALID_INPUT', f'Session minutes must be 1-{MAX_SESSION_MINUTES}.')
        now = self.clock()
        payload = {'v': 1, 'kind': 'session', 'capabilities': capabilities, 'issued_at': now,
                   'expires_at': now + minutes * 60, 'nonce': secrets.token_hex(16)}
        detail = ('For the next {} minutes, an assistant using the Things command line or shared folder may, without asking again:\n\n'
                  .format(minutes) + '\n'.join('  • ' + CAPABILITY_TEXT[c] for c in capabilities) +
                  '\n\nEvery change is still checked and read back. End it early with:\n'
                  '  things3-everywhere session end')
        until = datetime.fromtimestamp(now + minutes * 60).strftime('%-H:%M')
        view = session_view(capabilities, f'Until {until}, an assistant using the Things command line or shared folder can do these '
                                          'without asking again.')
        record = self._sign(payload, title=f'Allow changes to Things for {_duration(minutes)}?', detail=detail,
                            reason=f'allow an assistant to change Things for {_duration(minutes)}', view=view)
        self._write(self.folder / 'session.json', record)
        return self.session_status()

    def session(self):
        payload = self._verified(self._read(self.folder / 'session.json'))
        now = self.clock()
        if (payload is None or payload.get('v') != 1 or payload.get('kind') != 'session'
                or not isinstance(payload.get('capabilities'), list)
                or not isinstance(payload.get('expires_at'), (int, float))
                or not isinstance(payload.get('issued_at'), (int, float))
                or payload['issued_at'] > now + 60 or now >= payload['expires_at']):
            return None
        return payload

    def session_covers(self, capabilities):
        session = self.session()
        return session is not None and set(capabilities) <= set(session['capabilities'])

    def end_session(self):
        (self.folder / 'session.json').unlink(missing_ok=True)
        return self.session_status()

    def session_status(self):
        session = self.session()
        if session is None:
            return {'session': 'none'}
        return {'session': 'active', 'capabilities': session['capabilities'],
                'expires_at': iso(session['expires_at']),
                'minutes_left': max(0, int((session['expires_at'] - self.clock()) // 60))}

    # plans -----------------------------------------------------------------

    def save_plan(self, steps):
        self._prune()
        now = self.clock()
        plan = {'v': 1, 'id': secrets.token_hex(8), 'steps': steps, 'created_at': now,
                'expires_at': now + PLAN_SECONDS}
        self._write(self.folder / 'plans' / (plan['id'] + '.json'), plan)
        return plan

    def load_plan(self, plan_id):
        if not isinstance(plan_id, str) or not PLAN_ID.fullmatch(plan_id):
            raise BridgeError('INVALID_INPUT', 'Use the plan_id printed by the plan command.')
        if (self.folder / 'consumed' / plan_id).exists():
            raise BridgeError('PLAN_ALREADY_APPLIED', 'This plan was already applied. Make a new plan for further changes.')
        plan = self._read(self.folder / 'plans' / (plan_id + '.json'))
        if plan is None or plan.get('id') != plan_id or not isinstance(plan.get('steps'), list):
            raise BridgeError('PLAN_NOT_FOUND', 'No such plan. Make a new plan.')
        if self.clock() >= plan.get('expires_at', 0):
            raise BridgeError('PLAN_EXPIRED', 'The plan expired. Make a new plan.')
        return plan

    def approve_plan(self, plan_id, steps, summaries, kinds=None):
        """One Touch ID approval of this exact list of changes; never stored for reuse."""
        now = self.clock()
        payload = {'v': 1, 'kind': 'plan', 'plan_id': plan_id,
                   'plan_hash': hashlib.sha256(canonical(steps)).hexdigest(),
                   'issued_at': now, 'nonce': secrets.token_hex(16)}
        count = len(summaries)
        noun = 'change' if count == 1 else 'changes'
        detail = '\n'.join(f'{index}. {line}' for index, line in enumerate(summaries, 1))
        kinds = kinds or [None] * count
        view = {'kind': 'plan',
                'subtitle': 'An assistant asked to make ' + ('this change' if count == 1 else f'these {count} changes, in order') + '.',
                'rows': [{'kind': kind, 'text': line} for kind, line in zip(kinds, summaries)],
                'footnote': 'Things is checked again just before writing. Cancel writes nothing.',
                'action': 'Approve'}
        self._sign(payload, title=f'Make {count} {noun} in Things?', detail=detail,
                   reason=f'approve {count} Things {noun}', view=view)

    def approve_request(self, digest, summary, capability, client=None):
        """One Touch ID approval of one exact MCP request, bound to its hash; never stored."""
        payload = {'v': 1, 'kind': 'mcp_request', 'request_hash': digest,
                   'issued_at': self.clock(), 'nonce': secrets.token_hex(16)}
        who = f'The MCP client “{client}”' if client else 'An MCP client'
        view = {'kind': 'plan', 'subtitle': who + ' asked to make this change.',
                'rows': [{'kind': capability, 'text': summary}],
                'footnote': 'Things is checked again just before writing. Cancel writes nothing.',
                'action': 'Approve'}
        self._sign(payload, title='Make 1 change in Things?', detail=summary,
                   reason='approve 1 Things change', view=view)

    def approve_changes(self, digest, summaries, kinds, client=None):
        """One Touch ID approval of one exact list of MCP changes, bound to its hash; never stored."""
        payload = {'v': 1, 'kind': 'mcp_request', 'request_hash': digest,
                   'issued_at': self.clock(), 'nonce': secrets.token_hex(16)}
        count = len(summaries)
        noun = 'change' if count == 1 else 'changes'
        who = f'The MCP client “{client}”' if client else 'An MCP client'
        view = {'kind': 'plan',
                'subtitle': who + ' asked to make ' + ('this change' if count == 1 else f'these {count} changes, in order') + '.',
                'rows': [{'kind': kind, 'text': line} for kind, line in zip(kinds, summaries)],
                'footnote': 'Things is checked again just before writing. Cancel writes nothing.',
                'action': 'Approve'}
        self._sign(payload, title=f'Make {count} {noun} in Things?',
                   detail='\n'.join(f'{index}. {line}' for index, line in enumerate(summaries, 1)),
                   reason=f'approve {count} Things {noun}', view=view)

    def approve_grant(self, digest, capabilities, minutes, client=None):
        """One Touch ID approval of an in-memory MCP session grant; never stored."""
        capabilities = sorted(set(capabilities))
        payload = {'v': 1, 'kind': 'mcp_grant', 'request_hash': digest,
                   'issued_at': self.clock(), 'nonce': secrets.token_hex(16)}
        who = f'the MCP client “{client}”' if client else 'an MCP client'
        if minutes is None:
            span, title = 'Until it disconnects, ' + who, 'Allow changes to Things for this connection?'
        else:
            until = datetime.fromtimestamp(self.clock() + minutes * 60).strftime('%-H:%M')
            span, title = f'Until {until}, ' + who, f'Allow changes to Things for {_duration(minutes)}?'
        view = session_view(capabilities, span + ' can do these without asking again.')
        self._sign(payload, title=title, detail='\n'.join(CAPABILITY_TEXT[c] for c in capabilities),
                   reason='allow an assistant to change Things', view=view)

    def consume(self, plan_id):
        """Mark single use before any dispatch, so a crash cannot lead to a replay."""
        self._ensure(self.folder / 'consumed')
        (self.folder / 'consumed' / plan_id).touch()
        (self.folder / 'plans' / (plan_id + '.json')).unlink(missing_ok=True)

    def _prune(self):
        now = self.clock()
        for path in (self.folder / 'plans').glob('*.json') if (self.folder / 'plans').is_dir() else ():
            plan = self._read(path)
            if plan is None or now >= plan.get('expires_at', 0):
                path.unlink(missing_ok=True)
        for path in (self.folder / 'consumed').iterdir() if (self.folder / 'consumed').is_dir() else ():
            try:
                if now - path.stat().st_mtime > PLAN_SECONDS * 2:
                    path.unlink(missing_ok=True)
            except OSError:
                pass


def setup(*, run=subprocess.run):
    """Build the helper with the local Swift tools and create the Secure Enclave key once."""
    import platform
    if platform.system() != 'Darwin':
        raise BridgeError('APPROVAL_UNAVAILABLE', 'Touch ID approval requires macOS.')
    HELPER.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    staging = HELPER.with_name('.things3e-approve.' + secrets.token_hex(4))
    try:
        run(['/usr/bin/xcrun', 'swiftc', '-O', str(HELPER_SOURCE), '-o', str(staging)],
            check=True, capture_output=True, timeout=600)
        run(['/usr/bin/codesign', '--force', '--sign', '-', str(staging)], check=True, capture_output=True, timeout=60)
        os.replace(staging, HELPER)
    except (OSError, subprocess.SubprocessError):
        staging.unlink(missing_ok=True)
        raise BridgeError('APPROVAL_UNAVAILABLE', 'Building the Touch ID helper failed. Install the Xcode command line tools.') from None
    try:
        process = run([str(HELPER), 'init'], capture_output=True, timeout=60, check=False)
        body = json.loads(process.stdout or b'{}')
    except (OSError, ValueError, subprocess.SubprocessError):
        body = {}
    if body.get('outcome') not in ('created', 'ready'):
        raise BridgeError('APPROVAL_UNAVAILABLE', 'The Secure Enclave key could not be created ({}).'.format(body.get('code', 'UNKNOWN')))
    fingerprint = hashlib.sha256(base64.b64decode(body['public_key'])).hexdigest()[:16]
    return {'approval': 'ready', 'helper': str(HELPER), 'key': body['outcome'], 'key_fingerprint': fingerprint}


def status(approvals=None):
    approvals = approvals or Approvals()
    try:
        approvals.approver.public_key()
        key = 'ready'
    except BridgeError:
        key = 'missing'
    return {'helper_installed': HELPER.is_file(), 'key': key, **approvals.session_status()}
