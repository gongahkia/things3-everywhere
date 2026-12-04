"""Local observation ingestion for a dedicated Things3Everywhere SQLite database."""

from contextlib import closing, contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
from os import fspath
from secrets import token_bytes
import sqlite3
from typing import Literal

from .observation import (
    LogicalEntityID, NativeRef, ObservationSource, SourceEntityID, VerifiedAlias, parse_observation,
)
from .sqlite_budget import check_budget, connect


_APPLICATION_ID = 0x54334552
_SCHEMA_VERSION = 2
_PROJECTED_FIELDS = ("title", "status", "deadline")

_SCHEMA = """
CREATE TABLE libraries (
    library_id TEXT PRIMARY KEY NOT NULL,
    revision INTEGER NOT NULL DEFAULT 0 CHECK (revision >= 0)
);
CREATE TABLE source_epochs (
    id INTEGER PRIMARY KEY,
    library_id TEXT NOT NULL REFERENCES libraries,
    source_id TEXT NOT NULL,
    epoch TEXT NOT NULL,
    active INTEGER NOT NULL CHECK (active IN (0, 1)),
    checkpoint INTEGER NOT NULL DEFAULT 0 CHECK (checkpoint >= 0),
    UNIQUE (library_id, source_id, epoch)
);
CREATE UNIQUE INDEX one_active_epoch ON source_epochs (library_id, source_id) WHERE active = 1;
CREATE TABLE replica_entities (
    id INTEGER PRIMARY KEY,
    library_id TEXT NOT NULL REFERENCES libraries,
    kind TEXT NOT NULL,
    logical_id TEXT,
    projection TEXT,
    UNIQUE (library_id, kind, logical_id)
);
CREATE TABLE source_entities (
    id INTEGER PRIMARY KEY,
    epoch_id INTEGER NOT NULL REFERENCES source_epochs,
    kind TEXT NOT NULL,
    native_id TEXT NOT NULL,
    replica_id INTEGER NOT NULL REFERENCES replica_entities,
    alias_evidence TEXT,
    UNIQUE (epoch_id, kind, native_id),
    UNIQUE (epoch_id, replica_id),
    UNIQUE (id, epoch_id)
);
CREATE INDEX replica_sources ON source_entities (replica_id);
CREATE TABLE batches (
    id INTEGER PRIMARY KEY,
    epoch_id INTEGER NOT NULL REFERENCES source_epochs,
    generation INTEGER NOT NULL CHECK (generation > 0),
    fingerprint TEXT NOT NULL,
    payload TEXT NOT NULL,
    UNIQUE (epoch_id, generation),
    UNIQUE (id, epoch_id)
);
CREATE TABLE field_observations (
    entity_id INTEGER NOT NULL,
    batch_id INTEGER NOT NULL,
    epoch_id INTEGER NOT NULL,
    field TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('observed', 'unavailable', 'not_requested')),
    content TEXT NOT NULL,
    PRIMARY KEY (entity_id, batch_id, field),
    FOREIGN KEY (entity_id, epoch_id) REFERENCES source_entities (id, epoch_id),
    FOREIGN KEY (batch_id, epoch_id) REFERENCES batches (id, epoch_id)
);
CREATE TABLE receipts (
    batch_id INTEGER PRIMARY KEY REFERENCES batches,
    revision INTEGER CHECK (revision > 0),
    previous_generation INTEGER NOT NULL CHECK (previous_generation >= 0)
);
"""

_SYNC_SCHEMA = """
ALTER TABLE batches ADD COLUMN received_at INTEGER;
ALTER TABLE source_epochs ADD COLUMN last_received_at INTEGER;
CREATE TABLE sync_refs (
    id TEXT PRIMARY KEY NOT NULL,
    epoch_id INTEGER NOT NULL REFERENCES source_epochs,
    executor TEXT NOT NULL,
    purpose TEXT NOT NULL CHECK (purpose IN ('reconnect','visibility')),
    generation INTEGER NOT NULL,
    issued_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    binding TEXT,
    batch_id INTEGER UNIQUE REFERENCES batches,
    claim_token TEXT
);
CREATE INDEX sync_by_source ON sync_refs (epoch_id, executor, purpose);
CREATE TABLE replica_settings (
    name TEXT PRIMARY KEY NOT NULL,
    value BLOB NOT NULL
);
"""


