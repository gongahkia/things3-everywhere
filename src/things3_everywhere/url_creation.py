"""Supported URL-add construction, bounded callbacks and project creation transport."""
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import os
import subprocess
import re
from secrets import compare_digest, token_hex
from threading import RLock
from time import monotonic
from urllib.parse import parse_qsl, quote, urlencode, urlsplit

from .errors import BridgeError
from .permissions import PermissionRejected
from .safety import WritePolicy
from . import validation as v


CALLBACK_PAGE = (
    b'<!doctype html><meta charset="utf-8"><title>Things callback</title>'
    b'<script>history.replaceState(null,"","/");if(history.length===1)window.close();</script>'
)


@dataclass(frozen=True)
class CallbackAddress:
    port: int | None
    nonce: str = field(repr=False)
    via_app: bool = False

    def __post_init__(self):
        if self.via_app and self.port is not None:
            v.invalid('Application callbacks do not use a port.')
        if not self.via_app and (type(self.port) is not int or not 1024 <= self.port <= 65535):
            v.invalid('Callback port must be an integer from 1024 to 65535.')
        if not isinstance(self.nonce, str) or not re.fullmatch('[a-f0-9]{64}', self.nonce):
            v.invalid('Callback correlation must contain 64 random hex characters.')

    @property
    def authority(self):
        return 'ack' if self.via_app else f'127.0.0.1:{self.port}'

    def path(self, event):
        if event not in ('success', 'error', 'cancel'):
            v.invalid('Unsupported callback event.')
        return f'/things-callback/{self.nonce}/{event}'

    def url(self, event):
        scheme = 'things3everywhere-callback' if self.via_app else 'http'
        return f'{scheme}://{self.authority}{self.path(event)}'


@dataclass(frozen=True)
class PreparedAdd:
    destination_kind: str
    destination_id: str = field(repr=False)
    fields_json: str = field(repr=False)
    callbacks: CallbackAddress = field(repr=False)
    url: str = field(repr=False)
    destination_supplied: bool = True
    heading_id: str | None = field(default=None, repr=False)

    @property
    def fields(self):
        return json.loads(self.fields_json)


def prepare_add(fields, destination, callbacks, heading_id=None):
    """Pure builder. Destination existence and tag eligibility need separate reads."""
    destination_supplied = destination is not None
    destination = v.destination(destination)
    fields = v.creation_fields(fields, destination)
    if destination['kind'] == 'builtin' and not (not destination_supplied and 'when' in fields):
        v.invalid('URL construction requires an explicit project or area ID.')
    if not isinstance(callbacks, CallbackAddress):
        v.invalid('Explicit loopback callbacks are required.')
    if len(fields.get('notes', '')) > 10000:
        raise BridgeError('URL_NOTES_LIMIT', 'URL notes support at most 10000 unencoded Unicode characters.')
    parameters = {'title': fields['title']}
    for name in ('notes', 'deadline', 'when'):
        if name in fields:
            parameters[name] = fields[name]
    if 'tags' in fields:
        parameters['tags'] = ','.join(fields['tags'])
    if destination['kind'] != 'builtin':
        parameters['list-id'] = destination['id']
    if heading_id is not None:
        if destination['kind'] != 'project':
            v.invalid('A heading belongs to a project destination.')
        parameters['heading-id'] = v.task_id(heading_id)
    for event in ('success', 'error', 'cancel'):
        parameters['x-' + event] = callbacks.url(event)
    url = 'things:///add?' + urlencode(parameters, quote_via=quote, safe='')
    return PreparedAdd(destination['kind'], destination['id'], json.dumps(fields), callbacks, url, destination_supplied, heading_id)


@dataclass(frozen=True)
class CallbackResult:
    outcome: str
    event: str
    task_id: str | None = field(default=None, repr=False)
    error_code: int | None = None

    def private(self):
        return {'outcome': self.outcome, 'event': self.event, 'id': self.task_id,
                'error_code': self.error_code, 'retry_safe': False}


