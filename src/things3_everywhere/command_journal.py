"""File-backed coordination for synthetic mutations. No native side-effect sink."""

from contextlib import closing, contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
from os import fspath
import sqlite3
from time import time
from uuid import uuid4

from .command_intent import (
    CommandContext, CommandIntent, LocalVerification, Preflight, ReplicaWitness,
    identifier, preflight_blocker, ref_payload, timestamp,
)
from .observation import NativeRef
from .sqlite_budget import check_budget, connect


_APPLICATION_ID = 0x54334D4A
_SCHEMA_VERSION = 2
_ACTIVE = ("claimed", "reserved", "dispatched", "acknowledged", "uncertain")

_SCHEMA = """
CREATE TABLE executors (
    library_id TEXT PRIMARY KEY NOT NULL,
    executor_id TEXT NOT NULL
);
CREATE TABLE grants (
    library_id TEXT NOT NULL,
    principal_id TEXT NOT NULL,
    grant_id TEXT NOT NULL,
    expires_at INTEGER NOT NULL,
    revoked INTEGER NOT NULL DEFAULT 0 CHECK (revoked IN (0,1)),
    PRIMARY KEY (library_id, principal_id, grant_id)
);
CREATE TABLE commands (
    id TEXT PRIMARY KEY NOT NULL,
    library_id TEXT NOT NULL,
    principal_id TEXT NOT NULL,
    request_key TEXT NOT NULL,
    grant_id TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    intent TEXT NOT NULL,
    submitted_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    state TEXT NOT NULL DEFAULT 'queued' CHECK (state IN (
        'queued','claimed','reserved','dispatched','acknowledged','verified','replica_visible',
        'rejected','expired','conflicted','already_satisfied','uncertain'
    )),
    reason TEXT,
    claim_token TEXT UNIQUE,
    claimed_at INTEGER,
    claim_until INTEGER,
    reserved_at INTEGER,
    dispatched_at INTEGER,
    preflight_at INTEGER,
    acknowledgment TEXT,
    verification TEXT,
    visibility TEXT,
    UNIQUE (library_id, principal_id, request_key),
    FOREIGN KEY (library_id, principal_id, grant_id) REFERENCES grants
);
CREATE UNIQUE INDEX one_active_command ON commands (library_id)
    WHERE state IN ('claimed','reserved','dispatched','acknowledged','uncertain');
CREATE INDEX queue_by_library ON commands (library_id, state, submitted_at);
"""


class JournalError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class QueueReceipt:
    command_id: str
    fingerprint: str
    submitted_at: int
    expires_at: int


@dataclass(frozen=True)
class CommandRecord:
    receipt: QueueReceipt
    context: CommandContext
    grant_id: str
    intent: dict
    state: str
    reason: str | None
    reserved_at: int | None
    dispatched_at: int | None
    acknowledgment: dict | None
    verification: dict | None
    visibility: dict | None

    @property
    def execution_outcome(self):
        if self.acknowledgment is not None:
            return "acknowledged"
        if self.dispatched_at is not None:
            return "dispatch_observed"
        if self.reserved_at is not None:
            return "possibly_dispatched"
        return "already_satisfied" if self.state == "already_satisfied" else "undispatched"

    @property
    def verification_status(self):
        if self.visibility is not None:
            return "replica_visible"
        return "locally_verified" if self.verification is not None else "unverified"

    @property
    def retry_eligibility(self):
        if self.state in ("queued", "claimed"):
            return "requires_current_preflight"
        return "reconcile_only" if self.state in _ACTIVE else "closed"


@dataclass(frozen=True)
class Claim:
    command_id: str
    library_id: str
    executor_id: str
    token: str
    claimed_at: int
    claim_until: int


def _json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def _receipt(row):
    return QueueReceipt(row["id"], row["fingerprint"], row["submitted_at"], row["expires_at"])


def _record(row):
    proof = [json.loads(row[name]) if row[name] is not None else None
             for name in ("acknowledgment", "verification", "visibility")]
    return CommandRecord(_receipt(row), CommandContext(row["library_id"], row["principal_id"]), row["grant_id"],
                         json.loads(row["intent"]), row["state"], row["reason"],
                         row["reserved_at"], row["dispatched_at"], *proof)


