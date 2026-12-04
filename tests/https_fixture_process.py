"""Isolated server and fake-agent processes for the M5A network tests."""

import json
import os
from pathlib import Path
import sqlite3
import sys
from time import monotonic, sleep

from things3_everywhere.command_journal import CommandJournal
from things3_everywhere.ingestion import IngestionStore
from things3_everywhere.loopback_credentials import CredentialStore
from things3_everywhere.loopback_https import LoopbackService, Routes
from things3_everywhere.outbound_agent import LinkFailure, LoopbackClient, RemoteProblem, SyntheticAgent
from things3_everywhere.replica_sync import RECONNECT_LIMIT


def serve(root, wrong_certificate=False):
    clock = lambda: int((root / "clock").read_text())
    journal = CommandJournal(root / "journal.sqlite", clock=clock)
    record_visibility = journal.record_correlated_visibility
    def crash_before_visibility(*args):
        try:
            (root / "crash-before-visibility").unlink()
        except FileNotFoundError:
            return record_visibility(*args)
        os._exit(86)
    journal.record_correlated_visibility = crash_before_visibility
    routes = Routes(CredentialStore(root / "credentials.sqlite"), IngestionStore(root / "replica.sqlite"),
                    journal, clock=clock)
    fault_file = root / "drop"
    def drop(path, status):
        try:
            if status < 300 and fault_file.read_text() == path:
                fault_file.unlink()
                return True
        except FileNotFoundError:
            pass
        return False

    prefix = "wrong" if wrong_certificate else "loopback"
    with LoopbackService(routes, certfile=root / (prefix + ".pem"), keyfile=root / (prefix + ".key"),
                         drop_reply=drop) as service:
        print(service.server_port, flush=True)
        service.serve_forever()


class FakeBackend:
    def __init__(self, root, mode):
        self.root, self.mode = root, mode

    def preflight(self, intent):
        if self.mode == "pause_preflight":
            self._pause("preflight")
        return {"target": self.readback(intent["target"])}

    def capture(self, ticket):
        target = ticket["target"]
        if target is None:
            records = json.loads((self.root / "native-records.json").read_text())
            selected = [self.readback(row["ref"]) for row in records]
            filters, limit = {}, RECONNECT_LIMIT
        else:
            selected = [self.readback(target)]
            filters, limit = {"native_id": target["native_id"]}, 2
        entities = []
        for row in selected[:limit]:
            if row is None:
                continue
            values = {"status": "open", "deadline": None, **row["fields"], "parent": row["parent"]}
            entities.append({**row["ref"], "fields": {key: {"state": "observed", "value": value}
                                                       for key, value in values.items()}})
        scope = {"kind": "task", "filters": filters, "coverage": "complete",
                 "requested_limit": limit, "returned_count": len(entities)}
        if len(entities) == limit:
            scope.update(coverage="incomplete", reason="fixture_cap")
        return {"version": 1, "generation": ticket["generation"], "scope": scope, "entities": entities}

    def _pause(self, name):
        (self.root / (name + "-ready")).touch()
        deadline = monotonic() + 10
        while not (self.root / (name + "-release")).exists():
            if monotonic() >= deadline:
                raise TimeoutError("Fixture pause timed out.")
            sleep(0.02)

    def effect(self, command_id, intent):
        # This table has no uniqueness constraint: duplicate effects would be counted.
        record = {"ref": intent["target"], "parent": intent["parent"], "fields": intent["changes"],
                  "recurrence": "none"}
        with sqlite3.connect(self.root / "effects.sqlite") as db:
            db.execute("CREATE TABLE IF NOT EXISTS effects (command_id TEXT NOT NULL, record TEXT NOT NULL)")
            db.execute("INSERT INTO effects VALUES (?,?)", (command_id, json.dumps(record)))
        if self.mode == "pause_effect":
            self._pause("effect")
        return record["ref"]

    def readback(self, affected):
        if affected is None:
            return None
        records = json.loads((self.root / "native-records.json").read_text())
        record = next((row for row in records if row["ref"] == affected), None)
        if record is not None and (self.root / "effects.sqlite").exists():
            with sqlite3.connect(self.root / "effects.sqlite") as db:
                rows = db.execute("SELECT record FROM effects ORDER BY rowid").fetchall()
            for row in rows:
                effect = json.loads(row[0])
                if effect["ref"] == affected:
                    record["fields"].update(effect["fields"])
        return record


def agent(root, mode):
    config = json.loads((root / "agent.json").read_text())
    client = LoopbackClient(config["port"], config["token"], ca_file=root / "loopback.pem")
    worker = SyntheticAgent(client, root / "outbox.sqlite", FakeBackend(root, mode))
    try:
        result = worker.publish_visibility(mode.split("=", 1)[1]) if mode.startswith("visibility=") else worker.step()
    except RemoteProblem as error:
        result = {"code": error.code, "status": error.status}
    except LinkFailure as error:
        result = {"delivery": error.delivery}
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    root = Path(sys.argv[2])
    mode = sys.argv[3] if len(sys.argv) > 3 else ""
    if sys.argv[1] == "serve":
        serve(root, mode == "wrong_certificate")
    else:
        agent(root, mode)
