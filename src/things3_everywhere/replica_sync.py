"""Synthetic synchronization over the existing replica and command stores."""

from base64 import urlsafe_b64decode, urlsafe_b64encode
from dataclasses import asdict
from hmac import compare_digest, digest
import json
from uuid import uuid4

from .ingestion import IngestionError, _PROJECTED_FIELDS as PROJECTION_FIELDS, _source_entity
from .observation import LogicalEntityID, NativeRef, ObservationSource, SourceEntityID


SYNC_LIFETIME = 120
RECONNECT_LIMIT = 65
SOURCE_LIMIT = 16
SCOPE_LIMIT = 16


def _batch(db, batch_id):
    row = db.execute("""SELECT b.generation, b.received_at, b.payload, b.fingerprint, r.revision
                        FROM batches b JOIN receipts r ON r.batch_id=b.id WHERE b.id=?""", (batch_id,)).fetchone()
    return row


def _metadata(batch):
    if batch is None:
        return None
    raw = json.loads(batch["payload"])
    return {"source_id": raw["source_id"], "epoch": raw["epoch"], "generation": batch["generation"],
            "revision": batch["revision"], "received_at": batch["received_at"],
            "capture_time": raw.get("observed_at"),
            "capture_time_basis": "producer_reported_unverified" if "observed_at" in raw else "unknown",
            "scope": raw["scope"]}


def _rows_for_source(db, epoch_id):
    return db.execute("""
        WITH ranked AS (
            SELECT b.generation, b.received_at, b.payload, r.revision,
                ROW_NUMBER() OVER (
                  PARTITION BY json_extract(b.payload, '$.scope.kind'), json_extract(b.payload, '$.scope.filters')
                  ORDER BY b.generation DESC
                ) AS rank
            FROM batches b JOIN receipts r ON r.batch_id=b.id
            WHERE b.epoch_id=? AND r.revision IS NOT NULL AND json_extract(b.payload, '$.scope.coverage')='complete'
        )
        SELECT * FROM ranked WHERE rank=1 ORDER BY generation DESC LIMIT ?
    """, (epoch_id, SCOPE_LIMIT + 1)).fetchall()


def _sources(db, library, now):
    sources = []
    epochs = db.execute("""SELECT * FROM source_epochs WHERE library_id=? ORDER BY active DESC, source_id, id DESC LIMIT ?""",
                        (library, SOURCE_LIMIT + 1)).fetchall()
    for epoch in epochs[:SOURCE_LIMIT]:
        latest = db.execute("""SELECT b.generation, b.received_at, b.payload, r.revision FROM batches b
                               JOIN receipts r ON r.batch_id=b.id WHERE b.epoch_id=?
                               ORDER BY b.id DESC LIMIT 1""", (epoch["id"],)).fetchone()
        successful = db.execute("""SELECT b.generation, b.received_at, b.payload, r.revision FROM batches b
                                  JOIN receipts r ON r.batch_id=b.id WHERE b.epoch_id=? AND r.revision IS NOT NULL
                                  ORDER BY b.generation DESC LIMIT 1""", (epoch["id"],)).fetchone()
        contact = db.execute("SELECT MAX(issued_at) FROM sync_refs WHERE epoch_id=?", (epoch["id"],)).fetchone()[0]
        times = [moment for moment in (epoch["last_received_at"], contact) if moment is not None]
        last_contact = max(times) if times else None
        if not epoch["active"]:
            connectivity = "retired"
        elif last_contact is None:
            connectivity = "unknown"
        else:
            connectivity = "recent_contact" if 0 <= now - last_contact < SYNC_LIFETIME else "contact_stale"
        complete = _rows_for_source(db, epoch["id"])
        sources.append({"source_id": epoch["source_id"], "epoch": epoch["epoch"], "active": bool(epoch["active"]),
                        "checkpoint": epoch["checkpoint"], "connectivity": connectivity,
                        "last_contact_at": last_contact, "last_received_at": epoch["last_received_at"],
                        "last_delivery": _metadata(latest), "last_successful": _metadata(successful),
                        "complete_scopes": [_metadata(row) for row in complete[:SCOPE_LIMIT]],
                        "complete_scopes_truncated": len(complete) > SCOPE_LIMIT})
    return sources, len(epochs) > SOURCE_LIMIT