def parse_callback(target, address):
    """None means unrelated. A matching malformed callback is terminal but unverified."""
    if not isinstance(target, str) or len(target) > 4096:
        return None
    try:
        parts = urlsplit(target)
        segments = parts.path.split('/')
        if (parts.scheme or parts.netloc or parts.fragment or len(segments) != 4
                or segments[1] != 'things-callback'
                or re.fullmatch('[a-f0-9]{64}', segments[2]) is None
                or not compare_digest(segments[2], address.nonce)
                or segments[3] not in ('success', 'error', 'cancel')):
            return None
        event = segments[3]
        if re.search(r'%(?![0-9A-Fa-f]{2})', parts.query):
            raise ValueError()
        pairs = parse_qsl(parts.query, keep_blank_values=True, strict_parsing=True,
                          encoding='utf-8', errors='strict', max_num_fields=8)
        if len({k for k, _ in pairs}) != len(pairs):
            raise ValueError()
        values = dict(pairs)
        allowed = {'success': {'x-things-id', 'x-things-ids'}, 'error': {'errorCode', 'errorMessage'}, 'cancel': set()}
        if set(values) - allowed[event]:
            raise ValueError()
        if event == 'success':
            try:
                if set(values) == {'x-things-ids'}:
                    # the json link reports a JSON array; exactly one top-level item is created.
                    ids = json.loads(values['x-things-ids'])
                    if type(ids) is not list or len(ids) != 1:
                        raise BridgeError('INVALID_RESPONSE', 'Expected exactly one created ID.')
                    task_id = v.task_id(ids[0])
                elif set(values) == {'x-things-id'}:
                    task_id = v.task_id(values['x-things-id'])
                else:
                    raise BridgeError('INVALID_RESPONSE', 'Expected exactly one ID parameter.')
            except (BridgeError, ValueError):
                return CallbackResult('acknowledged_unverified', 'malformed_success')
            return CallbackResult('acknowledged_unverified', 'success', task_id)
        if event == 'error':
            code = values.get('errorCode', '')
            number = int(code) if re.fullmatch(r'-?[0-9]{1,6}', code) else None
            return CallbackResult('unknown', 'error', error_code=number)
        return CallbackResult('unknown', 'cancel')
    except (ValueError, UnicodeError, TypeError):
        return CallbackResult('unknown', 'malformed_callback')


class AddAttempt:
    """One process-local dispatch attempt. Callbacks never establish verified placement."""
    def __init__(self, prepared, policy=WritePolicy(), *, ttl=60, clock=monotonic):
        if type(ttl) not in (int, float) or not 1 <= ttl <= 120:
            v.invalid('Callback lifetime must be between one and 120 seconds.')
        self._validate_prepared(prepared)
        self.prepared, self.policy, self.clock = prepared, policy, clock
        self.deadline = clock() + ttl
        self.dispatched = False
        self._result = None
        self._lock = RLock()

    def _validate_prepared(self, prepared):
        if not isinstance(prepared, PreparedAdd):
            v.invalid('A prepared add request is required.')
        canonical = prepare_add(prepared.fields, {'kind': prepared.destination_kind, 'id': prepared.destination_id}
                                if prepared.destination_supplied else None, prepared.callbacks, prepared.heading_id)
        if canonical.url != prepared.url:
            v.invalid('Prepared URL differs from the validated add request.')

    def _require_support(self):
        v.require_creation_support(self.prepared.fields, {'kind': self.prepared.destination_kind, 'id': self.prepared.destination_id})

    @property
    def result(self):
        with self._lock:
            if self._result is None and self.clock() >= self.deadline:
                self._result = CallbackResult('unknown' if self.dispatched else 'not_attempted', 'timeout')
            return self._result

    def dispatch_once(self, send, *, execution='preview'):
        creation = ((self.prepared.fields, {'kind': self.prepared.destination_kind, 'id': self.prepared.destination_id})
                    if isinstance(self.prepared, PreparedAdd) else None)
        self.policy.require(execution, creation=creation)
        self._require_support()
        with self._lock:
            if self.dispatched or self.result is not None:
                raise BridgeError('REQUEST_CONSUMED', 'This attempt cannot be dispatched again.')
            self.dispatched = True
        try:
            send(self.prepared.url)
        except PermissionRejected:
            with self._lock:
                self.dispatched = False
                self._result = CallbackResult('not_attempted', 'permission_denied')
            raise
        except Exception:
            with self._lock:
                if self._result is None:
                    self._result = CallbackResult('unknown', 'dispatch_uncertain')
        return self.result

    def receive(self, target, host):
        with self._lock:
            if host != self.prepared.callbacks.authority:
                return 404
            if self.result is not None:
                return 410 if self._result.event == 'timeout' else 409
            if not self.dispatched:
                return 409
            parsed = parse_callback(target, self.prepared.callbacks)
            if parsed is None:
                return 404
            self._result = parsed
            return 400 if parsed.event.startswith('malformed') else 200

    def close(self):
        with self._lock:
            if self.result is None:
                self._result = CallbackResult('unknown' if self.dispatched else 'not_attempted', 'closed')


class _RequestReader:
    """Cap the entire header read, including slow byte streams, at the operation deadline."""
    def __init__(self, stream, connection, clock, deadline, maximum=8192):
        self.stream, self.connection = stream, connection
        self.clock, self.deadline, self.remaining = clock, deadline, maximum

    def readline(self, limit=-1):
        line = bytearray()
        while limit < 0 or len(line) < limit:
            remaining_time = self.deadline - self.clock()
            if remaining_time <= 0:
                raise TimeoutError()
            if self.remaining <= 0:
                raise ConnectionError()
            self.connection.settimeout(min(0.5, remaining_time))
            value = self.stream.read(1)
            if not value:
                break
            self.remaining -= 1
            line.extend(value)
            if value == b'\n':
                break
        return bytes(line)

    def close(self):
        self.stream.close()


