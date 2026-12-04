"""Outbound-only fixture client and durable result delivery for a fake executor."""

from contextlib import closing
from http.client import HTTPException, HTTPSConnection
import json
import sqlite3
import ssl

from .loopback_https import HOST, MAX_RESPONSE


class LinkFailure(Exception):
    def __init__(self, delivery):
        super().__init__(delivery)
        self.delivery = delivery


class RemoteProblem(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status, self.code = status, code


class LoopbackClient:
    def __init__(self, port, token, *, ca_file):
        self.port, self.token = port, token
        self.context = ssl.create_default_context(cafile=ca_file)
        self.context.minimum_version = ssl.TLSVersion.TLSv1_2

    def request(self, method, path, payload=None):
        headers = {"Authorization": f"Bearer {self.token}"} if self.token is not None else {}
        content = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            content = json.dumps(payload, allow_nan=False).encode("utf-8")
        with closing(HTTPSConnection(HOST, self.port, context=self.context, timeout=8)) as connection:
            try:
                connection.connect()
            except (OSError, HTTPException):
                raise LinkFailure("not_sent") from None
            try:
                connection.request(method, path, content, headers)
                with connection.getresponse() as response:
                    data = response.read(MAX_RESPONSE + 1)
                    if len(data) > MAX_RESPONSE:
                        raise ValueError
                    result = json.loads(data)
                    if not isinstance(result, dict):
                        raise ValueError
                    if response.status >= 400:
                        raise RemoteProblem(response.status, result.get("error", "HTTP_ERROR"))
                    return response.status, result
            except (OSError, HTTPException, ValueError, RecursionError):
                raise LinkFailure("outcome_unknown") from None


class SyntheticAgent:
    """Drive a fixture backend. Local state can replay receipts only."""

    def __init__(self, client, outbox_path, fake_backend):
        self.client, self.path, self.backend = client, outbox_path, fake_backend
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS attempts (
                token TEXT PRIMARY KEY NOT NULL,
                command_id TEXT NOT NULL,
                phase TEXT NOT NULL,
                ack TEXT,
                verification TEXT
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS visibility_outbox (
                command_id TEXT PRIMARY KEY NOT NULL,
                capture TEXT NOT NULL
            )""")

    def _post(self, route, payload):
        _, result = self.client.request("POST", "/v1/agent/" + route, payload)
        return result

    def _advance(self, claim, current, next_phase, *, ack=None):
        with closing(sqlite3.connect(self.path)) as db, db:
            return db.execute("UPDATE attempts SET phase=?, ack=COALESCE(?,ack) WHERE token=? AND phase=?",
                              (next_phase, ack, claim["token"], current)).rowcount == 1

    def _pending(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            return db.execute("SELECT * FROM attempts WHERE phase='receipt_pending' ORDER BY rowid LIMIT 1").fetchone()

    def _deliver(self, pending):
        # A lost acknowledgment or verification response repeats only the corresponding evidence.
        claim = {"token": pending["token"], "command_id": pending["command_id"]}
        ack = json.loads(pending["ack"])
        self._post("ack", ack)
        verification = pending["verification"]
        if verification is None:
            record = self.backend.readback(ack["affected"])
            if record is None:
                return {"state": "receipt_pending"}
            proof = {**claim, "record": record, "evidence_id": "synthetic-readback-" + claim["command_id"]}
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute("UPDATE attempts SET verification=? WHERE token=? AND verification IS NULL",
                           (json.dumps(proof), claim["token"]))
                verification = db.execute("SELECT verification FROM attempts WHERE token=?",
                                          (claim["token"],)).fetchone()[0]
        result = self._post("verify", json.loads(verification))
        self._advance(claim, "receipt_pending", "delivered")
        return result

    def step(self):
        pending = self._pending()
        if pending is not None:
            return self._deliver(pending)
        ticket = self._post("reconcile", {})
        if "recovery" in ticket:
            return ticket
        reference = ticket["reference"]
        capture = {**self.backend.capture(ticket), "sync_ref": reference}
        self.client.request("POST", "/v1/observations", capture)
        command = self._post("claim", {"reference": reference})
        claim = command["claim"]
        if claim is None:
            return command
        preflight = self.backend.preflight(command["intent"])
        with closing(sqlite3.connect(self.path)) as db, db:
            saved = db.execute("INSERT OR IGNORE INTO attempts (token, command_id, phase) VALUES (?,?,?)",
                               (claim["token"], claim["command_id"], "reservation_pending")).rowcount
        if not saved:
            return {"state": "attempt_already_seen"}
        try:
            reserved = self._post("reserve", {**claim, "preflight": preflight, "reference": reference})
        except LinkFailure as error:
            phase = "reservation_not_sent" if error.delivery == "not_sent" else "reservation_unknown"
            self._advance(claim, "reservation_pending", phase)
            raise
        except RemoteProblem as error:
            phase = "reservation_unknown" if error.status >= 500 else "closed"
            self._advance(claim, "reservation_pending", phase)
            raise
        if reserved.get("dispatch_authorized") is not True or reserved.get("state") != "reserved":
            self._advance(claim, "reservation_pending", "closed")
            return reserved
        if not (self._advance(claim, "reservation_pending", "reservation_received")
                and self._advance(claim, "reservation_received", "effect_possible")):
            return {"state": "attempt_already_seen"}
        affected = self.backend.effect(claim["command_id"], command["intent"])
        receipt = {**claim, "affected": affected, "receipt_id": "synthetic-ack-" + claim["command_id"]}
        self._advance(claim, "effect_possible", "receipt_pending", ack=json.dumps(receipt))
        pending = self._pending()
        return self._deliver(pending) if pending is not None else {"state": "receipt_already_delivered"}

    def publish_visibility(self, command_id):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT capture FROM visibility_outbox WHERE command_id=?", (command_id,)).fetchone()
            attempt = db.execute("SELECT token FROM attempts WHERE command_id=? AND phase='delivered'",
                                 (command_id,)).fetchone()
        if attempt is None:
            return {"state": "local_receipt_not_delivered"}
        if row is None:
            ticket = self._post("visibility/start", {"command_id": command_id, "token": attempt[0]})
            capture = {**self.backend.capture(ticket), "sync_ref": ticket["reference"]}
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute("INSERT OR IGNORE INTO visibility_outbox VALUES (?,?)", (command_id, json.dumps(capture)))
                row = db.execute("SELECT capture FROM visibility_outbox WHERE command_id=?", (command_id,)).fetchone()
        capture = json.loads(row[0])
        try:
            self.client.request("POST", "/v1/observations", capture)
            result = self._post("visibility", {"reference": capture["sync_ref"]})
        except RemoteProblem as error:
            if error.code in ("VISIBILITY_CONTESTED", "VISIBILITY_EVIDENCE_INADEQUATE", "VISIBILITY_CAPTURE_REQUIRED",
                              "SYNC_REFERENCE_EXPIRED", "GENERATION_BEHIND", "BATCH_CONFLICT"):
                with closing(sqlite3.connect(self.path)) as db, db:
                    db.execute("DELETE FROM visibility_outbox WHERE command_id=? AND capture=?", (command_id, row[0]))
            raise
        return result
