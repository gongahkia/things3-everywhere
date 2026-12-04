"""Reference tests for a manually serialized, observation-only Shortcut."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
from dataclasses import asdict, replace
from http.client import HTTPException, HTTPSConnection
import json
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from journal_crash_worker import CONTEXT, DAY, NOW
from test_ingestion import MAC, PHONE_SOURCE, payload, row
from test_loopback_https import LoopbackFixture, PHONE_BINDING
from things3_everywhere.loopback_https import HOST, MAX_RESPONSE
from things3_everywhere.observation import LogicalEntityID, NativeRef, SourceEntityID, VerifiedAlias, parse_observation
from things3_everywhere.outbound_agent import LinkFailure, RemoteProblem


EXAMPLE = Path(__file__).with_name("fixtures") / "iphone-open-observation.json"
EXAMPLE_BYTES = EXAMPLE.read_bytes()
OPEN = json.loads(EXAMPLE_BYTES)
PHONE_TASK = NativeRef("task", OPEN["entities"][0]["native_id"])


def encode(payload):
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def post_file(client, data):
    """Send the saved JSON file as the entire body, matching the Shortcut's File mode."""
    with closing(HTTPSConnection(HOST, client.port, context=client.context, timeout=8)) as connection:
        try:
            connection.connect()
        except (OSError, HTTPException):
            raise LinkFailure("not_sent") from None
        try:
            connection.request("POST", "/v1/observations", data,
                               {"Authorization": f"Bearer {client.token}", "Content-Type": "application/json"})
            with connection.getresponse() as response:
                status = response.status
                content = json.loads(response.read(MAX_RESPONSE + 1))
        except (OSError, HTTPException, ValueError):
            raise LinkFailure("outcome_unknown") from None
    if status >= 400:
        raise RemoteProblem(status, content["error"])
    return status, content


class ManualOutbox:
    """Fixture model of the documented single-run file protocol, without a lock."""

    def __init__(self, directory, source=PHONE_SOURCE):
        self.directory, self.source = directory, asdict(source)
        self.export = directory / "export.json"
        self.receipt = directory / "receipt.json"

    def last(self):
        receipt = json.loads(self.receipt.read_bytes())
        generation = receipt["generation"]
        if receipt["source"] != self.source or type(generation) is not int or generation < 0:
            raise ValueError("Receipt binding is invalid.")
        if generation == 0 and receipt["outcome"] == "enrolled":
            return generation
        if (generation and receipt["outcome"] == "published"
                and type(receipt["revision"]) is int and receipt["revision"] > 0):
            return generation
        raise ValueError("Receipt is invalid.")

    def saved(self):
        acknowledged = self.last()
        if not self.export.exists():
            if acknowledged:
                raise ValueError("Previous export is missing.")
            return acknowledged, None
        data = self.export.read_bytes()
        batch = parse_observation(json.loads(data))
        if asdict(batch.source) != self.source or batch.generation not in (acknowledged, acknowledged + 1):
            raise ValueError("Export binding or generation is invalid.")
        return acknowledged, (batch.generation, data)

    def capture(self, data):
        acknowledged, saved = self.saved()
        if saved is not None and saved[0] != acknowledged:
            raise ValueError("A pending capture must be resolved first.")
        batch = parse_observation(json.loads(data))
        if asdict(batch.source) != self.source or batch.generation != acknowledged + 1:
            raise ValueError("Capture binding or generation is invalid.")
        self.export.write_bytes(data)
        if self.saved() != (acknowledged, (batch.generation, data)):
            raise ValueError("Capture did not survive the local save.")

    def deliver(self, client):
        acknowledged, saved = self.saved()
        if saved is None or saved[0] == acknowledged:
            raise ValueError("No pending capture.")
        generation, data = saved
        status, result = post_file(client, data)
        receipt = result["receipt"]
        if (status not in (200, 201) or receipt["outcome"] != "published" or receipt["source"] != self.source
                or type(receipt["generation"]) is not int or receipt["generation"] != generation
                or type(receipt["revision"]) is not int or receipt["revision"] <= 0):
            raise ValueError("Receipt does not acknowledge this capture.")
        if self.saved() != (acknowledged, saved):
            raise ValueError("The outbox changed during delivery.")
        self.receipt.write_bytes(encode(receipt))
        return status, result