class IngestionError(Exception):
    def __init__(self, code, **details):
        super().__init__(code)
        self.code = code
        self.details = details


@dataclass(frozen=True)
class IngestionReceipt:
    source: ObservationSource
    generation: int
    fingerprint: str
    revision: int | None
    previous_generation: int

    @property
    def outcome(self) -> Literal["published", "failed"]:
        return "published" if self.revision is not None else "failed"


@dataclass(frozen=True)
class ReplicaEntity:
    identity: LogicalEntityID | SourceEntityID
    coherence: str
    fields: dict


@dataclass(frozen=True)
class ReplicaSnapshot:
    revision: int
    entities: tuple[ReplicaEntity, ...]


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _source_key(source):
    return source.library_id, source.source_id, source.epoch


def _epoch(db, source):
    epoch = db.execute(
        "SELECT id, active, checkpoint FROM source_epochs WHERE library_id=? AND source_id=? AND epoch=?",
        _source_key(source),
    ).fetchone()
    if epoch is None:
        raise IngestionError("UNKNOWN_EPOCH")
    return epoch


def _source_entity(db, epoch_id, ref):
    return db.execute(
        "SELECT id, replica_id, alias_evidence FROM source_entities WHERE epoch_id=? AND kind=? AND native_id=?",
        (epoch_id, ref.kind, ref.native_id),
    ).fetchone()


def _observe_entity(db, epoch_id, batch_id, library_id, entity):
    local = _source_entity(db, epoch_id, entity.ref)
    if local is None:
        replica_id = db.execute(
            "INSERT INTO replica_entities (library_id, kind) VALUES (?,?)", (library_id, entity.ref.kind)
        ).lastrowid
        entity_id = db.execute(
            "INSERT INTO source_entities (epoch_id, kind, native_id, replica_id) VALUES (?,?,?,?)",
            (epoch_id, entity.ref.kind, entity.ref.native_id, replica_id),
        ).lastrowid
    else:
        entity_id, replica_id = local["id"], local["replica_id"]
    db.executemany(
        "INSERT INTO field_observations VALUES (?,?,?,?,?,?)",
        ((entity_id, batch_id, epoch_id, name, field.state, _canonical(field.to_payload()))
         for name, field in entity.fields.items()),
    )
    return replica_id


def _projection(db, replica_id):
    # A producer's later explicitly mapped epoch can advance its own evidence.
    # Historical values and availability statements remain in field_observations.
    rows = db.execute("""
        WITH ranked AS (
            SELECT e.source_id, e.epoch, s.native_id, b.generation, b.id AS batch_id,
                   f.field, f.state, f.content,
                   ROW_NUMBER() OVER (
                       PARTITION BY e.source_id, f.field
                       ORDER BY e.id DESC, b.generation DESC
                   ) AS latest,
                   ROW_NUMBER() OVER (
                       PARTITION BY e.source_id, f.field, f.state = 'observed'
                       ORDER BY e.id DESC, b.generation DESC
                   ) AS latest_by_availability
            FROM source_entities s
            JOIN source_epochs e ON e.id = s.epoch_id
            JOIN field_observations f ON f.entity_id = s.id
            JOIN batches b ON b.id = f.batch_id
            WHERE s.replica_id = ? AND f.field IN (?,?,?)
        )
        SELECT * FROM ranked
        WHERE latest = 1 OR (state = 'observed' AND latest_by_availability = 1)
        ORDER BY source_id, field
    """, (replica_id, *_PROJECTED_FIELDS))
    candidates = {}
    unavailable = {}
    for row in rows:
        name, state = row["field"], row["state"]
        evidence = {key: row[key] for key in ("source_id", "epoch", "native_id", "generation", "batch_id")}
        content = json.loads(row["content"])
        if state == "observed":
            value = content["value"]
            by_value = candidates.setdefault(name, {})
            group = by_value.setdefault(_canonical(value), {"value": value, "evidence": []})
            group["evidence"].append(evidence)
        else:
            unavailable.setdefault(name, []).append({**content, **evidence})

    fields = {}
    common_batches = None
    for name in _PROJECTED_FIELDS:
        values = candidates.get(name, {})
        groups = [values[key] for key in sorted(values)]
        non_observed = unavailable.get(name, [])
        if groups or non_observed:
            state = "conflicted" if len(groups) > 1 else "observed" if groups else "unobserved"
            fields[name] = {"state": state, "candidates": groups, "non_observed": non_observed}
        if groups:
            batches = {item["batch_id"] for group in groups for item in group["evidence"]}
            common_batches = batches if common_batches is None else common_batches & batches

    if any(field["state"] == "conflicted" for field in fields.values()):
        coherence = "conflicted"
    elif common_batches is None:
        coherence = "unobserved"
    elif common_batches:
        coherence = "supported_together"
    else:
        coherence = "mixed_evidence"
    return _canonical({"coherence": coherence, "fields": fields})