def _lookup(db, command_id):
    row = db.execute("SELECT * FROM commands WHERE id=?", (command_id,)).fetchone()
    if row is None:
        raise JournalError("COMMAND_UNKNOWN")
    return row


def _executor(db, library_id, executor_id):
    row = db.execute("SELECT executor_id FROM executors WHERE library_id=?", (library_id,)).fetchone()
    if row is None or row["executor_id"] != executor_id:
        raise JournalError("EXECUTOR_NOT_ENROLLED")


def _owned(db, claim):
    _executor(db, claim.library_id, claim.executor_id)
    row = _lookup(db, claim.command_id)
    if row["library_id"] != claim.library_id or row["claim_token"] != claim.token:
        raise JournalError("STALE_CLAIM")
    return row


def _grant_blocker(db, context, grant_id, now):
    grant = db.execute("SELECT revoked, expires_at FROM grants WHERE library_id=? AND principal_id=? AND grant_id=?",
                       (context.library_id, context.principal_id, grant_id)).fetchone()
    if grant is None or grant["revoked"]:
        return "rejected", "authorization_unavailable"
    if grant["expires_at"] <= now:
        return "expired", "authorization_expired"
    return None


def _require_state(row, *allowed):
    if row["state"] not in allowed:
        raise JournalError("INVALID_TRANSITION")


def _set_state(db, row, state, reason=None):
    db.execute("UPDATE commands SET state=?, reason=? WHERE id=?", (state, reason, row["id"]))


def _record_matches(record, target, intent):
    return (ref_payload(record.ref) == target and ref_payload(record.parent) == intent["parent"]
            and record.matches(intent["changes"]))


