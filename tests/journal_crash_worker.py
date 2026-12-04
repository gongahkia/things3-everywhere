"""Synthetic subprocess for deliberate journal crash windows."""

from contextlib import closing, contextmanager
import os
from pathlib import Path
import sqlite3
import sys
from unittest.mock import patch

from things3_everywhere.command_intent import CommandContext, CommandIntent, LocalVerification, NativeRecord, Preflight
from things3_everywhere.command_journal import CommandJournal
from things3_everywhere.observation import NativeRef


NOW = 2_000_000_000
DAY = 86_400
LEASE = 30
CONTEXT = CommandContext("fixture-library", "fixture-user")
GRANT = "fixture-grant"
EXECUTOR = "fixture-mac"
TARGET = NativeRef("task", "synthetic-native-01")
PARENT = NativeRef("project", "synthetic-project-01")
INTENT = CommandIntent("update_task", {"title": "New"}, TARGET, PARENT, {"title": "Old"})


def enqueue(journal, key="fixture-command"):
    return journal.submit(CONTEXT, key, INTENT, grant_id=GRANT, expires_at=NOW + 7 * DAY)


def native_record(title="Old"):
    return NativeRecord(TARGET, PARENT, {"title": title, "notes": "Independent notes"}, "none")


def perform_effect(path, command_id):
    # Each attempted effect inserts a row. There is intentionally no uniqueness constraint here.
    with closing(sqlite3.connect(path)) as log, log:
        log.execute("CREATE TABLE IF NOT EXISTS effects (command_id TEXT NOT NULL)")
        log.execute("INSERT INTO effects VALUES (?)", (command_id,))
    return TARGET


def run(directory, crash):
    resuming = crash in ("resume", "resume_after_days")
    now = NOW
    if resuming:
        now += 4 * DAY if crash == "resume_after_days" else LEASE + 1
    journal = CommandJournal(directory / "journal.sqlite", clock=lambda: now)

    def terminate_at(point):
        if point == crash:
            os._exit(86)

    if crash == "before_queue_commit":
        transaction = journal._transaction

        @contextmanager
        def interrupt_uncommitted():
            with transaction() as db:
                yield db
                assert db.execute("SELECT COUNT(*) FROM commands").fetchone()[0] == 1
                terminate_at("before_queue_commit")

        with patch.object(journal, "_transaction", interrupt_uncommitted):
            enqueue(journal)
        raise AssertionError("Queue transaction did not hit its crash point.")

    receipt = enqueue(journal)
    terminate_at("after_queue_commit")
    if crash == "resume_after_days":
        journal.enroll_executor(CONTEXT.library_id, EXECUTOR)
    if resuming:
        journal.recover_expired(CONTEXT.library_id, EXECUTOR)
    claim = journal.claim(CONTEXT.library_id, EXECUTOR, lease_seconds=LEASE)
    if claim is None:
        assert resuming
        return
    assert claim.command_id == receipt.command_id
    terminate_at("after_claim")
    journal.claimed_command(claim)
    proof = Preflight(claim.token, now, native_record())
    terminate_at("before_reservation")
    assert journal.reserve(claim, proof).state == "reserved"
    terminate_at("after_reservation")
    affected = perform_effect(directory / "effects.sqlite", claim.command_id)
    terminate_at("after_side_effect")
    journal.mark_dispatched(claim)
    acknowledgment = {"affected": affected, "receipt_id": "synthetic-ack"}
    terminate_at("before_ack_persistence")
    journal.acknowledge(claim, **acknowledgment)
    terminate_at("after_ack_persistence")
    journal.verify_local(claim, LocalVerification("synthetic-readback", now, native_record("New")))
    terminate_at("before_delivery")
    assert resuming


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