class LoopbackCallbacks:
    """One synchronous receiver; port zero reserves a free port before URL construction."""
    def __init__(self, attempt=None, *, server_factory=None, clock=monotonic, ttl=60):
        if type(ttl) not in (int, float) or not 1 <= ttl <= 120:
            v.invalid('Callback lifetime must be between one and 120 seconds.')
        self.attempt = attempt
        self.server_factory = server_factory or _CallbackServer
        self.clock = attempt.clock if attempt is not None else clock
        self.deadline = attempt.deadline if attempt is not None else self.clock() + ttl
        self.server = None

    @property
    def port(self):
        if self.server is None:
            raise BridgeError('CALLBACK_UNAVAILABLE', 'The receiver is not bound.')
        return self.server.server_address[1]

    def address(self, nonce):
        return CallbackAddress(self.port, nonce)

    def attach(self, attempt):
        if self.attempt is not None or attempt.prepared.callbacks.port != self.port:
            raise BridgeError('CALLBACK_UNAVAILABLE', 'Callback address does not match the reserved receiver.')
        attempt.deadline = min(attempt.deadline, self.deadline)
        self.attempt = attempt

    def __enter__(self):
        receiver = self

        class Handler(BaseHTTPRequestHandler):
            def setup(self):
                super().setup()
                self.rfile = _RequestReader(self.rfile, self.connection, receiver.clock, receiver.deadline)

            def log_message(self, *args):
                pass

            def do_GET(self):
                self.close_connection = True
                host_values = self.headers.get_all('Host', [])
                host = host_values[0] if len(host_values) == 1 else None
                lengths = self.headers.get_all('Content-Length', [])
                if (self.client_address[0] != '127.0.0.1' or 'Transfer-Encoding' in self.headers
                        or (lengths and lengths != ['0'])):
                    status = 404
                elif receiver.attempt is None:
                    status = 409
                else:
                    status = receiver.attempt.receive(self.path, host)
                # The acknowledgment is already consumed. The static page can
                # close a fresh browser tab without participating in dispatch.
                body = CALLBACK_PAGE if status == 200 else b''
                self.send_response(status)
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Referrer-Policy', 'no-referrer')
                self.send_header('Connection', 'close')
                self.send_header('Content-Length', str(len(body)))
                if body:
                    self.send_header('Content-Type', 'text/html; charset=utf-8')
                    self.send_header('Content-Security-Policy',
                                     "default-src 'none'; script-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
                self.end_headers()
                if body:
                    self.wfile.write(body)

        port = self.attempt.prepared.callbacks.port if self.attempt is not None else 0
        self.server = self.server_factory(('127.0.0.1', port), Handler)
        return self

    def close(self):
        try:
            if self.server is not None:
                self.server.server_close()
        finally:
            self.server = None
            if self.attempt is not None:
                self.attempt.close()

    def wait(self):
        if self.server is None or self.attempt is None:
            raise BridgeError('CALLBACK_UNAVAILABLE', 'The active callback receiver is not ready.')
        try:
            while self.attempt.result is None:
                self.server.timeout = min(0.5, max(0, self.attempt.deadline - self.clock()))
                self.server.handle_request()
            return self.attempt.result
        finally:
            self.close()

    def __exit__(self, *args):
        self.close()


class _CallbackServer(HTTPServer):
    allow_reuse_address = False
    request_queue_size = 2

    def get_request(self):
        connection, peer = super().get_request()
        connection.settimeout(0.5)
        return connection, peer

    def handle_error(self, request, client_address):
        # no traceback, request URL, callback ID or content in logs.
        pass


class ProjectURLTransport:
    """One project or title-only direct-area dispatch; the shared service owns task read-back."""
    def __init__(self, policy=WritePolicy(), *, validate_destination=None, run=subprocess.run,
                 receiver_factory=None, clock=monotonic, nonce_factory=None):
        self.policy, self.validate_destination = policy, validate_destination
        self.run, self.receiver_factory, self.clock = run, receiver_factory, clock
        self.nonce_factory = nonce_factory or (lambda: token_hex(32))

    def _receiver(self):
        if self.receiver_factory is not None:
            return self.receiver_factory(clock=self.clock, ttl=60)
        bundle = os.environ.get('THINGS_CALLBACK_APP')
        if bundle:
            from .app_callbacks import AppCallbacks
            return AppCallbacks(bundle, clock=self.clock, ttl=60)
        return LoopbackCallbacks(clock=self.clock, ttl=60)

    def _validate(self, destination, fields):
        if self.validate_destination is None:
            raise BridgeError('DESTINATION_UNAVAILABLE', 'A supported destination eligibility read is required.')
        resolved = self.validate_destination(destination, fields)
        if (type(resolved) is not dict or resolved.get('kind') != destination['kind']
                or resolved.get('id') != destination['id']
                or (destination['kind'] == 'project' and resolved.get('status') != 'open')):
            raise BridgeError('DESTINATION_INELIGIBLE',
                              'The exact project is not verified eligible.' if destination['kind'] == 'project'
                              else 'The exact area is not verified eligible.')

    def _send(self, prepared, execution, *, deadline):
        destination = {'kind': prepared.destination_kind, 'id': prepared.destination_id}
        self.policy.require(execution, creation=(prepared.fields, destination))
        if v.require_creation_support(prepared.fields, destination) != 'things_url':
            raise BridgeError('UNSUPPORTED_CREATION_COMBINATION', 'This transport only creates project or direct-area tasks.')
        canonical = prepare_add(prepared.fields, destination, prepared.callbacks, prepared.heading_id)
        if canonical.url != prepared.url:
            v.invalid('Prepared URL differs from the validated request.')
        remaining = deadline - self.clock()
        if remaining <= 0:
            raise BridgeError('WRITE_UNCERTAIN', 'The callback deadline expired before URL dispatch.', outcome='unknown')
        self.policy.creation_dispatch(prepared.fields, destination)
        process = self.run(['/usr/bin/osascript', str(Path(__file__).with_name('open_add_url.applescript'))],
                           input=json.dumps({'url': prepared.url, 'execution': execution}).encode(),
                           capture_output=True, timeout=min(20, remaining), check=False,
                           env={**os.environ, 'THINGS_ALLOW_WRITES': 'true'})
        if process.returncode or process.stdout.strip() != b'dispatched':
            raise BridgeError('WRITE_UNCERTAIN', 'URL dispatch was not confirmed.', outcome='unknown')

    def create_task(self, fields, destination, *, execution='preview', heading_id=None):
        destination = v.destination(destination)
        fields = v.creation_fields(fields, destination)
        self.policy.require(execution, creation=(fields, destination))
        if v.require_creation_support(fields, destination) != 'things_url':
            raise BridgeError('UNSUPPORTED_CREATION_COMBINATION', 'This transport requires a project or area destination.')
        attempt = None
        try:
            self._validate(destination, fields)
            with self._receiver() as receiver:
                address = receiver.address(self.nonce_factory())
                prepared = prepare_add(fields, destination, address, heading_id)
                attempt = AddAttempt(prepared, self.policy, ttl=60, clock=self.clock)
                receiver.attach(attempt)
                self._validate(destination, fields)
                attempt.dispatch_once(lambda url: self._send(prepared, execution, deadline=attempt.deadline), execution=execution)
                result = receiver.wait()
        except BaseException as error:
            known = attempt.result if attempt is not None else None
            if known is not None and known.task_id is not None:
                raise BridgeError('WRITE_UNVERIFIED', 'Creation was acknowledged; recovery inspection is required.',
                                  outcome='accepted_unverified', affected_id=known.task_id,
                                  creation_acknowledged=True, verification_stage='url_callback',
                                  verification_code='CALLBACK_INTERRUPTED') from None
            if attempt is not None and attempt.dispatched:
                raise BridgeError('WRITE_UNCERTAIN', 'The URL creation outcome is unknown. Do not retry automatically.',
                                  outcome='unknown', verification_stage='url_callback',
                                  verification_code='CALLBACK_INTERRUPTED') from None
            if isinstance(error, BridgeError):
                raise
            raise BridgeError('CALLBACK_UNAVAILABLE', 'Callback startup or pre-dispatch validation failed.') from None
        if result.event == 'success' and result.task_id is not None:
            return v.task_id(result.task_id)
        if result.outcome == 'acknowledged_unverified':
            raise BridgeError('WRITE_UNVERIFIED', 'Success callback did not contain exactly one valid task ID.',
                              outcome='accepted_unverified', creation_acknowledged=True,
                              verification_stage='url_callback', verification_code='CALLBACK_ID_INVALID')
        code = {'timeout': 'CALLBACK_TIMEOUT', 'error': 'CALLBACK_ERROR', 'cancel': 'CALLBACK_CANCELED',
                'dispatch_uncertain': 'DISPATCH_UNCERTAIN', 'closed': 'CALLBACK_CLOSED'}.get(result.event, 'CALLBACK_MALFORMED')
        raise BridgeError('WRITE_UNCERTAIN', 'URL creation is unconfirmed. Inspect Things before any deliberate retry.',
                          outcome='unknown', verification_stage='url_callback', verification_code=code)