def open_capture(generation, entities, limit=50):
    result = deepcopy(OPEN)
    result.update(generation=generation, entities=entities)
    reason = "query_limit_reached" if len(entities) == limit else "unverified_filtered_query"
    result["scope"].update(requested_limit=limit, returned_count=len(entities), reason=reason)
    return result


def exact_capture(generation, ref, title=None, status=None):
    result = deepcopy(OPEN)
    found = title is not None and status is not None
    result.update(generation=generation, entities=[row("task", ref.native_id, title=title, status=status)] if found else [])
    result["scope"].update(filters={"native_id": ref.native_id}, requested_limit=2, returned_count=int(found),
                           reason="unverified_exact_id_query" if found else "item_unavailable_in_scope")
    return result


class IPhoneObservationTests(LoopbackFixture):
    def phone(self, token=None):
        return self.client(self.phone_token if token is None else token)

    def upload(self, body, token=None):
        return post_file(self.phone(token), encode(body))

    def refused(self, body, status, code, token=None):
        with self.assertRaises(RemoteProblem) as caught:
            self.upload(body, token)
        self.assertEqual((caught.exception.status, caught.exception.code), (status, code))

    def page(self, query=""):
        return self.client(self.client_token).request("GET", "/v1/replica" + query)[1]

    def spool(self):
        directory = self.root / "phone-outbox"
        directory.mkdir()
        outbox = ManualOutbox(directory)
        outbox.receipt.write_bytes(encode({"source": asdict(PHONE_SOURCE), "generation": 0, "outcome": "enrolled"}))
        return outbox

    def projected(self, native_id):
        return next(item["fields"] for item in self.page()["entities"]
                    if item["identity"].get("ref", {}).get("native_id") == native_id)

    def test_saved_exact_export_replays_after_offline_lost_response_and_restart(self):
        outbox = self.spool()
        outbox.capture(EXAMPLE_BYTES)
        self.stop_server()
        with self.assertRaises(LinkFailure) as offline:
            outbox.deliver(self.phone())
        self.assertEqual(offline.exception.delivery, "not_sent")
        self.assertEqual(outbox.last(), 0)
        self.set_clock(NOW + DAY)
        self.start_server()
        self.drop_next("/v1/observations")
        with self.assertRaises(LinkFailure) as lost:
            outbox.deliver(self.phone())
        self.assertEqual(lost.exception.delivery, "outcome_unknown")
        self.assertEqual((outbox.last(), self.page()["revision"]), (0, 1))
        self.stop_server()
        self.set_clock(NOW + 4 * DAY)
        self.start_server()
        resumed = ManualOutbox(outbox.directory)
        self.assertEqual(resumed.export.read_bytes(), EXAMPLE_BYTES)
        status, response = resumed.deliver(self.phone())
        self.assertEqual((status, response["replayed"], resumed.last(), self.page()["revision"]), (200, True, 1, 1))
        source = next(source for source in self.page()["sources"] if source["source_id"] == PHONE_SOURCE.source_id)
        self.assertEqual(source["last_received_at"], NOW + 4 * DAY)
        self.assertEqual(source["last_successful"]["received_at"], NOW + DAY)
        self.assertIsNone(source["last_successful"]["capture_time"])
        self.assertEqual(self.page()["pending_commands"], [])
        newer = open_capture(2, [row("task", PHONE_TASK.native_id, title='Unicode “quote”\nnext line', status="open")])
        resumed.capture(encode(newer))
        status, response = resumed.deliver(self.phone())
        self.assertEqual((status, response["replayed"], resumed.last(), self.page()["revision"]), (201, False, 2, 2))
        actual = self.ingestion.recorded_payload(PHONE_SOURCE, 2)
        self.assertEqual(actual["entities"], newer["entities"])
        self.assertNotIn("observed_at", actual)
        self.assertEqual(self.effects(), 0)

    def test_ambiguous_or_damaged_local_state_cannot_reallocate_generation(self):
        outbox = self.spool()
        outbox.capture(EXAMPLE_BYTES)
        next_capture = encode(open_capture(2, []))
        with self.assertRaisesRegex(ValueError, "pending"):
            outbox.capture(next_capture)
        original_receipt = outbox.receipt.read_bytes()
        outbox.export.write_bytes(b'{"generation":')
        with self.assertRaises(ValueError):
            outbox.capture(next_capture)
        self.assertEqual(outbox.receipt.read_bytes(), original_receipt)
        outbox.export.write_bytes(EXAMPLE_BYTES)
        outbox.deliver(self.phone())
        outbox.export.unlink()
        with self.assertRaisesRegex(ValueError, "missing"):
            outbox.capture(next_capture)
        outbox.receipt.unlink()
        with self.assertRaises(FileNotFoundError):
            outbox.capture(next_capture)
        self.assertEqual(self.page()["revision"], 1)

    def test_mismatched_response_does_not_advance_pending_capture(self):
        outbox = self.spool()
        outbox.capture(EXAMPLE_BYTES)
        actual_post = post_file
        def wrong_receipt(client, data):
            status, response = actual_post(client, data)
            response["receipt"]["generation"] += 1
            return status, response
        with patch(f"{__name__}.post_file", side_effect=wrong_receipt), self.assertRaisesRegex(ValueError, "acknowledge"):
            outbox.deliver(self.phone())
        self.assertEqual((outbox.last(), outbox.export.read_bytes(), self.page()["revision"]), (0, EXAMPLE_BYTES, 1))
        self.assertEqual(outbox.deliver(self.phone())[0], 200)
        self.assertEqual(outbox.last(), 1)

    def test_concurrent_exact_retry_and_overlapping_captures(self):
        gate = Barrier(4)
        def same(_):
            gate.wait(timeout=8)
            return post_file(self.phone(), EXAMPLE_BYTES)
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(same, range(4)))
        self.assertCountEqual([status for status, _ in results], [201, 200, 200, 200])
        self.assertEqual(len({response["receipt"]["fingerprint"] for _, response in results}), 1)
        self.assertEqual(self.page()["revision"], 1)
        gate = Barrier(2)
        def different(title):
            capture = open_capture(2, [row("task", PHONE_TASK.native_id, title=title, status="open")])
            gate.wait(timeout=8)
            try:
                status, _ = self.upload(capture)
                return status, title
            except RemoteProblem as error:
                return error.status, error.code
        with ThreadPoolExecutor(max_workers=2) as pool:
            attempts = dict(pool.map(different, ("Capture A", "Capture B")))
        self.assertEqual(attempts[409], "BATCH_CONFLICT")
        field = self.projected(PHONE_TASK.native_id)["title"]
        self.assertEqual(field["candidates"][0]["value"], attempts[201])
        self.assertEqual(self.page()["revision"], 2)

    def test_delayed_uploads_retirement_and_new_epoch(self):
        self.upload(OPEN)
        self.upload(open_capture(3, []))
        self.refused(open_capture(2, []), 409, "GENERATION_BEHIND")
        self.assertTrue(self.upload(OPEN)[1]["replayed"])
        self.refused(open_capture(1, []), 409, "BATCH_CONFLICT")
        self.assertEqual(self.page()["revision"], 2)
        new_source = self.ingestion.reset_epoch(PHONE_SOURCE, "fixture-epoch-2")
        self.refused(OPEN, 409, "RETIRED_EPOCH")
        self.refused(open_capture(4, []), 409, "RETIRED_EPOCH")
        newer = {**OPEN, "epoch": new_source.epoch}
        self.refused(newer, 403, "OBSERVATION_BINDING_MISMATCH")
        replacement = self.issue(replace(PHONE_BINDING, epoch=new_source.epoch))
        self.assertEqual(self.upload(newer, replacement)[0], 201)
        self.assertEqual(self.ingestion.checkpoint(new_source), 1)
        self.assertEqual(self.ingestion.checkpoint(PHONE_SOURCE), 3)
        self.assertEqual(len(self.page()["entities"]), 2)
        self.assertEqual(self.page()["revision"], 3)

    def test_bounded_and_empty_exports_preserve_prior_observation(self):
        self.upload(OPEN)
        rows = [row("task", f"bounded-{i}", title=f"Task {i}", status="open") for i in range(501)]
        self.upload(open_capture(2, rows[:50]))
        self.upload(open_capture(3, []))
        page = self.page("?limit=128")
        source = next(source for source in page["sources"] if source["source_id"] == PHONE_SOURCE.source_id)
        scope = source["last_successful"]["scope"]
        self.assertEqual((scope["coverage"], scope["returned_count"], scope["reason"]),
                         ("incomplete", 0, "unverified_filtered_query"))
        capped = self.ingestion.recorded_payload(PHONE_SOURCE, 2)["scope"]
        self.assertEqual((capped["coverage"], capped["returned_count"], capped["reason"]),
                         ("incomplete", 50, "query_limit_reached"))
        self.assertEqual(self.projected(PHONE_TASK.native_id)["status"]["candidates"][0]["value"], "open")
        self.assertEqual(self.upload(open_capture(4, rows[:500], 500))[0], 201)
        self.refused(open_capture(5, rows, 501), 400, "VALIDATION_FAILED")
        self.assertEqual(self.page()["revision"], 4)

    def test_explicit_exact_id_lifecycle_and_unavailable_scope(self):
        canceled_task = NativeRef("task", "fixture-canceled")
        first = deepcopy(OPEN)
        first["entities"].append(row("task", canceled_task.native_id, title="Will cancel", status="open"))
        first["scope"]["returned_count"] = 2
        self.upload(first)
        self.upload(open_capture(2, []))
        self.assertEqual(self.projected(PHONE_TASK.native_id)["status"]["candidates"][0]["value"], "open")
        self.assertEqual(self.projected(canceled_task.native_id)["status"]["candidates"][0]["value"], "open")
        self.upload(exact_capture(3, PHONE_TASK, "Done", "completed"))
        self.upload(exact_capture(4, canceled_task, "Canceled", "canceled"))
        self.upload(exact_capture(5, PHONE_TASK))
        self.assertEqual(self.projected(PHONE_TASK.native_id)["status"]["candidates"][0]["value"], "completed")
        self.assertEqual(self.projected(canceled_task.native_id)["status"]["candidates"][0]["value"], "canceled")
        scope = self.ingestion.recorded_payload(PHONE_SOURCE, 5)["scope"]
        self.assertEqual(scope["reason"], "item_unavailable_in_scope")
        self.assertEqual(scope["filters"], {"native_id": PHONE_TASK.native_id})
        self.assertEqual(scope["returned_count"], 0)
        self.assertEqual(len(self.page()["entities"]), 2)

    def test_richer_mac_fields_and_stale_mac_conflicts_survive_phone_exports(self):
        mac_task = NativeRef("task", "mac-distinct-id")
        logical = LogicalEntityID(CONTEXT.library_id, "task", "verified-fixture-alias")
        for source, ref in ((MAC, mac_task), (PHONE_SOURCE, PHONE_TASK)):
            self.ingestion.register_alias(VerifiedAlias(SourceEntityID(source, ref), logical, "fixture-confirmed"))
        # A second pair deliberately shares raw strings without an alias.
        raw_match = NativeRef("task", "same-raw-unverified")
        mac_client = self.client(self.agent_token)
        initial = payload(MAC, 1, row("task", mac_task.native_id, title="Old Mac title", status="open",
                                      deadline="2035-01-01", checklist=["Rich field"]),
                          row("task", raw_match.native_id, title="Mac separate", status="open"))
        mac_client.request("POST", "/v1/observations", initial)
        self.set_clock(NOW + 4 * DAY)
        self.upload(open_capture(1, [row("task", PHONE_TASK.native_id, title="New phone title", status="open"),
                                     row("task", raw_match.native_id, title="Phone separate", status="open")]))
        self.set_clock(NOW + 5 * DAY)
        mac_client.request("POST", "/v1/observations", payload(MAC, 2, row("task", mac_task.native_id, title="Old Mac title")))
        page = self.page()
        self.assertEqual(len(page["entities"]), 3)
        row_fields = next(item["fields"] for item in page["entities"] if item["identity"].get("entity_id") == logical.entity_id)
        self.assertEqual(row_fields["title"]["state"], "conflicted")
        self.assertEqual({item["value"] for item in row_fields["title"]["candidates"]}, {"Old Mac title", "New phone title"})
        self.assertEqual(row_fields["deadline"]["candidates"][0]["value"], "2035-01-01")
        self.assertEqual(row_fields["deadline"]["candidates"][0]["evidence"][0]["generation"], 1)
        recorded = self.ingestion.recorded_payload(MAC, 1)["entities"]
        mac_row = next(item for item in recorded if item["native_id"] == mac_task.native_id)
        self.assertEqual(mac_row["fields"]["checklist"]["value"], ["Rich field"])
        self.assertEqual(self.effects(), 0)

    def test_expired_credential_leaves_pending_export_recoverable_under_same_epoch(self):
        outbox = self.spool()
        outbox.capture(EXAMPLE_BYTES)
        token = self.issue(PHONE_BINDING, NOW + DAY)
        self.set_clock(NOW + DAY)
        with self.assertRaises(RemoteProblem) as expired:
            outbox.deliver(self.phone(token))
        self.assertEqual((expired.exception.status, expired.exception.code), (401, "AUTHENTICATION_REQUIRED"))
        self.assertEqual((outbox.last(), outbox.export.read_bytes(), self.page()["revision"]), (0, EXAMPLE_BYTES, 0))
        self.refused(OPEN, 401, "AUTHENTICATION_REQUIRED", "invalid-fixture-token")
        revived = ManualOutbox(outbox.directory)
        self.assertEqual(revived.deliver(self.phone(self.issue(PHONE_BINDING)))[0], 201)
        self.assertEqual(revived.last(), 1)

    def test_observation_credential_has_no_non_ingestion_capabilities(self):
        phone = self.phone()
        self.problem(phone, "GET", "/v1/replica", 403, "ROLE_FORBIDDEN")
        self.problem(phone, "GET", "/v1/commands/" + "0" * 32, 403, "ROLE_FORBIDDEN")
        for route in ("/v1/commands", "/v1/agent/reconcile", "/v1/agent/claim", "/v1/agent/reserve",
                      "/v1/agent/ack", "/v1/agent/verify", "/v1/agent/visibility/start", "/v1/agent/visibility"):
            self.problem(phone, "POST", route, 403, "ROLE_FORBIDDEN", {})
        for route in ("/v1/aliases", "/v1/epochs", "/v1/admin"):
            self.problem(phone, "POST", route, 404, "ROUTE_UNKNOWN", {})
        self.refused({**OPEN, "sync_ref": "0" * 32}, 403, "ROLE_FORBIDDEN")
        for field in ("library_id", "source_id", "epoch"):
            self.refused({**OPEN, field: "another-binding"}, 403, "OBSERVATION_BINDING_MISMATCH")
        self.assertEqual((self.page()["revision"], self.effects()), (0, 0))