class CommandJournal:
    """Trusted synthetic callers only. Each call uses an independent SQLite connection."""

    def __init__(self, path, *, clock=lambda: int(time())):
        self.path = fspath(path)
        self.clock = clock
        if self.path in ("", ":memory:", b"", b":memory:"):
            raise JournalError("FILE_STORE_REQUIRED")
        with self._transaction() as db:
            app = db.execute("PRAGMA application_id").fetchone()[0]
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if (app, version) == (_APPLICATION_ID, _SCHEMA_VERSION):
                return
            existing_v1 = app == _APPLICATION_ID and version == 1
            if not existing_v1 and (app or version or db.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone()):
                raise JournalError("UNSUPPORTED_STORE")
            if existing_v1:
                db.execute("ALTER TABLE commands ADD COLUMN preflight_at INTEGER")
            else:
                for statement in _SCHEMA.strip().rstrip(";").split(";"):
                    db.execute(statement)
            db.execute(f"PRAGMA application_id = {_APPLICATION_ID}")
            db.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")

    @contextmanager
    def _transaction(self, *, write=True):
        with closing(connect(self.path, isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                yield db
                check_budget()
                db.commit()
            except BaseException:
                db.rollback()
                raise

    def enroll_executor(self, library_id, executor_id):
        identifier(library_id, "library_id")
        identifier(executor_id, "executor_id")
        with self._transaction() as db:
            db.execute("INSERT OR IGNORE INTO executors VALUES (?,?)", (library_id, executor_id))
            _executor(db, library_id, executor_id)

    def register_grant(self, context: CommandContext, grant_id, expires_at):
        identifier(grant_id, "grant_id")
        timestamp(expires_at)
        with self._transaction() as db:
            key = context.library_id, context.principal_id, grant_id
            db.execute("INSERT OR IGNORE INTO grants (library_id, principal_id, grant_id, expires_at) VALUES (?,?,?,?)",
                       (*key, expires_at))
            row = db.execute("SELECT expires_at FROM grants WHERE library_id=? AND principal_id=? AND grant_id=?",
                             key).fetchone()
            if row["expires_at"] != expires_at:
                raise JournalError("GRANT_CONFLICT")

    def revoke_grant(self, context: CommandContext, grant_id):
        with self._transaction() as db:
            db.execute("UPDATE grants SET revoked=1 WHERE library_id=? AND principal_id=? AND grant_id=?",
                       (context.library_id, context.principal_id, grant_id))

    def submit(self, context: CommandContext, request_key, intent: CommandIntent, *, grant_id,
               expires_at) -> QueueReceipt:
        receipt, _ = self.submit_delivery(context, request_key, intent, grant_id=grant_id, expires_at=expires_at)
        return receipt

    def submit_delivery(self, context: CommandContext, request_key, intent: CommandIntent, *, grant_id,
                        expires_at) -> tuple[QueueReceipt, bool]:
        """Return the durable receipt and whether this delivery was an exact replay."""
        identifier(request_key, "request_key")
        identifier(grant_id, "grant_id")
        timestamp(expires_at)
        canonical = _json(intent.to_payload())
        fingerprint = sha256(_json({"intent": json.loads(canonical), "grant_id": grant_id,
                                    "expires_at": expires_at}).encode("ascii")).hexdigest()
        key = context.library_id, context.principal_id, request_key
        with self._transaction() as db:
            row = db.execute("SELECT * FROM commands WHERE library_id=? AND principal_id=? AND request_key=?",
                             key).fetchone()
            if row is not None:
                if (row["fingerprint"], row["intent"], row["grant_id"], row["expires_at"]) != (
                    fingerprint, canonical, grant_id, expires_at
                ):
                    raise JournalError("IDEMPOTENCY_CONFLICT")
                return _receipt(row), True
            now = timestamp(self.clock())
            if expires_at <= now:
                raise JournalError("COMMAND_EXPIRED")
            if _grant_blocker(db, context, grant_id, now):
                raise JournalError("GRANT_UNAVAILABLE")
            command_id = uuid4().hex
            db.execute("""
                INSERT INTO commands
                (id, library_id, principal_id, request_key, grant_id, fingerprint, intent, submitted_at, expires_at)
                VALUES (?,?,?,?,?,?,?,?,?)
            """, (command_id, *key, grant_id, fingerprint, canonical, now, expires_at))
            return QueueReceipt(command_id, fingerprint, now, expires_at), False

    def get(self, context: CommandContext, command_id) -> CommandRecord:
        with self._transaction(write=False) as db:
            row = _lookup(db, command_id)
            if (row["library_id"], row["principal_id"]) != (context.library_id, context.principal_id):
                raise JournalError("COMMAND_UNKNOWN")
            return _record(row)

    def claim(self, library_id, executor_id, *, lease_seconds) -> Claim | None:
        timestamp(lease_seconds)
        if not lease_seconds:
            raise JournalError("INVALID_LEASE")
        with self._transaction() as db:
            _executor(db, library_id, executor_id)
            if db.execute("""SELECT 1 FROM commands WHERE library_id=?
                AND state IN ('claimed','reserved','dispatched','acknowledged','uncertain')""",
                          (library_id,)).fetchone():
                return None
            queued = db.execute("""SELECT id FROM commands WHERE library_id=? AND state='queued'
                ORDER BY submitted_at, rowid LIMIT 1""", (library_id,)).fetchone()
            if queued is None:
                return None
            now = timestamp(self.clock())
            deadline = timestamp(now + lease_seconds)
            claim = Claim(queued["id"], library_id, executor_id, uuid4().hex, now, deadline)
            db.execute("""UPDATE commands SET state='claimed', claim_token=?, claimed_at=?, claim_until=?
                          WHERE id=?""", (claim.token, now, deadline, claim.command_id))
            return claim

    def claimed_command(self, claim: Claim) -> CommandRecord:
        with self._transaction(write=False) as db:
            row = _owned(db, claim)
            _require_state(row, "claimed")
            if row["claim_until"] <= timestamp(self.clock()):
                raise JournalError("CLAIM_EXPIRED")
            return _record(row)

    def attempt(self, library_id, executor_id, command_id, token) -> Claim:
        identifier(token, "attempt token")
        with self._transaction(write=False) as db:
            _executor(db, library_id, executor_id)
            row = db.execute("SELECT claim_token, claimed_at, claim_until FROM commands WHERE id=? AND library_id=?",
                             (command_id, library_id)).fetchone()
            if row is None:
                raise JournalError("COMMAND_UNKNOWN")
            if row["claim_token"] != token:
                raise JournalError("STALE_CLAIM")
            return Claim(command_id, library_id, executor_id, token, row["claimed_at"], row["claim_until"])

    def recover_expired(self, library_id, executor_id) -> CommandRecord | None:
        with self._transaction() as db:
            _executor(db, library_id, executor_id)
            row = db.execute("""SELECT * FROM commands WHERE library_id=? AND claim_until<=?
                AND state IN ('claimed','reserved','dispatched','acknowledged')""",
                             (library_id, timestamp(self.clock()))).fetchone()
            if row is None:
                return None
            if row["state"] == "claimed":
                db.execute("""UPDATE commands SET state='queued', claim_token=NULL, claimed_at=NULL, claim_until=NULL
                    WHERE id=?""", (row["id"],))
            else:
                _set_state(db, row, "uncertain", "result_unverified_at_lease_expiry")
            return _record(_lookup(db, row["id"]))

    def reserve(self, claim: Claim, evidence: Preflight, *, credential_expires_at=None,
                readiness_expires_at=None, replica_blocker=None) -> CommandRecord:
        """Only the caller of a fresh successful reservation may cross the side-effect boundary."""
        with self._transaction() as db:
            row = _owned(db, claim)
            _require_state(row, "claimed")
            now = timestamp(self.clock())
            if credential_expires_at is not None and timestamp(credential_expires_at) <= now:
                raise JournalError("CREDENTIAL_EXPIRED")
            if readiness_expires_at is not None and readiness_expires_at <= now:
                raise JournalError("RECONCILIATION_REQUIRED")
            if row["claim_until"] <= now:
                raise JournalError("CLAIM_EXPIRED")
            if evidence.claim_token != row["claim_token"] or not row["claimed_at"] <= timestamp(evidence.observed_at) <= now:
                raise JournalError("PREFLIGHT_NOT_CURRENT")
            context = CommandContext(row["library_id"], row["principal_id"])
            if row["expires_at"] <= now:
                blocker = ("expired", "command_expired")
            else:
                blocker = _grant_blocker(db, context, row["grant_id"], now)
                if blocker is None:
                    blocker = preflight_blocker(json.loads(row["intent"]), evidence)
                    if blocker is None or blocker[0] == "already_satisfied":
                        db.execute("UPDATE commands SET preflight_at=? WHERE id=?", (now, row["id"]))
                    if blocker is None and replica_blocker is not None:
                        blocker = ("conflicted", replica_blocker)
            if blocker:
                _set_state(db, row, *blocker)
            else:
                db.execute("UPDATE commands SET state='reserved', reserved_at=? WHERE id=?", (now, row["id"]))
            return _record(_lookup(db, row["id"]))

    def reader_metadata(self, context, *, limit=16):
        with self._transaction(write=False) as db:
            rows = db.execute("""SELECT id, state, submitted_at, expires_at FROM commands
                                 WHERE library_id=? AND principal_id=?
                                   AND state IN ('queued','claimed','reserved','dispatched','acknowledged','uncertain')
                                 ORDER BY submitted_at, rowid LIMIT ?""",
                              (context.library_id, context.principal_id, limit + 1)).fetchall()
            last = db.execute("SELECT MAX(preflight_at) FROM commands WHERE library_id=?",
                              (context.library_id,)).fetchone()[0]
            return {"pending_commands": [dict(row) for row in rows[:limit]],
                    "pending_commands_truncated": len(rows) > limit, "last_successful_native_preflight_at": last}

    def verified_attempt(self, claim):
        with self._transaction(write=False) as db:
            row = _owned(db, claim)
            _require_state(row, "verified", "replica_visible")
            return _record(row)

    def record_correlated_visibility(self, claim, verification, proof):
        """Persist a server-checked publication while the replica revision is pinned."""
        with self._transaction() as db:
            row = _owned(db, claim)
            _require_state(row, "verified", "replica_visible")
            if json.loads(row["verification"]) != verification:
                raise JournalError("VISIBILITY_UNPROVEN")
            content = _json(proof)
            if row["visibility"] is not None:
                if row["visibility"] != content:
                    raise JournalError("RESULT_CONFLICT")
                return _record(row)
            db.execute("UPDATE commands SET state='replica_visible', visibility=? WHERE id=?", (content, row["id"]))
            return _record(_lookup(db, row["id"]))

    def mark_dispatched(self, claim: Claim) -> CommandRecord:
        """Persist evidence that the synthetic executor crossed its dispatch boundary."""
        with self._transaction() as db:
            row = _owned(db, claim)
            if row["dispatched_at"] is not None:
                return _record(row)
            _require_state(row, "reserved")
            db.execute("UPDATE commands SET state='dispatched', dispatched_at=? WHERE id=?",
                       (timestamp(self.clock()), row["id"]))
            return _record(_lookup(db, row["id"]))

    def acknowledge(self, claim: Claim, affected: NativeRef | None, *, receipt_id) -> CommandRecord:
        identifier(receipt_id, "receipt_id")
        receipt = {"affected": ref_payload(affected), "receipt_id": receipt_id}
        with self._transaction() as db:
            row = _owned(db, claim)
            if row["acknowledgment"] is not None:
                previous = json.loads(row["acknowledgment"])
                if receipt != {key: previous[key] for key in receipt}:
                    raise JournalError("RESULT_CONFLICT")
                return _record(row)
            _require_state(row, "reserved", "dispatched", "uncertain")
            state = "uncertain" if row["state"] == "uncertain" else "acknowledged"
            db.execute("UPDATE commands SET state=?, acknowledgment=? WHERE id=?",
                       (state, _json({**receipt, "recorded_at": timestamp(self.clock())}), row["id"]))
            return _record(_lookup(db, row["id"]))

    def verify_local(self, claim: Claim, evidence: LocalVerification) -> CommandRecord:
        identifier(evidence.evidence_id, "verification evidence_id")
        with self._transaction() as db:
            row = _owned(db, claim)
            intent = json.loads(row["intent"])
            ack = json.loads(row["acknowledgment"]) if row["acknowledgment"] is not None else None
            if ack is None:
                raise JournalError("ACKNOWLEDGMENT_REQUIRED")
            now = timestamp(self.clock())
            seen_at = now if evidence.observed_at is None else timestamp(evidence.observed_at)
            if (not max(row["reserved_at"], ack["recorded_at"]) <= seen_at <= now
                    or ack["affected"] is None or ack["affected"]["kind"] != "task"
                    or (intent["target"] is not None and intent["target"] != ack["affected"])
                    or not _record_matches(evidence.record, ack["affected"], intent)):
                raise JournalError("VERIFICATION_MISMATCH")
            proof = {"evidence_id": evidence.evidence_id, "affected": ack["affected"],
                     "parent": intent["parent"], "changes": intent["changes"]}
            if evidence.observed_at is not None:
                proof["observed_at"] = seen_at
            if row["verification"] is not None:
                previous = json.loads(row["verification"])
                del previous["recorded_at"]
                if proof != previous:
                    raise JournalError("RESULT_CONFLICT")
                return _record(row)
            _require_state(row, "acknowledged", "uncertain")
            db.execute("UPDATE commands SET state='verified', reason=NULL, verification=? WHERE id=?",
                       (_json({**proof, "recorded_at": now}), row["id"]))
            return _record(_lookup(db, row["id"]))

    def publish_visibility(self, witness: ReplicaWitness) -> CommandRecord:
        """Accept synthetic observation evidence correlated to a local verification."""
        identifier(witness.observation_id, "observation_id")
        seen_at, revision = timestamp(witness.observed_at), timestamp(witness.revision)
        with self._transaction() as db:
            row = _lookup(db, witness.command_id)
            _require_state(row, "verified", "replica_visible")
            verification = json.loads(row["verification"])
            if (witness.library_id != row["library_id"] or witness.verification_id != verification["evidence_id"]
                    or witness.complete is not True or witness.conflicted is not False or revision == 0
                    or not verification["recorded_at"] < seen_at <= timestamp(self.clock())
                    or not _record_matches(witness.record, verification["affected"], json.loads(row["intent"]))):
                raise JournalError("VISIBILITY_UNPROVEN")
            proof = _json({"verification_id": witness.verification_id, "observation_id": witness.observation_id,
                           "revision": revision, "observed_at": seen_at})
            if row["visibility"] is not None:
                if row["visibility"] != proof:
                    raise JournalError("RESULT_CONFLICT")
                return _record(row)
            db.execute("UPDATE commands SET state='replica_visible', visibility=? WHERE id=?", (proof, row["id"]))
            return _record(_lookup(db, row["id"]))