def _encode_cursor(key, scope, revision, offset):
    body = json.dumps([scope, revision, offset], separators=(",", ":")).encode()
    return urlsafe_b64encode(body + digest(key, body, "sha256")).decode().rstrip("=")


def _decode_cursor(key, token, scope):
    try:
        data = urlsafe_b64decode(token + "=" * (-len(token) % 4))
        body, mac = data[:-32], data[-32:]
        if not compare_digest(mac, digest(key, body, "sha256")):
            raise ValueError
        bound, revision, offset = json.loads(body)
        if bound != scope or token != _encode_cursor(key, scope, revision, offset):
            raise ValueError
        return revision, offset
    except (ValueError, TypeError):
        raise IngestionError("INVALID_CURSOR") from None


def _entity(row, library):
    if row["logical_id"] is None:
        identity = SourceEntityID(ObservationSource(library, row["source_id"], row["epoch"]),
                                  NativeRef(row["kind"], row["native_id"]))
    else:
        identity = LogicalEntityID(library, row["kind"], row["logical_id"])
    projection = json.loads(row["projection"])
    for name in PROJECTION_FIELDS:
        projection["fields"].setdefault(name, {"state": "unobserved", "candidates": [], "non_observed": []})
    return {"identity": asdict(identity), **projection}


def _source_parent(db, epoch_id, raw):
    if raw is None:
        return None
    mapped = _source_entity(db, epoch_id, NativeRef(**raw))
    return mapped["replica_id"] if mapped is not None and mapped["alias_evidence"] is not None else None


def _parent_conflict(db, replica_id, epoch, expected):
    rows = db.execute("""
        SELECT e.source_id, s.epoch_id, f.content FROM source_entities s
          JOIN source_epochs e ON s.epoch_id=e.id
          JOIN field_observations f ON f.entity_id=s.id
          JOIN batches b ON b.id=f.batch_id
        WHERE s.replica_id=? AND e.source_id<>? AND f.field='parent' AND f.state='observed'
        ORDER BY s.epoch_id DESC, b.generation DESC
    """, (replica_id, epoch["source_id"]))
    seen = set()
    own_parent = _source_parent(db, epoch["id"], expected)
    for row in rows:
        if row["source_id"] in seen:
            continue
        seen.add(row["source_id"])
        other = json.loads(row["content"])["value"]
        if expected is None and other is None:
            continue
        if own_parent is None or _source_parent(db, row["epoch_id"], other) != own_parent:
            return True
    return False


def _matches(entity, expected):
    return all(entity["fields"].get(field) == {"state": "observed", "value": value}
               for field, value in expected.items())


