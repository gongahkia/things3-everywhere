"""Loopback-only HTTPS boundary for the authenticated synthetic transport tranche."""

from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import socket
import sqlite3
import ssl
from threading import BoundedSemaphore, Timer
from time import monotonic, time
from urllib.parse import parse_qs, urlsplit

from .command_intent import CommandContext, CommandIntent, LocalVerification, NativeRecord, Preflight, timestamp
from .command_journal import JournalError
from .errors import BridgeError
from .ingestion import IngestionError
from .observation import KINDS, NativeRef, ObservationSource
from .replica_sync import ReplicaSync
from .sqlite_budget import sqlite_deadline


HOST = "127.0.0.1"
MAX_REQUEST = 256 * 1024
MAX_RESPONSE = 512 * 1024
MAX_REPLICA_ENTITIES = 128
IO_DEADLINE = 8
CLAIM_LEASE = 30
_ID = re.compile(r"[0-9a-f]{32}")
_AGENT_ROUTES = {"/v1/agent/claim", "/v1/agent/reserve", "/v1/agent/ack", "/v1/agent/verify",
                 "/v1/agent/reconcile", "/v1/agent/visibility/start", "/v1/agent/visibility"}


class HTTPProblem(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status = status
        self.code = code


def _object(value, required=(), optional=()):
    if type(value) is not dict or not set(required) <= value.keys() or value.keys() - set(required) - set(optional):
        raise HTTPProblem(400, "INVALID_PAYLOAD")
    return value


def _unique_object(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise HTTPProblem(400, "DUPLICATE_JSON_KEY")
    return value


def _invalid_constant(_):
    raise HTTPProblem(400, "INVALID_JSON")


def _ref(value):
    if value is None:
        return None
    return NativeRef(**_object(value, ("kind", "native_id")))


def _record(value):
    raw = _object(value, ("ref", "parent", "fields"), ("recurrence",))
    recurrence = raw.get("recurrence", "unknown")
    if raw["ref"] is None or type(raw["fields"]) is not dict or recurrence not in ("none", "unknown", "repeating"):
        raise HTTPProblem(400, "INVALID_NATIVE_RECORD")
    return NativeRecord(_ref(raw["ref"]), _ref(raw["parent"]), raw["fields"], recurrence)


def _status(record):
    return {**asdict(record), "execution_outcome": record.execution_outcome,
            "verification_status": record.verification_status, "retry_eligibility": record.retry_eligibility}


def _page_options(query):
    try:
        values = parse_qs(query, strict_parsing=True, max_num_fields=3, keep_blank_values=True)
    except ValueError:
        raise HTTPProblem(400, "INVALID_PAGE_OPTIONS") from None
    if set(values) - {"limit", "kind", "cursor"} or any(len(parts) != 1 for parts in values.values()):
        raise HTTPProblem(400, "INVALID_PAGE_OPTIONS")
    limit = values.get("limit", ["32"])[0]
    kind = values.get("kind", [None])[0]
    cursor = values.get("cursor", [None])[0]
    if not re.fullmatch(r"[1-9][0-9]{0,2}", limit) or int(limit) > MAX_REPLICA_ENTITIES or (
        kind is not None and kind not in KINDS
    ):
        raise HTTPProblem(400, "INVALID_PAGE_OPTIONS")
    if cursor is not None and not re.fullmatch(r"[A-Za-z0-9_-]{1,1024}", cursor):
        raise HTTPProblem(400, "INVALID_CURSOR")
    return {"limit": int(limit), "kind": kind, "cursor": cursor}


def _sync_id(reference):
    if not isinstance(reference, str) or not _ID.fullmatch(reference):
        raise HTTPProblem(400, "INVALID_SYNC_REFERENCE")
    return reference


class Routes:
    def __init__(self, credentials, ingestion, journal, *, clock=lambda: int(time())):
        self.credentials = credentials
        self.ingestion = ingestion
        self.journal = journal
        self.clock = clock
        self.sync = ReplicaSync(ingestion, journal, clock=clock)

    def authorize(self, method, path, headers):
        if (method, path) == ("GET", "/v1/health"):
            return None
        principal = self.credentials.authenticate(headers, now=timestamp(self.clock()))
        if principal is None:
            raise HTTPProblem(401, "AUTHENTICATION_REQUIRED")
        if method == "GET" and (path == "/v1/replica" or path.startswith("/v1/commands/")):
            allowed = ("client",)
        elif method == "POST" and path == "/v1/commands":
            allowed = ("client",)
        elif method == "POST" and path == "/v1/observations":
            allowed = ("agent", "observer")
        elif method == "POST" and path in _AGENT_ROUTES:
            allowed = ("agent",)
        else:
            raise HTTPProblem(404, "ROUTE_UNKNOWN")
        if principal.role not in allowed:
            raise HTTPProblem(403, "ROLE_FORBIDDEN")
        return principal

    def dispatch(self, method, path, principal, body, *, credential_expires_at=None, query=""):
        if query and path != "/v1/replica":
            raise HTTPProblem(400, "UNEXPECTED_QUERY")
        if path == "/v1/health":
            return 200, {"status": "ok"}
        if path == "/v1/observations":
            body = _object(body, ("version", "generation", "scope", "entities"),
                           ("library_id", "source_id", "epoch", "producer_kind", "observed_at", "schema", "sync_ref"))
            reference = None
            if "sync_ref" in body:
                if principal.role != "agent":
                    raise HTTPProblem(403, "ROLE_FORBIDDEN")
                body = dict(body)
                reference = _sync_id(body.pop("sync_ref"))
            binding = {"library_id": principal.library_id, "source_id": principal.source_id,
                       "epoch": principal.epoch, "producer_kind": principal.producer_kind}
            if any(key in body and body[key] != value for key, value in binding.items()):
                raise HTTPProblem(403, "OBSERVATION_BINDING_MISMATCH")
            receipt, replay = self.ingestion.ingest_delivery({**body, **binding}, library_id=principal.library_id,
                                                             received_at=timestamp(self.clock()),
                                                             sync_ref=reference, executor=principal.subject,
                                                             require_active_epoch=principal.role == "observer")
            return (200 if replay else 201), {"receipt": {**asdict(receipt), "outcome": receipt.outcome}, "replayed": replay}
        if path in _AGENT_ROUTES:
            return self._agent(path, principal, body, credential_expires_at)
        context = CommandContext(principal.library_id, principal.subject)
        if path == "/v1/replica":
            return 200, self.sync.page(context, **_page_options(query))
        if method == "GET":
            command_id = path.removeprefix("/v1/commands/")
            if not _ID.fullmatch(command_id):
                raise HTTPProblem(404, "COMMAND_UNKNOWN")
            return 200, _status(self.journal.get(context, command_id))
        request = _object(body, ("request_key", "intent", "expires_at"))
        raw = _object(request["intent"], ("operation", "target", "parent", "changes", "baseline"))
        if type(raw["operation"]) is not str or raw["operation"] not in principal.operations:
            raise HTTPProblem(403, "OPERATION_FORBIDDEN")
        intent = CommandIntent(raw["operation"], raw["changes"], _ref(raw["target"]), _ref(raw["parent"]), raw["baseline"])
        receipt, replay = self.journal.submit_delivery(context, request["request_key"], intent,
                                                       grant_id=principal.grant_id, expires_at=request["expires_at"])
        return (200 if replay else 201), {"receipt": asdict(receipt), "replayed": replay}

    def _agent(self, path, principal, body, credential_expires_at):
        library, executor = principal.library_id, principal.subject
        source = ObservationSource(library, principal.source_id, principal.epoch)
        if path == "/v1/agent/reconcile":
            _object(body)
            recovery = self.journal.recover_expired(library, executor)
            if recovery is not None and recovery.state == "uncertain":
                return 200, {"claim": None, "recovery": {"state": "uncertain", "command_id": recovery.receipt.command_id}}
            return 200, self.sync.begin(source, executor)
        if path == "/v1/agent/visibility":
            raw = _object(body, ("reference",))
            record = self.sync.visibility(source, executor, _sync_id(raw["reference"]))
            return 200, {"state": record.state, "visibility": record.visibility}
        if path == "/v1/agent/claim":
            raw = _object(body, ("reference",))
            claim = self.sync.claim(source, executor, _sync_id(raw["reference"]), lease=CLAIM_LEASE)
            if claim is None:
                return 200, {"claim": None}
            command = self.journal.claimed_command(claim)
            return 200, {"claim": {"command_id": claim.command_id, "token": claim.token}, "intent": command.intent}

        extra = {"reserve": ("preflight", "reference"), "ack": ("affected", "receipt_id"),
                 "verify": ("record", "evidence_id"), "start": ()}
        operation = path.rsplit("/", 1)[1]
        raw = _object(body, ("command_id", "token", *extra[operation]))
        if not isinstance(raw["command_id"], str) or not _ID.fullmatch(raw["command_id"]):
            raise HTTPProblem(400, "INVALID_COMMAND_ID")
        claim = self.journal.attempt(library, executor, raw["command_id"], raw["token"])
        if operation == "start":
            return 200, self.sync.begin(source, executor, claim=claim)
        if operation == "reserve":
            preflight = _object(raw["preflight"], (), ("target", "destination", "destination_eligible"))
            target = preflight.get("target")
            proof = Preflight(claim.token, timestamp(self.clock()), _record(target) if target is not None else None,
                              _ref(preflight.get("destination")), preflight.get("destination_eligible", False))
            result = self.sync.reserve(source, executor, _sync_id(raw["reference"]), claim, proof, credential_expires_at)
            return 200, {"state": result.state, "reason": result.reason, "dispatch_authorized": result.state == "reserved"}
        if operation == "ack":
            result = self.journal.acknowledge(claim, _ref(raw["affected"]), receipt_id=raw["receipt_id"])
        else:
            result = self.journal.verify_local(claim, LocalVerification(raw["evidence_id"], None, _record(raw["record"])))
        return 200, {"state": result.state, "verification_status": result.verification_status}


def _domain_problem(error):
    code = error.code
    if isinstance(error, BridgeError):
        return HTTPProblem(400, "VALIDATION_FAILED")
    if code == "CREDENTIAL_EXPIRED":
        return HTTPProblem(401, "AUTHENTICATION_REQUIRED")
    if code in ("UNKNOWN_LIBRARY", "COMMAND_UNKNOWN"):
        return HTTPProblem(404, code)
    if code in ("EXECUTOR_NOT_ENROLLED", "GRANT_UNAVAILABLE", "UNKNOWN_EPOCH"):
        return HTTPProblem(403, code)
    if code in ("INVALID_COMMAND_ID", "GENERATION_OUT_OF_RANGE", "COMMAND_EXPIRED", "INVALID_CURSOR"):
        return HTTPProblem(400, code)
    if code == "SNAPSHOT_TOO_LARGE":
        return HTTPProblem(413, code)
    return HTTPProblem(409, code)


class LoopbackHandler(BaseHTTPRequestHandler):
    body_consumed = False

    def log_message(self, *_args):
        pass

    def send_error(self, code, *_args, **_kwargs):
        self._reply(code, {"error": "INVALID_HTTP_REQUEST"})

    def _reply(self, status, payload):
        data = bytearray()
        for chunk in json.JSONEncoder(ensure_ascii=True, allow_nan=False).iterencode(payload):
            encoded = chunk.encode("ascii")
            if len(data) + len(encoded) > MAX_RESPONSE:
                status, data = 413, b'{"error":"RESPONSE_TOO_LARGE"}'
                break
            data.extend(encoded)
        self.send_response(status)
        if status == 401:
            self.send_header("WWW-Authenticate", "Bearer")
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _length(self):
        lengths = self.headers.get_all("Content-Length", [])
        if self.headers.get_all("Transfer-Encoding") or self.headers.get_all("Expect"):
            raise HTTPProblem(400, "UNSUPPORTED_HTTP_FRAMING")
        if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,10}", lengths[0]):
            raise HTTPProblem(400, "INVALID_CONTENT_LENGTH")
        return int(lengths[0])

    def _body(self):
        length = self._length()
        if length > MAX_REQUEST:
            raise HTTPProblem(413, "REQUEST_TOO_LARGE")
        if self.headers.get_content_type() != "application/json" or not self.headers.get("Content-Type"):
            raise HTTPProblem(415, "JSON_REQUIRED")
        data = self.rfile.read(length)
        self.body_consumed = True
        if len(data) != length:
            raise HTTPProblem(400, "INCOMPLETE_BODY")
        try:
            return json.loads(data.decode("utf-8"), object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
        except (ValueError, RecursionError):
            raise HTTPProblem(400, "INVALID_JSON") from None

    def _request(self):
        routes = self.server.routes
        try:
            if not self.path.startswith("/") or self.path.startswith("//"):
                raise HTTPProblem(400, "INVALID_REQUEST_TARGET")
            url = urlsplit(self.path)
            if url.fragment:
                raise HTTPProblem(400, "INVALID_REQUEST_TARGET")
            headers = self.headers.get_all("Authorization", [])
            principal = routes.authorize(self.command, url.path, headers)
            body = self._body() if self.command == "POST" else None
            if principal is None:
                status, result = routes.dispatch(self.command, url.path, None, body, query=url.query)
            else:
                with routes.credentials.session(headers, now=timestamp(routes.clock())) as (current, expires_at):
                    if current is None:
                        raise HTTPProblem(401, "AUTHENTICATION_REQUIRED")
                    status, result = routes.dispatch(self.command, url.path, current, body, query=url.query,
                                                     credential_expires_at=expires_at)
        except HTTPProblem as error:
            status, result = error.status, {"error": error.code}
        except (BridgeError, JournalError, IngestionError) as error:
            problem = _domain_problem(error)
            status, result = problem.status, {"error": problem.code}
        except sqlite3.OperationalError:
            status, result = 503, {"error": "STORE_UNAVAILABLE"}
        except (OSError, TimeoutError):
            return
        if self.server.drop_reply is None or not self.server.drop_reply(self.path, status):
            self._reply(status, result)
            if status >= 400 and self.command == "POST" and not self.body_consumed:
                # Keep a bounded rejected body from resetting the TLS response on close.
                try:
                    length = self._length()
                    if length <= MAX_REQUEST:
                        self.rfile.read(length)
                except (HTTPProblem, OSError):
                    pass

    do_GET = do_POST = _request


class LoopbackService(ThreadingHTTPServer):
    """One request per connection, with bounded TLS workers and a wire deadline."""

    request_queue_size = 16

    def __init__(self, routes, *, certfile, keyfile, port=0, drop_reply=None):
        self.routes, self.drop_reply = routes, drop_reply
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.minimum_version = ssl.TLSVersion.TLSv1_2
        self.context.load_cert_chain(certfile, keyfile)
        self.workers = BoundedSemaphore(8)
        super().__init__((HOST, port), LoopbackHandler)

    def process_request(self, request, client_address):
        if not self.workers.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.workers.release()
            raise

    def process_request_thread(self, request, client_address):
        def interrupt(connection):
            try:
                connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        try:
            with self.context.wrap_socket(request, server_side=True, do_handshake_on_connect=False) as connection:
                connection.settimeout(IO_DEADLINE)
                timer = Timer(IO_DEADLINE, interrupt, (connection,))
                timer.daemon = True
                timer.start()
                try:
                    with sqlite_deadline(monotonic() + IO_DEADLINE):
                        connection.do_handshake()
                        self.finish_request(connection, client_address)
                finally:
                    timer.cancel()
        except OSError:
            pass
        finally:
            request.close()
            self.workers.release()

    def handle_error(self, *_args):
        pass
