"""M5B loopback HTTPS, with separate server and synthetic worker processes."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import asdict, replace
import json
import sqlite3
from threading import Event
from urllib.parse import urlencode
import unittest

from https_fixture_process import FakeBackend
from journal_crash_worker import CONTEXT, DAY, INTENT, NOW, TARGET, native_record
from test_ingestion import MAC, PHONE_SOURCE
from test_loopback_https import AGENT, CLIENT, LoopbackFixture
from things3_everywhere.observation import LogicalEntityID, NativeRef, ObservationSource, SourceEntityID, VerifiedAlias
from things3_everywhere.replica_sync import SYNC_LIFETIME


PHONE_TARGET = NativeRef("task", "phone-alias")
SHARED = LogicalEntityID(CONTEXT.library_id, "task", "verified-target")
EXTRA = NativeRef("task", "open-on-phone")


def entity(ref, **fields):
    return {**asdict(ref), "fields": {key: {"state": "observed", "value": value} for key, value in fields.items()}}


def batch(generation, rows, *, status=None, capture=None, coverage="incomplete", limit=500):
    result = {"version": 1, "generation": generation, "entities": rows,
              "scope": {"kind": "task", "coverage": coverage, "requested_limit": limit,
                        "returned_count": len(rows), "filters": {"status": status} if status else {}}}
    if coverage != "complete":
        result["scope"]["reason"] = "declared_fixture_scope"
    if capture is not None:
        result["observed_at"] = capture
    return result


class ReplicaSyncNetworkTests(LoopbackFixture):
    def page(self, **options):
        suffix = "?" + urlencode(options) if options else ""
        return self.client(self.client_token).request("GET", "/v1/replica" + suffix)[1]

    def upload(self, token, raw, reference=None):
        if reference is not None:
            raw = {**raw, "sync_ref": reference}
        return self.client(token).request("POST", "/v1/observations", raw)

    def begin(self, path="/v1/agent/reconcile", data=None, token=None):
        return self.client(token or self.agent_token).request("POST", path, data or {})[1]

    def register_target_alias(self):
        for source, ref in ((MAC, TARGET), (PHONE_SOURCE, PHONE_TARGET)):
            self.ingestion.register_alias(VerifiedAlias(SourceEntityID(source, ref), SHARED, "fixture-confirmed"))

    def get_title(self, page, *, raw_id=None, logical=None):
        if logical:
            row = next(row for row in page["entities"] if row["identity"].get("entity_id") == logical)
        else:
            row = next(row for row in page["entities"] if row["identity"].get("ref", {}).get("native_id") == raw_id)
        return row["fields"]["title"]

    def visibility(self, command_id):
        return self.agent("visibility=" + command_id)

    def start_visibility(self, command_id):
        with closing(sqlite3.connect(self.root / "outbox.sqlite")) as db:
            token = db.execute("SELECT token FROM attempts WHERE command_id=?", (command_id,)).fetchone()[0]
        return self.begin("/v1/agent/visibility/start", {"command_id": command_id, "token": token})

    def test_four_day_outage_restart_reconciliation_and_contested_then_visible(self):
        self.register_target_alias()
        second = NativeRef("task", TARGET.native_id + "-second")
        already = NativeRef("task", "already-satisfied")
        records = [asdict(native_record()), asdict(replace(native_record(), ref=second)),
                   asdict(replace(native_record("New"), ref=already))]
        records[0]["fields"]["checklist"] = ["Mac-only checklist"]
        (self.root / "native-records.json").write_text(json.dumps(records))
        ticket = self.begin()
        self.upload(self.agent_token, FakeBackend(self.root, "").capture(ticket), ticket["reference"])
        phone1 = batch(1, [entity(PHONE_TARGET, title="Old", status="open"),
                           entity(EXTRA, title="Earlier", status="open")], status="open")
        self.assertEqual(self.upload(self.phone_token, phone1)[0], 201)
        self.assertEqual(self.get_title(self.page(), logical=SHARED.entity_id)["state"], "observed")

        self.set_clock(NOW + DAY)
        phone2 = batch(2, [entity(PHONE_TARGET, title="Old", status="open", deadline="2035-01-01"),
                           entity(EXTRA, title="Phone changed", status="open")], status="open")
        receipt = self.upload(self.phone_token, phone2)[1]["receipt"]
        valid_id = self.submit("valid")
        self.assertEqual(self.get_title(self.page(), raw_id=EXTRA.native_id)["candidates"][0]["value"], "Phone changed")
        self.set_clock(NOW + 2 * DAY)
        self.stop_server()
        self.start_server()
        self.assertEqual(self.submit("valid"), valid_id)
        self.assertEqual(self.upload(self.phone_token, phone2)[1], {"receipt": receipt, "replayed": True})
        stale_id = self.submit("stale", target=second)
        self.set_clock(NOW + 3 * DAY)
        self.upload(self.phone_token, batch(3, [], status="open"))
        already_id = self.submit("already", target=already)
        page = self.page()
        self.assertEqual({row["id"] for row in page["pending_commands"]}, {valid_id, stale_id, already_id})
        self.assertEqual(self.effects(), 0)
        sources = {source["source_id"]: source for source in page["sources"]}
        self.assertEqual(sources[MAC.source_id]["connectivity"], "contact_stale")
        self.assertEqual(sources[PHONE_SOURCE.source_id]["connectivity"], "recent_contact")
        self.assertIsNone(sources[PHONE_SOURCE.source_id]["last_successful"]["capture_time"])
        self.assertEqual(sources[MAC.source_id]["last_successful"]["received_at"], NOW)
        extra = next(row for row in page["entities"] if row["identity"].get("ref", {}).get("native_id") == EXTRA.native_id)
        self.assertEqual(extra["fields"]["status"]["candidates"][0]["value"], "open")
        retained = self.ingestion.recorded_payload(MAC, 1)["entities"]
        mac_task = next(row for row in retained if row["native_id"] == TARGET.native_id)
        self.assertEqual(mac_task["fields"]["checklist"]["value"], ["Mac-only checklist"])

        self.set_clock(NOW + 4 * DAY)
        records[1]["fields"]["title"] = "Independent native change"
        (self.root / "native-records.json").write_text(json.dumps(records))
        self.drop_next("/v1/agent/verify")
        self.assertEqual(self.agent(), {"delivery": "outcome_unknown"})
        self.assertEqual(self.status(valid_id)["state"], "verified")
        self.assertEqual(self.effects(), 1)
        self.stop_server()
        self.start_server()
        self.assertEqual(self.agent()["verification_status"], "locally_verified")
        self.assertEqual(self.visibility(valid_id)["code"], "VISIBILITY_CONTESTED")
        self.assertEqual(self.get_title(self.page(), logical=SHARED.entity_id)["state"], "conflicted")
        self.assertIsNone(self.status(valid_id)["visibility"])
        self.assertEqual(self.agent()["state"], "conflicted")
        self.assertEqual(self.status(stale_id)["reason"], "baseline_changed_or_unavailable")
        self.assertEqual(self.agent()["state"], "already_satisfied")
        self.assertEqual(self.status(already_id)["execution_outcome"], "already_satisfied")
        self.assertEqual(self.effects(), 1)
        self.assertEqual(self.page()["last_successful_native_preflight_at"], self.now)

        self.upload(self.phone_token, batch(4, [entity(PHONE_TARGET, title="New", status="open")], status="open"))
        self.drop_next("/v1/observations")
        self.assertEqual(self.visibility(valid_id), {"delivery": "outcome_unknown"})
        publication = self.page()["revision"]
        self.assertEqual(self.status(valid_id)["state"], "verified")
        self.stop_server()
        self.start_server()
        (self.root / "crash-before-visibility").touch()
        self.assertEqual(self.visibility(valid_id), {"delivery": "outcome_unknown"})
        self.assertEqual(self.server.wait(timeout=6), 86)
        self.stop_server()
        self.start_server()
        visible = self.visibility(valid_id)
        self.assertEqual(visible["state"], "replica_visible")
        self.assertEqual(visible["visibility"]["revision"], publication)
        self.assertEqual(self.page()["revision"], publication)
        self.assertEqual(visible["visibility"]["fields"], {"title": "New"})
        self.drop_next("/v1/agent/visibility")
        self.assertEqual(self.visibility(valid_id), {"delivery": "outcome_unknown"})
        self.upload(self.phone_token, batch(5, [entity(PHONE_TARGET, title="Later phone change", status="open")], status="open"))
        self.assertEqual(self.visibility(valid_id), visible)
        self.assertEqual(self.get_title(self.page(), logical=SHARED.entity_id)["state"], "conflicted")
        self.assertEqual(self.effects(), 1)

    def test_cursor_coherence_tampering_and_principal_filter_binding(self):
        rows = [entity(NativeRef("task", ident), title=ident) for ident in ("z", "b", "a")]
        self.upload(self.phone_token, batch(1, rows))
        first = self.page(kind="task", limit=1)
        cursor = first["next_cursor"]
        second = self.page(kind="task", limit=1, cursor=cursor)
        self.assertEqual(first["revision"], second["revision"])
        self.assertNotEqual(first["entities"], second["entities"])
        third = self.page(kind="task", limit=1, cursor=second["next_cursor"])
        self.assertEqual([page["entities"][0]["identity"]["ref"]["native_id"] for page in (first, second, third)],
                         ["a", "b", "z"])
        self.assertIsNone(third["next_cursor"])
        path = "/v1/replica?" + urlencode({"kind": "task", "limit": 1, "cursor": cursor})
        different = self.client(self.issue(replace(CLIENT, subject="same-library-other")))
        self.problem(different, "GET", path, 400, "INVALID_CURSOR")
        library = "different-library"
        self.ingestion.enroll(ObservationSource(library, "producer", "epoch"))
        self.problem(self.client(self.issue(replace(CLIENT, library_id=library))), "GET", path, 400, "INVALID_CURSOR")
        reader = self.client(self.client_token)
        bad = ("A" if cursor[0] != "A" else "B") + cursor[1:]
        self.problem(reader, "GET", f"/v1/replica?kind=task&limit=1&cursor={bad}", 400, "INVALID_CURSOR")
        self.problem(reader, "GET", f"/v1/replica?kind=project&limit=1&cursor={cursor}", 400, "INVALID_CURSOR")
        self.problem(reader, "GET", f"/v1/replica?kind=task&limit=2&cursor={cursor}", 400, "INVALID_CURSOR")
        release = Event()
        def publish():
            self.assertTrue(release.wait(5))
            self.upload(self.phone_token, batch(2, [entity(EXTRA, title="Concurrent")]))
        with ThreadPoolExecutor(max_workers=1) as pool:
            writer = pool.submit(publish)
            self.assertEqual(self.page(kind="task", limit=1, cursor=cursor), second)
            release.set()
            writer.result(timeout=5)
        self.problem(reader, "GET", path, 409, "REPLICA_REVISION_CHANGED")

    def test_reconciliation_requires_bound_current_complete_mac_capture(self):
        self.submit()
        client = self.client(self.agent_token)
        for coverage, expected in (("incomplete", "RECONCILIATION_INADEQUATE"), ("failed", "RECONCILIATION_REQUIRED")):
            ticket = self.begin()
            raw = FakeBackend(self.root, "").capture(ticket)
            raw["scope"].update(coverage=coverage, reason="fixture_fault")
            if coverage == "failed":
                raw["scope"]["returned_count"] = 0
                raw["entities"] = []
            self.upload(self.agent_token, raw, ticket["reference"])
            self.problem(client, "POST", "/v1/agent/claim", 409, expected, {"reference": ticket["reference"]})
        ticket = self.begin()
        raw = FakeBackend(self.root, "").capture(ticket)
        self.upload(self.agent_token, raw)
        self.problem(client, "POST", "/v1/observations", 409, "SYNC_REFERENCE_INVALID",
                     {**raw, "sync_ref": ticket["reference"]})
        newest = self.begin()
        self.upload(self.agent_token, FakeBackend(self.root, "").capture(newest), newest["reference"])
        self.problem(client, "POST", "/v1/agent/claim", 409, "RECONCILIATION_REQUIRED", {"reference": ticket["reference"]})
        self.set_clock(self.now + SYNC_LIFETIME)
        self.problem(client, "POST", "/v1/agent/claim", 409, "RECONCILIATION_REQUIRED", {"reference": newest["reference"]})
        self.assertEqual(self.effects(), 0)
        self.assertEqual(self.agent()["verification_status"], "locally_verified")
        self.assertEqual(self.effects(), 1)

    def test_changes_in_relevant_replica_fields_block_dispatch_but_keep_provenance(self):
        self.register_target_alias()
        report_time = "2030-01-01T00:00:00Z"
        self.upload(self.phone_token, batch(1, [entity(PHONE_TARGET, title="Different")], capture=report_time))
        ticket = self.begin()
        raw = FakeBackend(self.root, "").capture(ticket)
        raw["observed_at"] = report_time
        self.upload(self.agent_token, raw, ticket["reference"])
        before = self.page()
        candidates = self.get_title(before, logical=SHARED.entity_id)["candidates"]
        evidence_ids = [str(item["batch_id"]) for group in candidates for item in group["evidence"]]
        self.assertEqual([before["evidence_batches"][batch_id]["capture_time"] for batch_id in evidence_ids],
                         [report_time.replace("Z", "+00:00")] * 2)
        command_id = self.submit()
        result = self.agent()
        self.assertEqual((result["state"], result["reason"]), ("conflicted", "reconciliation_field_conflict"))
        self.assertEqual(self.status(command_id)["state"], "conflicted")
        page = self.page()
        title = self.get_title(page, logical=SHARED.entity_id)
        self.assertEqual({item["value"] for item in title["candidates"]}, {"Old", "Different"})
        self.assertIn(report_time.replace("Z", "+00:00"),
                      [basis["capture_time"] for basis in page["evidence_batches"].values()])
        self.assertEqual(self.effects(), 0)

    def test_freshness_separates_replay_failed_delivery_and_field_availability(self):
        self.register_target_alias()
        ticket = self.begin()
        self.upload(self.agent_token, FakeBackend(self.root, "").capture(ticket), ticket["reference"])
        unavailable = entity(PHONE_TARGET)
        unavailable["fields"]["deadline"] = {"state": "unavailable", "reason": "limited_fixture"}
        initial = batch(1, [unavailable])
        self.upload(self.phone_token, initial)
        self.set_clock(NOW + DAY)
        self.assertTrue(self.upload(self.phone_token, initial)[1]["replayed"])
        page = self.page()
        phone = next(source for source in page["sources"] if source["source_id"] == PHONE_SOURCE.source_id)
        self.assertEqual(phone["last_received_at"], NOW + DAY)
        self.assertEqual(phone["last_successful"]["received_at"], NOW)
        self.assertEqual(phone["last_successful"]["capture_time_basis"], "unknown")
        self.set_clock(NOW + DAY + 1)
        self.upload(self.phone_token, batch(2, [], coverage="failed"))
        page = self.page()
        phone = next(source for source in page["sources"] if source["source_id"] == PHONE_SOURCE.source_id)
        self.assertEqual(phone["last_delivery"]["scope"]["coverage"], "failed")
        self.assertEqual(phone["last_successful"]["generation"], 1)
        mac = next(source for source in page["sources"] if source["source_id"] == MAC.source_id)
        self.assertEqual(mac["complete_scopes"][0]["generation"], 1)
        row = next(row for row in page["entities"] if row["identity"].get("entity_id") == SHARED.entity_id)
        deadline = row["fields"]["deadline"]
        self.assertIsNone(deadline["candidates"][0]["value"])
        self.assertEqual(deadline["non_observed"][0]["state"], "unavailable")
        self.assertEqual(row["fields"]["title"]["non_observed"], [])
        self.assertEqual(self.effects(), 0)

    def test_retired_source_and_equal_raw_unverified_id_do_not_gain_authority(self):
        same_raw = entity(TARGET, title="Phone copy with same raw ID")
        self.upload(self.phone_token, batch(1, [same_raw]))
        ticket = self.begin()
        self.upload(self.agent_token, FakeBackend(self.root, "").capture(ticket), ticket["reference"])
        copies = [row for row in self.page()["entities"] if row["identity"]["ref"]["native_id"] == TARGET.native_id]
        self.assertEqual(len(copies), 2)
        new = self.ingestion.reset_epoch(MAC, "reinstalled")
        old = self.client(self.agent_token)
        self.problem(old, "POST", "/v1/agent/claim", 409, "RETIRED_EPOCH", {"reference": ticket["reference"]})
        self.problem(old, "POST", "/v1/observations", 409, "RETIRED_EPOCH", batch(2, [same_raw], limit=65))
        replacement = self.issue(replace(AGENT, epoch=new.epoch))
        self.assertEqual(self.agent(token=replacement), {"claim": None})
        sources = [item for item in self.page()["sources"] if item["source_id"] == MAC.source_id]
        self.assertEqual([item["active"] for item in sources], [True, False])

    def test_visibility_requires_matching_actual_batch_and_current_publication(self):
        command_id = self.submit()
        self.assertEqual(self.agent()["state"], "verified")
        ticket = self.start_visibility(command_id)
        reference = ticket["reference"]
        client = self.client(self.agent_token)
        phone = self.client(self.phone_token)
        self.problem(phone, "POST", "/v1/agent/visibility", 403, "ROLE_FORBIDDEN", {"reference": reference})
        self.problem(phone, "POST", "/v1/observations", 403, "ROLE_FORBIDDEN",
                     {**batch(1, []), "sync_ref": reference})
        self.problem(client, "POST", "/v1/agent/visibility", 400, "INVALID_PAYLOAD",
                     {"reference": reference, "command_id": "some-other-command"})
        alien_library = "alien-library"
        self.ingestion.enroll(ObservationSource(alien_library, MAC.source_id, MAC.epoch))
        alien = self.client(self.issue(replace(AGENT, library_id=alien_library)))
        self.problem(alien, "POST", "/v1/agent/visibility", 409, "SYNC_REFERENCE_INVALID",
                     {"reference": reference})
        self.problem(client, "POST", "/v1/agent/visibility", 409, "VISIBILITY_CAPTURE_REQUIRED",
                     {"reference": reference})
        raw = FakeBackend(self.root, "").capture(ticket)
        raw["entities"][0]["fields"]["title"]["value"] = "Forged title"
        self.upload(self.agent_token, raw, reference)
        self.problem(client, "POST", "/v1/agent/visibility", 409, "VISIBILITY_EVIDENCE_INADEQUATE",
                     {"reference": reference})
        fresh = self.start_visibility(command_id)
        self.upload(self.agent_token, FakeBackend(self.root, "").capture(fresh), fresh["reference"])
        self.upload(self.phone_token, batch(1, [entity(EXTRA, title="Unrelated revision")]))
        self.problem(client, "POST", "/v1/agent/visibility", 409, "VISIBILITY_CAPTURE_REQUIRED",
                     {"reference": fresh["reference"]})
        self.assertEqual(self.status(command_id)["state"], "verified")
        self.assertEqual(self.visibility(command_id)["state"], "replica_visible")
        self.assertEqual(self.effects(), 1)


if __name__ == "__main__":
    unittest.main()