class ReplicaSync:
    def __init__(self, ingestion, journal, *, clock):
        self.ingestion, self.journal, self.clock = ingestion, journal, clock

    def page(self, context, *, limit, kind, cursor):
        scope = [context.library_id, context.principal_id, kind, limit]
        with self.ingestion._transaction() as db:
            library = db.execute("SELECT revision FROM libraries WHERE library_id=?", (context.library_id,)).fetchone()
            if library is None:
                raise IngestionError("UNKNOWN_LIBRARY")
            revision = library["revision"]
            key = db.execute("SELECT value FROM replica_settings WHERE name='cursor_key'").fetchone()[0]
            offset = 0
            if cursor is not None:
                base, offset = _decode_cursor(key, cursor, scope)
                if base != revision:
                    raise IngestionError("REPLICA_REVISION_CHANGED")
            rows = db.execute("""
                SELECT r.*, s.native_id, e.source_id, e.epoch
                FROM replica_entities r
                LEFT JOIN source_entities s ON s.replica_id=r.id AND r.logical_id IS NULL
                LEFT JOIN source_epochs e ON e.id=s.epoch_id
                WHERE r.library_id=? AND r.projection IS NOT NULL AND r.id>? AND (? IS NULL OR r.kind=?)
                ORDER BY r.id LIMIT ?
            """, (context.library_id, offset, kind, kind, limit + 1)).fetchall()
            result = [_entity(row, context.library_id) for row in rows[:limit]]
            batches = set()
            for entity in result:
                for field in entity["fields"].values():
                    for group in field["candidates"]:
                        batches.update(item["batch_id"] for item in group["evidence"])
                    batches.update(item["batch_id"] for item in field["non_observed"])
            sources, truncated = _sources(db, context.library_id, self.clock())
            page = {"revision": revision, "entities": result, "filters": {"kind": kind},
                    "next_cursor": _encode_cursor(key, scope, revision, rows[limit - 1]["id"]) if len(rows) > limit else None,
                    "sources": sources, "sources_truncated": truncated,
                    "evidence_batches": {batch_id: _metadata(_batch(db, batch_id)) for batch_id in sorted(batches)}}
        return {**page, **self.journal.reader_metadata(context)}

    def _active_epoch(self, db, source):
        epoch = db.execute("SELECT * FROM source_epochs WHERE library_id=? AND source_id=? AND epoch=?",
                           (source.library_id, source.source_id, source.epoch)).fetchone()
        if epoch is None:
            raise IngestionError("UNKNOWN_EPOCH")
        if not epoch["active"]:
            raise IngestionError("RETIRED_EPOCH")
        return epoch

    def begin(self, source, executor, *, claim=None):
        with self.ingestion._transaction(write=True) as db:
            epoch = self._active_epoch(db, source)
            purpose = "reconnect"
            binding = None
            target = None
            if claim is not None:
                record = self.journal.verified_attempt(claim)
                ownership = db.execute("""SELECT 1 FROM sync_refs WHERE epoch_id=? AND executor=?
                                          AND purpose='reconnect' AND claim_token=?""",
                                       (epoch["id"], executor, claim.token)).fetchone()
                if ownership is None:
                    raise IngestionError("SYNC_REFERENCE_INVALID")
                if record.visibility is not None:
                    raise IngestionError("ALREADY_REPLICA_VISIBLE")
                purpose = "visibility"
                target = record.verification["affected"]
                if not set(record.verification["changes"]) <= set(PROJECTION_FIELDS):
                    raise IngestionError("VISIBILITY_FIELDS_UNSUPPORTED")
                binding = json.dumps({"command_id": claim.command_id, "token": claim.token,
                                      "verification": record.verification})
            now = self.clock()
            reference = uuid4().hex
            newest = db.execute("SELECT MAX(generation) FROM batches WHERE epoch_id=?", (epoch["id"],)).fetchone()[0]
            generation = max(epoch["checkpoint"], newest or 0) + 1
            if generation >= 2**63:
                raise IngestionError("GENERATION_OUT_OF_RANGE")
            db.execute("""INSERT INTO sync_refs (id,epoch_id,executor,purpose,generation,issued_at,expires_at,binding)
                          VALUES (?,?,?,?,?,?,?,?)""",
                       (reference, epoch["id"], executor, purpose, generation, now, now + SYNC_LIFETIME, binding))
            return {"reference": reference, "generation": generation, "target": target}

    def _reference(self, db, epoch, executor, reference, purpose):
        row = db.execute("SELECT * FROM sync_refs WHERE id=? AND epoch_id=? AND executor=? AND purpose=?",
                         (reference, epoch["id"], executor, purpose)).fetchone()
        if row is None:
            raise IngestionError("SYNC_REFERENCE_INVALID")
        return row

    def _ready(self, db, source, executor, reference):
        epoch = self._active_epoch(db, source)
        row = self._reference(db, epoch, executor, reference, "reconnect")
        newest = db.execute("""SELECT id FROM sync_refs WHERE epoch_id=? AND executor=? AND purpose='reconnect'
                               ORDER BY rowid DESC LIMIT 1""", (epoch["id"], executor)).fetchone()[0]
        if (newest != reference or not row["issued_at"] <= self.clock() < row["expires_at"]
                or epoch["checkpoint"] != row["generation"]):
            raise IngestionError("RECONCILIATION_REQUIRED")
        batch = _batch(db, row["batch_id"])
        if batch is None or batch["revision"] is None:
            raise IngestionError("RECONCILIATION_REQUIRED")
        raw = json.loads(batch["payload"])
        scope = raw["scope"]
        if (scope["coverage"] != "complete" or scope["kind"] != "task" or scope["filters"]
                or scope.get("requested_limit") != RECONNECT_LIMIT
                or any(item["fields"].get("parent", {}).get("state") != "observed"
                       or item["fields"].get("status", {}).get("state") != "observed"
                       for item in raw["entities"])):
            raise IngestionError("RECONCILIATION_INADEQUATE")
        return epoch, row, raw

    def claim(self, source, executor, reference, *, lease):
        with self.ingestion._transaction(write=True) as db:
            _, row, _ = self._ready(db, source, executor, reference)
            if row["claim_token"] is not None:
                raise IngestionError("RECONCILIATION_ALREADY_USED")
            claim = self.journal.claim(source.library_id, executor, lease_seconds=lease)
            if claim is not None:
                db.execute("UPDATE sync_refs SET claim_token=? WHERE id=?", (claim.token, reference))
            return claim

    def reserve(self, source, executor, reference, claim, evidence, expiry):
        with self.ingestion._transaction(write=True) as db:
            epoch, row, raw = self._ready(db, source, executor, reference)
            if row["claim_token"] != claim.token:
                raise IngestionError("RECONCILIATION_REQUIRED")
            command = self.journal.claimed_command(claim)
            target = command.intent["target"]
            blocker = None
            if target is not None:
                item = next((e for e in raw["entities"] if e["native_id"] == target["native_id"]), None)
                if item is None or not _matches(item, {"parent": command.intent["parent"]}):
                    blocker = "reconciliation_target_changed"
                elif any(item["fields"].get(name, {}).get("state") != "observed"
                         for name in command.intent["changes"]):
                    blocker = "reconciliation_fields_unavailable"
                else:
                    local = _source_entity(db, epoch["id"], NativeRef(**target))
                    projection = json.loads(db.execute("SELECT projection FROM replica_entities WHERE id=?",
                                                       (local["replica_id"],)).fetchone()[0])
                    if (not set(command.intent["changes"]) <= set(PROJECTION_FIELDS)
                            or any(projection["fields"].get(name, {}).get("state") == "conflicted"
                                   for name in command.intent["changes"])
                            or _parent_conflict(db, local["replica_id"], epoch, command.intent["parent"])):
                        blocker = "reconciliation_field_conflict"
            return self.journal.reserve(claim, evidence, credential_expires_at=expiry,
                                        readiness_expires_at=row["expires_at"], replica_blocker=blocker)

    def visibility(self, source, executor, reference):
        with self.ingestion._transaction(write=True) as db:
            epoch = self._active_epoch(db, source)
            row = self._reference(db, epoch, executor, reference, "visibility")
            binding = json.loads(row["binding"])
            claim = self.journal.attempt(source.library_id, executor, binding["command_id"], binding["token"])
            record = self.journal.verified_attempt(claim)
            if record.visibility is not None and record.visibility.get("reference") == reference:
                return record
            batch = _batch(db, row["batch_id"])
            revision = db.execute("SELECT revision FROM libraries WHERE library_id=?", (source.library_id,)).fetchone()[0]
            if (batch is None or batch["revision"] is None or batch["revision"] != revision
                    or epoch["checkpoint"] != row["generation"]):
                raise IngestionError("VISIBILITY_CAPTURE_REQUIRED")
            verification = binding["verification"]
            raw = json.loads(batch["payload"])
            ref = NativeRef(**verification["affected"])
            expected = verification["changes"]
            scope = raw["scope"]
            if (scope["kind"] != ref.kind or scope["filters"] != {"native_id": ref.native_id}
                    or scope["coverage"] != "complete" or len(raw["entities"]) != 1
                    or not _matches(raw["entities"][0], {**expected, "parent": verification["parent"]})):
                raise IngestionError("VISIBILITY_EVIDENCE_INADEQUATE")
            local = _source_entity(db, epoch["id"], ref)
            projection = json.loads(db.execute("SELECT projection FROM replica_entities WHERE id=?",
                                               (local["replica_id"],)).fetchone()[0])
            for name, value in expected.items():
                field = projection["fields"].get(name)
                if field is None or field["state"] != "observed":
                    raise IngestionError("VISIBILITY_CONTESTED")
                candidate = field["candidates"][0]
                if candidate["value"] != value or not any(e["batch_id"] == row["batch_id"] for e in candidate["evidence"]):
                    raise IngestionError("VISIBILITY_CONTESTED")
            if _parent_conflict(db, local["replica_id"], epoch, verification["parent"]):
                raise IngestionError("VISIBILITY_CONTESTED")
            proof = {"reference": reference, "verification_id": verification["evidence_id"],
                     "source": asdict(source), "generation": batch["generation"], "executor": executor,
                     "observation_id": str(row["batch_id"]), "fingerprint": batch["fingerprint"], "revision": revision,
                     "affected": verification["affected"], "parent": verification["parent"],
                     "fields": expected, "received_at": batch["received_at"]}
            return self.journal.record_correlated_visibility(claim, verification, proof)
