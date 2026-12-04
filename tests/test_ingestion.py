"""Transactional ingestion with synthetic payloads and disposable replica databases."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier, Event
import unittest
from unittest.mock import patch

from things3_everywhere import ingestion
from things3_everywhere.ingestion import IngestionError, IngestionStore
from things3_everywhere.observation import LogicalEntityID, NativeRef, ObservationSource, SourceEntityID, VerifiedAlias

from test_observation import KEY, LIBRARY, PHONE, observed, row


MAC = ObservationSource(LIBRARY, "mac", "mac-1")
PHONE_SOURCE = ObservationSource(LIBRARY, PHONE["source_id"], PHONE["epoch"])
LOGICAL = LogicalEntityID(LIBRARY, "task", "verified-task")


def payload(source, generation, *entities, reason="sample", coverage="incomplete", **scope):
    return {
        "version": 1, "library_id": source.library_id, "source_id": source.source_id, "epoch": source.epoch,
        "generation": generation, "producer_kind": "synthetic",
        "scope": {"kind": None, "filters": {}, "returned_count": len(entities),
                  "coverage": coverage, **({"reason": reason} if coverage != "complete" else {}), **scope},
        "entities": list(entities),
    }


def task(**fields):
    return row("task", KEY.native_id, **fields)


class IngestionTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.path = Path(directory) / "replica.sqlite"
        self.store = IngestionStore(self.path)
        self.store.enroll(MAC)
        self.store.enroll(PHONE_SOURCE)

    def alias(self, source, ref=KEY, logical=LOGICAL, evidence="verified-fixture"):
        return VerifiedAlias(SourceEntityID(source, ref), logical, evidence)

    def pair(self, store=None):
        store = store or self.store
        for source in (MAC, PHONE_SOURCE):
            store.register_alias(self.alias(source))

    def error(self, code, action, *args, **kwargs):
        with self.assertRaises(IngestionError) as caught:
            action(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)
        return caught.exception.details

    def snapshot(self):
        return self.store.snapshot(LIBRARY)

    def fields(self):
        return self.snapshot().entities[0].fields

    def counts(self):
        with closing(sqlite3.connect(self.path)) as db:
            return {table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                    for table in ("batches", "receipts", "replica_entities", "source_entities", "field_observations")}

    def sql(self, code):
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript(code)

    def test_verified_identity_and_equal_values_deduplicate_with_provenance(self):
        self.pair()
        phone = deepcopy(PHONE)
        self.store.ingest(phone, library_id=LIBRARY)
        receipt = self.store.ingest(payload(MAC, 1, task(title="Synthetic observation", status="open")))
        self.assertEqual(receipt.revision, 2)
        entity, = self.snapshot().entities
        self.assertEqual(entity.identity, LOGICAL)
        self.assertEqual(entity.coherence, "supported_together")
        group, = entity.fields["title"]["candidates"]
        self.assertEqual(group["value"], "Synthetic observation")
        self.assertEqual({item["source_id"] for item in group["evidence"]}, {MAC.source_id, PHONE_SOURCE.source_id})
        self.assertEqual(self.counts()["replica_entities"], 1)
        self.assertEqual(self.counts()["source_entities"], 2)

    def test_unverified_source_kind_and_same_title_do_not_merge(self):
        self.store.ingest(PHONE, library_id=LIBRARY)
        self.store.ingest(payload(MAC, 1, task(title="Synthetic observation"),
                                  row("tag", KEY.native_id, title="Synthetic observation"),
                                  row("task", "another", title="Synthetic observation")))
        self.assertEqual({entity.identity for entity in self.snapshot().entities},
                         {SourceEntityID(PHONE_SOURCE, KEY), SourceEntityID(MAC, KEY),
                          SourceEntityID(MAC, NativeRef("tag", KEY.native_id)),
                          SourceEntityID(MAC, NativeRef("task", "another"))})
        self.error("ALIAS_CONFLICT", self.store.register_alias, self.alias(MAC))
        self.assertEqual(len(self.snapshot().entities), 4)

    def test_alias_conflicts_and_no_speculative_entity_publication(self):
        self.pair()
        self.store.register_alias(self.alias(MAC))
        self.assertEqual(self.snapshot().entities, ())
        self.error("ALIAS_CONFLICT", self.store.register_alias,
                   self.alias(MAC, logical=LogicalEntityID(LIBRARY, "task", "other")))
        self.error("ALIAS_CONFLICT", self.store.register_alias, self.alias(MAC, NativeRef("task", "other")))
        self.error("ALIAS_CONFLICT", self.store.register_alias, self.alias(MAC, evidence="other-proof"))
        self.assertEqual(self.counts()["replica_entities"], 1)

    def test_restart_after_lost_receipt_replays_canonical_identity(self):
        first = payload(MAC, 1, task(deadline=None, checklist=["1", "2"]), row("tag", "tag", title="tag"))
        first.update(observed_at="2032-01-01T00:00:00Z")
        original_receipt = self.store.ingest(first)
        before = self.counts()
        retry = deepcopy(first)
        retry["observed_at"] = "2032-01-01T00:00:00+00:00"
        retry["entities"].reverse()
        del retry["library_id"]
        restarted = IngestionStore(self.path)
        self.assertEqual(restarted.ingest(retry, library_id=LIBRARY), original_receipt)
        self.assertEqual(restarted.snapshot(LIBRARY).revision, 1)
        self.assertEqual(self.counts(), before)

    def test_reused_identity_detects_all_semantically_significant_changes(self):
        raw = payload(MAC, 1, task(title="Original", deadline=None, checklist=["1", "2"]))
        receipt = self.store.ingest(raw)
        variants = (
            {"title": observed("Changed")}, {"deadline": {"state": "unavailable"}},
            {"checklist": observed(["2", "1"])}, {"deadline": {"state": "not_requested"}},
        )
        for changes in variants:
            different = deepcopy(raw)
            different["entities"][0]["fields"].update(changes)
            with self.subTest(changes=changes):
                self.error("BATCH_CONFLICT", self.store.ingest, different)
        omitted = deepcopy(raw)
        del omitted["entities"][0]["fields"]["deadline"]
        self.error("BATCH_CONFLICT", self.store.ingest, omitted)
        self.error("BATCH_CONFLICT", self.store.ingest, {**raw, "scope": {**raw["scope"], "reason": "capped"}})
        self.error("BATCH_CONFLICT", self.store.ingest, {**raw, "scope": {"kind": "task", "filters": {},
                                                                         "returned_count": 1, "coverage": "complete"}})
        self.assertEqual(self.store.ingest(raw), receipt)
        self.assertEqual(self.snapshot().revision, 1)

    def test_stale_mac_conflicts_with_days_of_phone_updates_without_winner(self):
        self.pair()
        modification_time = "2032-01-01T00:00:00Z"
        self.store.ingest(payload(MAC, 1, task(title="Old", status="open", deadline="2032-01-10")))
        for generation, title in enumerate(("Phone Monday", "Phone Tuesday", "Phone Wednesday"), start=1):
            fresh = payload(PHONE_SOURCE, generation,
                            task(title=title, status="completed", deadline=None, native_modified_at=modification_time))
            self.store.ingest({**fresh, "observed_at": f"2032-01-0{generation + 2}T00:00:00Z"})
        stale = payload(MAC, 2, task(title="Old", status="open", deadline="2032-01-10",
                                    native_modified_at=modification_time))
        self.store.ingest({**stale, "observed_at": "2032-01-07T00:00:00Z"})
        entity, = self.snapshot().entities
        self.assertEqual(entity.coherence, "conflicted")
        for field, expected in {"title": {"Old", "Phone Wednesday"}, "status": {"open", "completed"},
                                "deadline": {None, "2032-01-10"}}.items():
            self.assertEqual(entity.fields[field]["state"], "conflicted")
            self.assertEqual({item["value"] for item in entity.fields[field]["candidates"]}, expected)
        self.store.ingest(payload(PHONE_SOURCE, 4, task(title="Phone Wednesday")))
        self.assertEqual(self.fields()["title"]["state"], "conflicted")
        self.store.ingest(payload(MAC, 3, task(title="Phone Wednesday", status="completed", deadline=None)))
        self.assertEqual(self.fields()["title"]["state"], "observed")
        self.assertEqual(len(self.fields()["title"]["candidates"][0]["evidence"]), 2)
        self.assertEqual(self.store.recorded_payload(MAC, 2)["entities"][0]["fields"]["title"]["value"], "Old")

    def test_conflicts_are_independent_of_cross_source_arrival_order(self):
        self.pair()
        with TemporaryDirectory() as directory:
            other = IngestionStore(Path(directory) / "reversed.sqlite")
            other.enroll(MAC)
            other.enroll(PHONE_SOURCE)
            self.pair(other)
            deliveries = [payload(MAC, 5, task(title="Mac", status="completed")),
                          payload(PHONE_SOURCE, 1, task(title="Phone", status="open"))]
            for raw in deliveries:
                self.store.ingest(raw)
            for raw in reversed(deliveries):
                other.ingest(raw)
            def semantic_evidence(snapshot):
                fields = deepcopy(snapshot.entities[0].fields)
                for field in fields.values():
                    for group in field["candidates"]:
                        for evidence in group["evidence"]:
                            del evidence["batch_id"]
                return fields
            self.assertEqual(semantic_evidence(self.snapshot()), semantic_evidence(other.snapshot(LIBRARY)))

    def test_unavailable_and_omission_preserve_earlier_observations_and_rich_fields(self):
        self.pair()
        mac_first = payload(MAC, 1, task(deadline="2032-01-01", checklist=["One", "Two"],
                                       recurrence_role="repeating_template", template=None))
        self.store.ingest(mac_first)
        phone_row = task(title="Phone")
        phone_row["fields"]["deadline"] = {"state": "unavailable", "reason": "unsupported"}
        self.store.ingest(payload(PHONE_SOURCE, 1, phone_row))
        self.store.ingest(payload(MAC, 2, task(status="completed")))
        entity, = self.snapshot().entities
        deadline = entity.fields["deadline"]
        self.assertEqual(entity.coherence, "mixed_evidence")
        self.assertEqual(deadline["candidates"][0]["value"], "2032-01-01")
        self.assertEqual(deadline["candidates"][0]["evidence"][0]["generation"], 1)
        self.assertEqual(deadline["non_observed"][0]["state"], "unavailable")
        rich = self.store.recorded_payload(MAC, 1)["entities"][0]["fields"]
        self.assertEqual(rich["checklist"]["value"], ["One", "Two"])
        self.assertEqual(rich["recurrence_role"]["value"], "repeating_template")
        mac_unavailable = task()
        mac_unavailable["fields"]["deadline"] = {"state": "unavailable"}
        self.store.ingest(payload(MAC, 3, mac_unavailable))
        self.assertEqual(self.fields()["deadline"]["state"], "observed")
        self.assertEqual(len(self.fields()["deadline"]["non_observed"]), 2)
        self.store.ingest(payload(PHONE_SOURCE, 2, task(deadline=None)))
        self.assertEqual(self.fields()["deadline"]["state"], "conflicted")
        self.assertEqual({group["value"] for group in self.fields()["deadline"]["candidates"]},
                         {None, "2032-01-01"})
        self.store.ingest(payload(MAC, 4, task(deadline=None)))
        self.assertIsNone(self.fields()["deadline"]["candidates"][0]["value"])
        self.assertEqual(self.fields()["deadline"]["state"], "observed")

    def test_gap_and_delayed_disjoint_observation_keep_diagnostics(self):
        first = payload(MAC, 1, task(title="First"))
        original = self.store.ingest(first)
        third = self.store.ingest(payload(MAC, 3, task(title="Third")))
        self.assertEqual(third.previous_generation, 1)
        self.assertEqual(third.revision, 2)
        second = payload(MAC, 2, row("tag", "unseen", title="Disjoint"), kind="tag")
        diagnostics = self.error("GENERATION_BEHIND", self.store.ingest, second)
        self.assertEqual(diagnostics, {"generation": 2, "checkpoint": 3, "scope": second["scope"]})
        self.assertIsNone(self.store.recorded_payload(MAC, 2))
        self.assertEqual(self.store.ingest(first), original)
        self.assertEqual(self.fields()["title"]["candidates"][0]["value"], "Third")
        self.assertEqual(self.store.checkpoint(MAC), 3)

    def test_epoch_reset_keeps_replay_and_sources_separate_until_explicitly_mapped(self):
        old = payload(MAC, 4, task(title="Old epoch"))
        old_receipt = self.store.ingest(old)
        self.error("SOURCE_ALREADY_ENROLLED", self.store.enroll, ObservationSource(LIBRARY, "mac", "claim"))
        new_source = self.store.reset_epoch(MAC, "mac-2")
        self.error("EPOCH_ALREADY_USED", self.store.reset_epoch, new_source, MAC.epoch)
        self.error("RETIRED_EPOCH", self.store.ingest, payload(MAC, 5, task(title="Delayed")))
        self.error("BATCH_CONFLICT", self.store.ingest, payload(MAC, 4, task(title="Different")))
        self.assertEqual(self.store.ingest(old), old_receipt)
        self.assertEqual(self.store.checkpoint(new_source), 0)
        self.store.ingest(payload(new_source, 1, task(title="New epoch")))
        self.assertEqual({entity.identity for entity in self.snapshot().entities},
                         {SourceEntityID(MAC, KEY), SourceEntityID(new_source, KEY)})
        self.assertEqual(self.store.checkpoint(MAC), 4)

    def test_verified_new_epoch_advances_same_source_fields_only_when_observed(self):
        self.pair()
        self.store.ingest(payload(MAC, 8, task(title="Before reset", status="open")))
        self.store.ingest(payload(PHONE_SOURCE, 8, task(title="Phone")))
        new_source = self.store.reset_epoch(MAC, "mac-2")
        self.store.register_alias(self.alias(new_source))
        self.store.ingest(payload(new_source, 1, task(status="completed")))
        self.assertEqual(self.fields()["title"]["state"], "conflicted")
        self.store.ingest(payload(new_source, 2, task(title="Phone")))
        self.assertEqual(self.fields()["title"]["state"], "observed")
        self.assertEqual({item["epoch"] for item in self.fields()["title"]["candidates"][0]["evidence"]},
                         {new_source.epoch, PHONE_SOURCE.epoch})

    def test_capped_filtered_failed_and_empty_batches_never_delete(self):
        self.store.ingest(payload(PHONE_SOURCE, 1, task(title="Finished", status="completed")))
        for generation, cap in ((2, 1), (3, 500)):
            open_rows = [row("task", f"open-{i}", status="open") for i in range(cap)]
            raw = payload(PHONE_SOURCE, generation, *open_rows, kind="task", reason="capped",
                          filters={"status": "open"}, requested_limit=cap)
            self.store.ingest({**raw, "producer_kind": "shortcuts"})
        self.store.ingest(payload(PHONE_SOURCE, 4, kind="task", coverage="complete", filters={"status": "open"}))
        failed = payload(PHONE_SOURCE, 5, coverage="failed", reason="phone-offline")
        receipt = self.store.ingest(failed)
        self.assertEqual(receipt.outcome, "failed")
        self.assertIsNone(receipt.revision)
        self.assertEqual(self.store.ingest(failed), receipt)
        self.assertEqual(self.store.checkpoint(PHONE_SOURCE), 4)
        self.assertEqual(self.snapshot().revision, 4)
        finished = next(entity for entity in self.snapshot().entities if entity.identity.ref == KEY)
        self.assertEqual(finished.fields["status"]["candidates"][0]["value"], "completed")
        new = self.store.ingest(payload(PHONE_SOURCE, 6, kind="task"))
        self.assertEqual(new.previous_generation, 4)
        self.assertEqual(self.store.recorded_payload(PHONE_SOURCE, 3)["scope"]["requested_limit"], 500)

    def concurrent_ingest(self, *deliveries):
        gate = Barrier(len(deliveries))
        def submit(raw):
            store = IngestionStore(self.path)
            gate.wait(timeout=10)
            try:
                return store.ingest(raw)
            except IngestionError as error:
                return error.code
        with ThreadPoolExecutor(max_workers=len(deliveries)) as pool:
            return list(pool.map(submit, deliveries))

    def test_concurrent_duplicate_uses_one_batch_revision_and_receipt(self):
        self.pair()
        raw = payload(MAC, 1, task(title="Identical"))
        first, second = self.concurrent_ingest(raw, raw)
        self.assertEqual(first, second)
        self.assertEqual(first.revision, 1)
        self.assertEqual(self.counts(), {"batches": 1, "receipts": 1, "replica_entities": 1,
                                         "source_entities": 2, "field_observations": 1})

    def test_concurrent_conflicting_reuse_has_one_winner_and_one_rejection(self):
        original = payload(MAC, 1, task(title="First"))
        changed = payload(MAC, 1, task(title="Second"))
        results = self.concurrent_ingest(original, changed)
        self.assertEqual(results.count("BATCH_CONFLICT"), 1)
        winner = original if results[1] == "BATCH_CONFLICT" else changed
        self.assertEqual(self.store.recorded_payload(MAC, 1), winner)
        self.assertEqual(self.snapshot().revision, 1)
        self.assertEqual(self.counts()["receipts"], 1)

    def test_concurrent_independent_sources_publish_two_revisions_and_conflict(self):
        self.pair()
        results = self.concurrent_ingest(payload(MAC, 1, task(title="First")),
                                         payload(PHONE_SOURCE, 1, task(title="Second")))
        self.assertEqual({receipt.revision for receipt in results}, {1, 2})
        self.assertEqual(self.fields()["title"]["state"], "conflicted")
        self.assertEqual(self.counts()["replica_entities"], 1)

    def test_reader_sees_old_snapshot_while_writer_has_uncommitted_observations(self):
        self.store.ingest(payload(MAC, 1, task(title="Committed")))
        old = self.snapshot()
        writer_staged = Event()
        reader_finished = Event()
        original = ingestion._projection
        def pause_projection(*args):
            writer_staged.set()
            self.assertTrue(reader_finished.wait(timeout=10))
            return original(*args)
        with patch.object(ingestion, "_projection", side_effect=pause_projection):
            with ThreadPoolExecutor() as pool:
                writer = pool.submit(self.store.ingest, payload(MAC, 2, task(title="Staged")))
                try:
                    self.assertTrue(writer_staged.wait(timeout=10))
                    self.assertEqual(self.snapshot(), old)
                    self.assertEqual(self.store.checkpoint(MAC), 1)
                finally:
                    reader_finished.set()
                self.assertEqual(writer.result(timeout=10).revision, 2)
        self.assertEqual(self.fields()["title"]["candidates"][0]["value"], "Staged")

    def test_rolls_back_real_database_failures_at_publication_checkpoint_receipt_and_commit(self):
        self.store.ingest(payload(MAC, 1, task(title="Known")))
        old = self.snapshot()
        before = self.counts()
        raw = payload(MAC, 2, task(title="Changed"), row("tag", "new", title="New"))
        stages = (
            ("BEFORE UPDATE ON replica_entities", ""),
            ("BEFORE UPDATE OF checkpoint ON source_epochs", ""),
            ("BEFORE INSERT ON receipts", ""),
            ("AFTER INSERT ON receipts", """
                CREATE TABLE required_at_commit (id INTEGER PRIMARY KEY);
                CREATE TABLE checked_at_commit (
                    id INTEGER REFERENCES required_at_commit DEFERRABLE INITIALLY DEFERRED
                );
            """),
        )
        for trigger, setup in stages:
            with self.subTest(trigger=trigger):
                action = ("INSERT INTO checked_at_commit VALUES (100);" if setup
                          else "SELECT RAISE(ABORT, 'injected write failure');")
                self.sql(f"{setup} CREATE TRIGGER fail {trigger} BEGIN {action} END;")
                with self.assertRaises(sqlite3.IntegrityError):
                    self.store.ingest(raw)
                reopened = IngestionStore(self.path)
                self.assertEqual(reopened.snapshot(LIBRARY), old)
                self.assertEqual(reopened.checkpoint(MAC), 1)
                self.assertIsNone(reopened.recorded_payload(MAC, 2))
                self.assertEqual(self.counts(), before)
                self.sql("DROP TRIGGER fail;")
        receipt = reopened.ingest(raw)
        self.assertEqual(receipt.revision, 2)
        self.assertEqual(IngestionStore(self.path).ingest(raw), receipt)

    def test_enrollment_library_isolation_and_foreign_store_rejection(self):
        other = ObservationSource("other-library", MAC.source_id, MAC.epoch)
        self.error("UNKNOWN_EPOCH", self.store.ingest, payload(other, 1, task(title="Other")))
        self.store.enroll(other)
        self.assertEqual(self.store.ingest(payload(other, 1, task(title="Other"))).revision, 1)
        self.assertEqual(self.snapshot().revision, 0)
        foreign = self.path.with_name("foreign.sqlite")
        with closing(sqlite3.connect(foreign)) as db:
            db.execute("CREATE TABLE unrelated (id INTEGER)")
        self.error("UNSUPPORTED_STORE", IngestionStore, foreign)
        with closing(sqlite3.connect(foreign)) as db:
            self.assertEqual(db.execute("SELECT name FROM sqlite_schema").fetchall(), [("unrelated",)])