class IngestionStore:
    """Synthetic enrollment and replica storage with one independent connection per call."""

    def __init__(self, path):
        self.path = fspath(path)
        if self.path in ("", ":memory:", b"", b":memory:"):
            raise IngestionError("FILE_STORE_REQUIRED")
        with self._transaction(write=True) as db:
            application_id = db.execute("PRAGMA application_id").fetchone()[0]
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if application_id == _APPLICATION_ID and version == _SCHEMA_VERSION:
                return
            existing_v1 = application_id == _APPLICATION_ID and version == 1
            if not existing_v1 and (application_id or version or db.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone()):
                raise IngestionError("UNSUPPORTED_STORE")
            schema = _SYNC_SCHEMA if existing_v1 else _SCHEMA + _SYNC_SCHEMA
            for statement in schema.strip().rstrip(";").split(";"):
                db.execute(statement)
            db.execute("INSERT INTO replica_settings VALUES ('cursor_key', ?)", (token_bytes(32),))
            db.execute(f"PRAGMA application_id = {_APPLICATION_ID}")
            db.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")

    @contextmanager
    def _transaction(self, *, write=False):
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

    def enroll(self, source: ObservationSource):
        """Provision a synthetic source. Epoch changes require an explicit reset."""
        with self._transaction(write=True) as db:
            db.execute("INSERT OR IGNORE INTO libraries (library_id) VALUES (?)", (source.library_id,))
            active = db.execute(
                "SELECT epoch FROM source_epochs WHERE library_id=? AND source_id=? AND active=1",
                (source.library_id, source.source_id),
            ).fetchone()
            if active is None:
                db.execute(
                    "INSERT INTO source_epochs (library_id, source_id, epoch, active) VALUES (?,?,?,1)",
                    _source_key(source),
                )
            elif active["epoch"] != source.epoch:
                raise IngestionError("SOURCE_ALREADY_ENROLLED")

    def reset_epoch(self, current: ObservationSource, new_epoch: str) -> ObservationSource:
        source = ObservationSource(current.library_id, current.source_id, new_epoch)
        with self._transaction(write=True) as db:
            epoch = _epoch(db, current)
            if not epoch["active"]:
                raise IngestionError("RETIRED_EPOCH")
            if db.execute(
                "SELECT 1 FROM source_epochs WHERE library_id=? AND source_id=? AND epoch=?", _source_key(source)
            ).fetchone():
                raise IngestionError("EPOCH_ALREADY_USED")
            db.execute("UPDATE source_epochs SET active=0 WHERE id=?", (epoch["id"],))
            db.execute(
                "INSERT INTO source_epochs (library_id, source_id, epoch, active) VALUES (?,?,?,1)",
                _source_key(source),
            )
        return source

    def register_alias(self, alias: VerifiedAlias):
        """Bind an unused source identity using explicit verification supplied by the caller."""
        source, ref = alias.local.source, alias.local.ref
        logical = alias.logical
        with self._transaction(write=True) as db:
            epoch = _epoch(db, source)
            if not epoch["active"]:
                raise IngestionError("RETIRED_EPOCH")
            local = _source_entity(db, epoch["id"], ref)
            replica = db.execute(
                "SELECT id FROM replica_entities WHERE library_id=? AND kind=? AND logical_id=?",
                (logical.library_id, logical.kind, logical.entity_id),
            ).fetchone()
            if local is not None:
                if (replica is None or local["replica_id"] != replica["id"]
                        or local["alias_evidence"] != alias.evidence_id):
                    raise IngestionError("ALIAS_CONFLICT")
                return
            if replica is None:
                replica_id = db.execute(
                    "INSERT INTO replica_entities (library_id, kind, logical_id) VALUES (?,?,?)",
                    (logical.library_id, logical.kind, logical.entity_id),
                ).lastrowid
            else:
                replica_id = replica["id"]
                if db.execute("SELECT 1 FROM source_entities WHERE epoch_id=? AND replica_id=?",
                              (epoch["id"], replica_id)).fetchone():
                    raise IngestionError("ALIAS_CONFLICT")
            db.execute(
                "INSERT INTO source_entities (epoch_id, kind, native_id, replica_id, alias_evidence) VALUES (?,?,?,?,?)",
                (epoch["id"], ref.kind, ref.native_id, replica_id, alias.evidence_id),
            )

    def ingest(self, payload, *, library_id=None) -> IngestionReceipt:
        receipt, _ = self.ingest_delivery(payload, library_id=library_id)
        return receipt

    def ingest_delivery(self, payload, *, library_id=None, received_at=None,
                        sync_ref=None, executor=None, require_active_epoch=False) -> tuple[IngestionReceipt, bool]:
        """Return the durable receipt and whether this delivery was an exact replay."""
        batch = parse_observation(payload, library_id=library_id)
        if batch.generation > 2**63 - 1:
            raise IngestionError("GENERATION_OUT_OF_RANGE")
        canonical = batch.to_payload()
        canonical["entities"].sort(key=lambda entity: (entity["kind"], entity["native_id"]))
        content = _canonical(canonical)
        fingerprint = sha256(content.encode("ascii")).hexdigest()

        with self._transaction(write=True) as db:
            epoch = _epoch(db, batch.source)
            if require_active_epoch and not epoch["active"]:
                raise IngestionError("RETIRED_EPOCH", generation=batch.generation)
            reference = None
            if sync_ref is not None:
                reference = db.execute("SELECT * FROM sync_refs WHERE id=? AND epoch_id=? AND executor=?",
                                       (sync_ref, epoch["id"], executor)).fetchone()
                if reference is None or reference["generation"] != batch.generation:
                    raise IngestionError("SYNC_REFERENCE_INVALID")
            previous = db.execute("""
                SELECT b.id, b.fingerprint, b.payload, r.revision, r.previous_generation
                FROM batches b JOIN receipts r ON b.id = r.batch_id
                WHERE b.epoch_id = ? AND b.generation = ?
            """, (epoch["id"], batch.generation)).fetchone()
            if previous is not None:
                if previous["fingerprint"] != fingerprint or previous["payload"] != content:
                    raise IngestionError("BATCH_CONFLICT")
                if reference is not None and reference["batch_id"] != previous["id"]:
                    raise IngestionError("SYNC_REFERENCE_INVALID")
                if received_at is not None and epoch["active"]:
                    db.execute("UPDATE source_epochs SET last_received_at=? WHERE id=?", (received_at, epoch["id"]))
                return IngestionReceipt(batch.source, batch.generation, fingerprint,
                                        previous["revision"], previous["previous_generation"]), True

            checkpoint = epoch["checkpoint"]
            if not epoch["active"]:
                raise IngestionError("RETIRED_EPOCH", checkpoint=checkpoint, generation=batch.generation,
                                     scope=canonical["scope"])
            if batch.generation <= checkpoint:
                raise IngestionError("GENERATION_BEHIND", checkpoint=checkpoint, generation=batch.generation,
                                     scope=canonical["scope"])
            if reference is not None and (received_at is None or not reference["issued_at"] <= received_at < reference["expires_at"]):
                raise IngestionError("SYNC_REFERENCE_EXPIRED")
            batch_id = db.execute(
                "INSERT INTO batches (epoch_id, generation, fingerprint, payload, received_at) VALUES (?,?,?,?,?)",
                (epoch["id"], batch.generation, fingerprint, content, received_at),
            ).lastrowid

            revision = None
            if batch.scope.coverage != "failed":
                entities = sorted(batch.entities, key=lambda entity: (entity.ref.kind, entity.ref.native_id))
                affected = {_observe_entity(db, epoch["id"], batch_id, batch.source.library_id, entity)
                            for entity in entities}
                for replica_id in affected:
                    db.execute("UPDATE replica_entities SET projection=? WHERE id=?",
                               (_projection(db, replica_id), replica_id))
                db.execute("UPDATE source_epochs SET checkpoint=? WHERE id=?", (batch.generation, epoch["id"]))
                db.execute("UPDATE libraries SET revision=revision+1 WHERE library_id=?", (batch.source.library_id,))
                revision = db.execute("SELECT revision FROM libraries WHERE library_id=?",
                                      (batch.source.library_id,)).fetchone()[0]
            db.execute("INSERT INTO receipts VALUES (?,?,?)", (batch_id, revision, checkpoint))
            if received_at is not None:
                db.execute("UPDATE source_epochs SET last_received_at=? WHERE id=?", (received_at, epoch["id"]))
            if reference is not None:
                db.execute("UPDATE sync_refs SET batch_id=? WHERE id=?", (batch_id, sync_ref))
            return IngestionReceipt(batch.source, batch.generation, fingerprint, revision, checkpoint), False

    def checkpoint(self, source: ObservationSource) -> int:
        with self._transaction() as db:
            return _epoch(db, source)["checkpoint"]

    def recorded_payload(self, source: ObservationSource, generation: int) -> dict | None:
        with self._transaction() as db:
            record = db.execute("SELECT payload FROM batches WHERE epoch_id=? AND generation=?",
                                (_epoch(db, source)["id"], generation)).fetchone()
            return json.loads(record["payload"]) if record is not None else None

    def snapshot(self, library_id: str, *, max_entities: int | None = None) -> ReplicaSnapshot:
        with self._transaction() as db:
            library = db.execute("SELECT revision FROM libraries WHERE library_id=?", (library_id,)).fetchone()
            if library is None:
                raise IngestionError("UNKNOWN_LIBRARY")
            rows = db.execute("""
                SELECT r.kind, r.logical_id, r.projection, s.native_id, e.source_id, e.epoch
                FROM replica_entities r
                LEFT JOIN source_entities s ON s.replica_id = r.id AND r.logical_id IS NULL
                LEFT JOIN source_epochs e ON e.id = s.epoch_id
                WHERE r.library_id=? AND r.projection IS NOT NULL
                ORDER BY r.kind, r.logical_id, e.source_id, e.epoch, s.native_id LIMIT ?
            """, (library_id, -1 if max_entities is None else max_entities + 1))
            entities = []
            for row in rows:
                if max_entities is not None and len(entities) >= max_entities:
                    raise IngestionError("SNAPSHOT_TOO_LARGE")
                if row["logical_id"] is None:
                    source = ObservationSource(library_id, row["source_id"], row["epoch"])
                    identity = SourceEntityID(source, NativeRef(row["kind"], row["native_id"]))
                else:
                    identity = LogicalEntityID(library_id, row["kind"], row["logical_id"])
                entities.append(ReplicaEntity(identity, **json.loads(row["projection"])))
            return ReplicaSnapshot(library["revision"], tuple(entities))
