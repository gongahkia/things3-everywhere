"""Synthetic journal behavior, real SQLite rollback, and process-crash recovery."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest

from things3_everywhere.command_intent import CommandContext, CommandIntent, LocalVerification, Preflight, ReplicaWitness
from things3_everywhere.command_journal import CommandJournal, JournalError
from things3_everywhere.observation import NativeRef

from journal_crash_worker import (
    CONTEXT, DAY, EXECUTOR, GRANT, INTENT, LEASE, NOW, PARENT, TARGET, enqueue, native_record, perform_effect,
)


class CommandJournalTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.path = self.directory / "journal.sqlite"
        self.now = NOW
        self.journal = self.reopen()
        self.journal.register_grant(CONTEXT, GRANT, NOW + 8 * DAY)

    def reopen(self):
        return CommandJournal(self.path, clock=lambda: self.now)

    def enroll(self):
        self.journal.enroll_executor(CONTEXT.library_id, EXECUTOR)

    def get(self, receipt, journal=None):
        return (journal or self.journal).get(CONTEXT, receipt.command_id)

    def submit(self, key="fixture-command", intent=INTENT, expiry=NOW + 7 * DAY):
        return self.journal.submit(CONTEXT, key, intent, grant_id=GRANT, expires_at=expiry)

    def claim(self):
        return self.journal.claim(CONTEXT.library_id, EXECUTOR, lease_seconds=LEASE)

    def recover(self):
        return self.journal.recover_expired(CONTEXT.library_id, EXECUTOR)

    def proof(self, claim, **updates):
        return replace(Preflight(claim.token, self.now, native_record()), **updates)

    def error(self, expected, call, *args, **kwargs):
        with self.assertRaises(JournalError) as caught:
            call(*args, **kwargs)
        self.assertEqual(caught.exception.code, expected)

    def sql(self, statements):
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript(statements)

    def count(self, filename="journal.sqlite", table="commands"):
        path = self.directory / filename
        if not path.exists():
            return 0
        with closing(sqlite3.connect(path)) as db:
            return db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]

    def race(self, *calls):
        gate = Barrier(len(calls))
        def run(action):
            gate.wait(timeout=10)
            try:
                return action(self.reopen())
            except JournalError as error:
                return error.code
        with ThreadPoolExecutor(max_workers=len(calls)) as pool:
            return list(pool.map(run, calls))

    def test_durable_submission_canonical_intent_and_key_scope(self):
        intent = replace(INTENT, changes={"title": "New", "tags": ["one", "two"]},
                         baseline={"title": "Old", "tags": []})
        receipt = self.submit(intent=intent)
        reordered = replace(intent, changes={"tags": ["one", "two"], "title": "New"},
                            baseline={"tags": [], "title": "Old"})
        other = self.reopen()
        self.assertEqual(other.submit(CONTEXT, "fixture-command", reordered, grant_id=GRANT,
                                      expires_at=NOW + 7 * DAY), receipt)
        for changed in (replace(intent, changes={"title": "New", "tags": ["two", "one"]}),
                        replace(intent, parent=None), replace(intent, baseline={"title": "Other", "tags": []})):
            self.error("IDEMPOTENCY_CONFLICT", self.submit, intent=changed)
        self.error("IDEMPOTENCY_CONFLICT", self.submit, intent=intent, expiry=NOW + DAY)
        other.register_grant(CONTEXT, "different-grant", NOW + 8 * DAY)
        self.error("IDEMPOTENCY_CONFLICT", other.submit, CONTEXT, "fixture-command", intent,
                   grant_id="different-grant", expires_at=NOW + 7 * DAY)
        ids = {receipt.command_id, self.submit("independent-key", intent).command_id}
        for context in (CommandContext(CONTEXT.library_id, "different-user"),
                        CommandContext("different-library", CONTEXT.principal_id)):
            other.register_grant(context, GRANT, NOW + 8 * DAY)
            ids.add(other.submit(context, "fixture-command", intent, grant_id=GRANT,
                                 expires_at=NOW + 7 * DAY).command_id)
            self.error("COMMAND_UNKNOWN", other.get, context, receipt.command_id)
        self.assertEqual(len(ids), 4)
        self.assertEqual(self.get(receipt).intent, intent.to_payload())

    def test_concurrent_identical_and_conflicting_submission(self):
        a, b = self.race(enqueue, enqueue)
        self.assertEqual(a, b)
        self.assertEqual(self.count(), 1)
        def different(journal):
            return journal.submit(CONTEXT, "raced", replace(INTENT, changes={"title": "Other"}),
                                  grant_id=GRANT, expires_at=NOW + 7 * DAY)
        results = self.race(lambda j: enqueue(j, "raced"), different)
        self.assertEqual(results.count("IDEMPOTENCY_CONFLICT"), 1)
        self.assertEqual(self.count(), 2)

    def test_concurrent_claim_and_reservation_allow_one_fake_effect(self):
        self.enroll()
        receipt = self.submit()
        self.submit("next")
        self.error("EXECUTOR_NOT_ENROLLED", self.journal.enroll_executor, CONTEXT.library_id, "second-mac")
        def obtain(journal):
            return journal.claim(CONTEXT.library_id, EXECUTOR, lease_seconds=LEASE)
        claims = [result for result in self.race(obtain, obtain) if result is not None]
        claim, = claims
        self.assertEqual(claim.command_id, receipt.command_id)
        def reserve_and_dispatch(journal):
            result = journal.reserve(claim, self.proof(claim))
            if result.state == "reserved":
                perform_effect(self.directory / "effects.sqlite", claim.command_id)
            return result.state
        self.assertCountEqual(self.race(reserve_and_dispatch, reserve_and_dispatch), ["reserved", "INVALID_TRANSITION"])
        self.assertEqual(self.count("effects.sqlite", "effects"), 1)
        self.assertIsNone(self.claim())

    def test_invalid_transitions_and_stale_claim_updates(self):
        self.enroll()
        receipt = self.submit()
        first = self.claim()
        self.assertEqual(self.journal.claimed_command(first).execution_outcome, "undispatched")
        self.error("INVALID_TRANSITION", self.journal.acknowledge, first, TARGET, receipt_id="early")
        self.error("INVALID_TRANSITION", self.journal.mark_dispatched, first)
        self.now += LEASE
        self.error("CLAIM_EXPIRED", self.journal.reserve, first, self.proof(first))
        self.assertEqual(self.recover().state, "queued")
        second = self.claim()
        self.assertNotEqual(first.token, second.token)
        self.error("STALE_CLAIM", self.journal.reserve, first, self.proof(first))
        self.error("PREFLIGHT_NOT_CURRENT", self.journal.reserve, second, self.proof(first))
        self.error("PREFLIGHT_NOT_CURRENT", self.journal.reserve, second, self.proof(second, observed_at=NOW))
        self.assertEqual(self.journal.reserve(second, self.proof(second)).state, "reserved")
        self.error("STALE_CLAIM", self.journal.acknowledge, first, TARGET, receipt_id="stale")
        self.assertEqual(self.get(receipt).retry_eligibility, "reconcile_only")

    def test_expiry_after_reservation_preserves_uncertainty_and_holds_queue(self):
        self.enroll()
        receipt = self.submit(expiry=NOW + 1)
        self.submit("later")
        claim = self.claim()
        self.journal.reserve(claim, self.proof(claim))
        self.now += 2 * LEASE
        recovered = self.recover()
        self.assertEqual((recovered.state, recovered.execution_outcome, recovered.verification_status),
                         ("uncertain", "possibly_dispatched", "unverified"))
        self.assertIsNone(self.claim())
        self.error("INVALID_TRANSITION", self.journal.reserve, claim, self.proof(claim))
        self.error("ACKNOWLEDGMENT_REQUIRED", self.journal.verify_local,
                   claim, LocalVerification("already-matches", self.now, native_record("New")))
        result = self.journal.acknowledge(claim, TARGET, receipt_id="recovered-late")
        self.assertEqual((result.state, result.execution_outcome), ("uncertain", "acknowledged"))
        verified = self.journal.verify_local(claim, LocalVerification("exact-observation", self.now, native_record("New")))
        self.assertEqual(verified.state, "verified")
        self.assertEqual(self.get(receipt).acknowledgment["affected"]["native_id"], TARGET.native_id)
        self.assertIsNotNone(self.claim())

    def test_stale_intent_preconditions_and_independent_edits(self):
        self.enroll()
        cases = (
            (None, "conflicted", "target_missing_or_changed"),
            (replace(native_record(), ref=NativeRef("task", "different-id")), "conflicted", "target_missing_or_changed"),
            (native_record("Renamed on another device"), "conflicted", "baseline_changed_or_unavailable"),
            (replace(native_record(), fields={"notes": "title unavailable"}), "conflicted", "baseline_changed_or_unavailable"),
            (replace(native_record(), parent=None), "conflicted", "parent_changed"),
            (replace(native_record(), recurrence="unknown"), "rejected", "recurrence_unsafe"),
            (native_record("New"), "already_satisfied", "observed_postcondition"),
        )
        for index, (native, state, reason) in enumerate(cases):
            with self.subTest(state=state, reason=reason):
                self.submit(f"case-{index}")
                claim = self.claim()
                record = self.journal.reserve(claim, self.proof(claim, target=native))
                self.assertEqual((record.state, record.reason), (state, reason))
                self.assertIsNone(record.reserved_at)
                self.assertEqual(record.verification_status, "unverified")
                self.assertEqual(record.retry_eligibility, "closed")
        self.submit("safe-independent-rename", replace(INTENT, changes={"notes": "Wanted"},
                                                      baseline={"notes": "Independent notes"}))
        claim = self.claim()
        self.assertEqual(self.journal.reserve(claim, self.proof(claim, target=native_record("Renamed"))).state, "reserved")

    def test_creation_destination_precondition_and_exact_readback(self):
        self.enroll()
        intent = CommandIntent("create_task", {"title": "New"}, None, PARENT, {})
        self.submit("changed", intent)
        first = self.claim()
        self.assertEqual(self.journal.reserve(first, self.proof(first, destination=None,
                                                               destination_eligible=True)).state, "conflicted")
        self.submit("valid", intent)
        claim = self.claim()
        proof = Preflight(claim.token, self.now, destination=PARENT, destination_eligible=True)
        self.assertEqual(self.journal.reserve(claim, proof).state, "reserved")
        self.assertEqual(self.journal.acknowledge(claim, TARGET, receipt_id="create").state, "acknowledged")
        verification = LocalVerification("create-written", self.now, native_record("New"))
        self.assertEqual(self.journal.verify_local(claim, verification).state, "verified")

    def test_completion_checks_its_open_baseline(self):
        self.enroll()
        self.submit("complete", CommandIntent("complete_task", {"status": "completed"}, TARGET, PARENT, {"status": "open"}))
        claim = self.claim()
        canceled = replace(native_record(), fields={"status": "canceled"})
        self.assertEqual(self.journal.reserve(claim, self.proof(claim, target=canceled)).state, "conflicted")

    def test_multi_day_offline_restart_replay_and_expiry(self):
        eligible = self.submit("long")
        expired = self.submit("short", expiry=NOW + DAY)
        revoked_context = CommandContext(CONTEXT.library_id, "revocable")
        self.journal.register_grant(revoked_context, GRANT, NOW + 8 * DAY)
        self.journal.submit(revoked_context, "revoked", INTENT, grant_id=GRANT, expires_at=NOW + 7 * DAY)
        self.journal.register_grant(revoked_context, "short-grant", NOW + DAY)
        self.journal.submit(revoked_context, "grant-expired", INTENT, grant_id="short-grant", expires_at=NOW + 7 * DAY)
        self.submit("changed-while-offline")
        self.error("EXECUTOR_NOT_ENROLLED", self.claim)
        self.now += 4 * DAY
        self.journal = self.reopen()
        self.assertEqual(self.submit("long"), eligible)
        self.assertEqual(self.submit("short", expiry=NOW + DAY), expired)
        self.journal.revoke_grant(revoked_context, GRANT)
        self.enroll()
        claim = self.claim()
        self.assertEqual(claim.command_id, eligible.command_id)
        self.journal.reserve(claim, self.proof(claim))
        self.journal.acknowledge(claim, TARGET, receipt_id="return")
        self.journal.verify_local(claim, LocalVerification("readback", self.now, native_record("New")))
        for state, reason, target in (
            ("expired", "command_expired", native_record()),
            ("rejected", "authorization_unavailable", native_record()),
            ("expired", "authorization_expired", native_record()),
            ("conflicted", "baseline_changed_or_unavailable", native_record("External edit")),
        ):
            claim = self.claim()
            record = self.journal.reserve(claim, self.proof(claim, target=target))
            self.assertEqual((record.state, record.reason), (state, reason))
        self.assertIsNone(self.claim())

    def test_result_replay_preserves_exact_recovery_id_and_monotonic_state(self):
        self.enroll()
        receipt = self.submit()
        claim = self.claim()
        self.journal.reserve(claim, self.proof(claim))
        dispatched = self.journal.mark_dispatched(claim)
        self.assertEqual(dispatched.execution_outcome, "dispatch_observed")
        self.assertEqual(dispatched.verification_status, "unverified")
        ack = self.journal.acknowledge(claim, TARGET, receipt_id="ack-1")
        self.assertEqual(ack.state, "acknowledged")
        self.assertEqual(ack.acknowledgment["affected"]["native_id"], TARGET.native_id)
        self.error("RESULT_CONFLICT", self.journal.acknowledge, claim, TARGET, receipt_id="different")
        self.error("VERIFICATION_MISMATCH", self.journal.verify_local,
                   claim, LocalVerification("readback", self.now, native_record()))
        proof = LocalVerification("readback", self.now, native_record("New"))
        verified = self.journal.verify_local(claim, proof)
        self.assertEqual(verified.verification_status, "locally_verified")
        self.assertEqual(self.journal.acknowledge(claim, TARGET, receipt_id="ack-1"), verified)
        self.assertEqual(self.journal.mark_dispatched(claim), verified)
        self.assertEqual(self.journal.verify_local(claim, proof), verified)
        self.assertEqual(self.submit(), receipt)
        self.assertIsNone(self.claim())

    def test_mismatched_recovery_id_survives_unverified(self):
        self.enroll()
        receipt = self.submit()
        claim = self.claim()
        self.journal.reserve(claim, self.proof(claim))
        unexpected = NativeRef("task", "unexpected-native-id")
        self.journal.acknowledge(claim, unexpected, receipt_id="wrong-item")
        self.error("VERIFICATION_MISMATCH", self.journal.verify_local, claim,
                   LocalVerification("readback", self.now, replace(native_record("New"), ref=unexpected)))
        self.now += LEASE
        self.assertEqual(self.recover().state, "uncertain")
        self.assertEqual(self.get(receipt).acknowledgment["affected"]["native_id"], unexpected.native_id)

    def test_replica_visibility_requires_subsequent_matching_witness(self):
        self.enroll()
        receipt = self.submit()
        claim = self.claim()
        self.journal.reserve(claim, self.proof(claim))
        self.journal.acknowledge(claim, TARGET, receipt_id="ack")
        witness = ReplicaWitness(claim.command_id, CONTEXT.library_id, "verified-1", "observation-1",
                                 10, NOW + 1, native_record("New"), True, False)
        self.error("INVALID_TRANSITION", self.journal.publish_visibility, witness)
        verification = LocalVerification("verified-1", NOW, native_record("New"))
        self.journal.verify_local(claim, verification)
        self.now += 2
        for invalid in (
            {"observed_at": NOW, "revision": 99}, {"observed_at": self.now + 1},
            {"revision": 0}, {"library_id": "wrong"}, {"verification_id": "wrong"},
            {"complete": False}, {"conflicted": True}, {"record": native_record("Wrong value")},
            {"record": replace(native_record("New"), parent=None)},
            {"record": replace(native_record("New"), ref=NativeRef("task", "wrong-item"))},
        ):
            with self.subTest(invalid=invalid):
                self.error("VISIBILITY_UNPROVEN", self.journal.publish_visibility, replace(witness, **invalid))
        self.assertEqual(self.get(receipt).verification_status, "locally_verified")
        visible = self.journal.publish_visibility(witness)
        self.assertEqual(visible.visibility["revision"], 10)
        self.assertEqual(visible.verification_status, "replica_visible")
        self.assertEqual(self.reopen().publish_visibility(witness), visible)
        self.assertEqual(self.journal.verify_local(claim, verification), visible)
        self.error("RESULT_CONFLICT", self.journal.publish_visibility, replace(witness, revision=11))

    def test_real_sql_fault_rolls_back_queue_and_reservation(self):
        self.sql("""
            CREATE TABLE absent_parent (id INTEGER PRIMARY KEY);
            CREATE TABLE checked_at_commit (id INTEGER REFERENCES absent_parent DEFERRABLE INITIALLY DEFERRED);
            CREATE TRIGGER fail_queue AFTER INSERT ON commands
            BEGIN INSERT INTO checked_at_commit VALUES (1); END;
        """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.submit()
        self.assertEqual(self.count(), 0)
        self.sql("DROP TRIGGER fail_queue;")
        receipt = self.submit()
        self.enroll()
        claim = self.claim()
        self.sql("""
            CREATE TRIGGER fail_reserve AFTER UPDATE OF reserved_at ON commands
            BEGIN INSERT INTO checked_at_commit VALUES (1); END;
        """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.journal.reserve(claim, self.proof(claim))
        self.assertIsNone(self.get(receipt, self.reopen()).reserved_at)
        self.assertEqual(self.get(receipt).state, "claimed")
        self.assertEqual(self.count(), 1)
        self.sql("DROP TRIGGER fail_reserve;")
        self.assertEqual(self.journal.reserve(claim, self.proof(claim)).state, "reserved")

    def test_acknowledgment_commit_failure_holds_command_after_fake_effect(self):
        self.enroll()
        receipt = self.submit()
        claim = self.claim()
        self.journal.reserve(claim, self.proof(claim))
        affected = perform_effect(self.directory / "effects.sqlite", claim.command_id)
        self.journal.mark_dispatched(claim)
        self.sql("""
            CREATE TABLE absent_ack_parent (id INTEGER PRIMARY KEY);
            CREATE TABLE ack_checked (id INTEGER REFERENCES absent_ack_parent DEFERRABLE INITIALLY DEFERRED);
            CREATE TRIGGER fail_ack AFTER UPDATE OF acknowledgment ON commands
            BEGIN INSERT INTO ack_checked VALUES (1); END;
        """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.journal.acknowledge(claim, affected, receipt_id="correlated-result")
        self.journal = self.reopen()
        self.assertIsNone(self.get(receipt).acknowledgment)
        self.assertEqual(self.get(receipt).state, "dispatched")
        self.now += LEASE
        self.assertEqual(self.recover().state, "uncertain")
        self.assertIsNone(self.claim())
        self.sql("DROP TRIGGER fail_ack;")
        self.journal.acknowledge(claim, affected, receipt_id="correlated-result")
        self.journal.verify_local(claim, LocalVerification("readback", self.now, native_record("New")))
        self.assertEqual(self.count("effects.sqlite", "effects"), 1)

    def test_subprocess_crash_windows_never_double_dispatch(self):
        points = (
            ("before_queue_commit", "no_command", 0, "verified", 1),
            ("after_queue_commit", "queued", 0, "verified", 1),
            ("after_claim", "claimed", 0, "verified", 1),
            ("before_reservation", "claimed", 0, "verified", 1),
            ("after_reservation", "reserved", 0, "uncertain", 0),
            ("after_side_effect", "reserved", 1, "uncertain", 1),
            ("before_ack_persistence", "dispatched", 1, "uncertain", 1),
            ("after_ack_persistence", "acknowledged", 1, "uncertain", 1),
            ("before_delivery", "verified", 1, "verified", 1),
        )
        script = Path(__file__).with_name("journal_crash_worker.py")
        source = script.parent.parent / "src"
        for point, initial_state, initial_effects, final_state, final_effects in points:
            with self.subTest(point=point), TemporaryDirectory() as working:
                directory = Path(working)
                journal = CommandJournal(directory / "journal.sqlite", clock=lambda: NOW)
                journal.register_grant(CONTEXT, GRANT, NOW + 8 * DAY)
                offline_submission = point == "after_queue_commit"
                if not offline_submission:
                    journal.enroll_executor(CONTEXT.library_id, EXECUTOR)

                def run(stage, exit_code):
                    process = subprocess.run([sys.executable, "-S", str(script), working, stage],
                                             capture_output=True, text=True, timeout=15,
                                             env={**os.environ, "PYTHONPATH": str(source)})
                    self.assertEqual(process.returncode, exit_code, process.stderr)

                def effects():
                    path = directory / "effects.sqlite"
                    if not path.exists():
                        return 0
                    with closing(sqlite3.connect(path)) as log:
                        return log.execute("SELECT COUNT(*) FROM effects").fetchone()[0]

                run(point, 86)
                self.assertEqual(effects(), initial_effects)
                if initial_state == "no_command":
                    with closing(sqlite3.connect(directory / "journal.sqlite")) as db:
                        self.assertEqual(db.execute("SELECT COUNT(*) FROM commands").fetchone()[0], 0)
                else:
                    receipt = enqueue(journal)
                    self.assertEqual(self.get(receipt, journal).state, initial_state)
                resume = "resume_after_days" if offline_submission else "resume"
                run(resume, 0)
                run(resume, 0)
                self.assertEqual(effects(), final_effects)
                record = self.get(enqueue(journal), journal)
                self.assertEqual(record.state, final_state)
                if point in ("after_ack_persistence", "before_delivery"):
                    self.assertEqual(record.acknowledgment["affected"]["native_id"], TARGET.native_id)
                if final_state == "uncertain":
                    self.assertEqual(record.retry_eligibility, "reconcile_only")
