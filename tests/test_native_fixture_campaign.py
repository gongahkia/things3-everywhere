"""Exercise native campaign ownership with real service checks and fake Apple Events."""

from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, Mock, patch

import anyio

from project_container_fixture import ProjectFixture
from test_fixture_ledger import item
from test_project_creation import ReadTransport, URLRuntime
from scripts.native_fixture_campaign import FixtureAdapter, FixtureRun, FixtureService, check_deadline
from things3_everywhere.errors import BridgeError
from things3_everywhere.fixture_ledger import FixtureLedger, REMOVE
from things3_everywhere.observation import ObservationSource
from things3_everywhere.url_creation import LoopbackCallbacks


class CampaignTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        source = ObservationSource("local-personal", "local-campaign", "manual-1")
        self.run_state = FixtureRun(FixtureLedger.create(folder.name, source, "personal"))
        self.project = ProjectFixture()
        self.adapter = FixtureAdapter(self.run_state, self.project.policy)
        self.service = FixtureService(self.adapter, self.project.policy)
        self.adapter.transport = self.project
        self.adapter.check_project_backend = Mock()
        self.fake_url(self.adapter.project_transport, self.project.url, self.project.send)
        for target in ("subprocess.run", "socket.socket.bind", "scripts.native_fixture_campaign.NativeObserver.local"):
            guard = patch(target, side_effect=AssertionError("Unexpected native I/O"))
            guard.start()
            self.addCleanup(guard.stop)

    @staticmethod
    def fake_url(transport, url, send):
        transport.clock = url.clock
        transport.run = send
        transport.receiver_factory = lambda **kw: LoopbackCallbacks(server_factory=url.server, **kw)

    def project_creation(self):
        return self.service.create_project(self.run_state.fields["P"], execution="execute")

    def create_task(self, *, wrong_parent=False):
        project_id = self.project_creation()["id"]
        native = ReadTransport()
        native.placement["project_id"] = "other" if wrong_parent else project_id
        fields = self.run_state.fields["A"]
        url = URLRuntime()
        url.ids = "new-task"
        native.row = [url.ids, fields["title"], fields["notes"], "open", [], fields["deadline"]]
        self.fake_url(self.adapter.url_transport, url, url.run)
        self.adapter.transport = native
        return self.service.create_task(fields, execution="execute", destination={"kind": "project", "id": project_id})

    def test_only_verified_content_and_placement_promote_callback_ids(self):
        result = self.create_task()
        self.assertEqual(result["outcome"], "verified")
        reopened = FixtureLedger(self.run_state.ledger.path)
        task, parent = reopened.owned("A")
        self.assertEqual(parent, reopened.owned("P")[0])
        self.assertEqual(task["native_id"], result["id"])
        for entry in reopened.records()["fixtures"]:
            self.assertEqual([r["outcome"] for r in entry["receipts"]], ["ambiguous", "confirmed"])
            self.assertTrue(all(r["ref"] == entry["ref"] for r in entry["receipts"]))

    def test_wrong_content_never_becomes_eligible_for_automatic_cleanup(self):
        self.project.after_dispatch = lambda fixture: fixture.project.update(name="Unrelated project")
        with self.assertRaises(BridgeError) as error:
            self.project_creation()
        self.assertEqual(error.exception.code, "WRITE_UNVERIFIED")
        self.assertEqual(len(self.project.url.sends), 1)
        reopened = FixtureRun(FixtureLedger(self.run_state.ledger.path))
        entry = reopened.ledger.records()["fixtures"][0]
        self.assertEqual(entry["state"], "pending")
        self.assertEqual(entry["receipts"][0]["ref"]["native_id"], self.project.url.ids)
        with patch.object(reopened, "native", side_effect=AssertionError("Unverified ID was accessed")), patch("builtins.print"):
            self.assertEqual(reopened.cleanup()[0]["state"], "unresolved")

    def test_crash_or_another_verified_id_cannot_authorize_the_callback_id(self):
        run = self.run_state
        run.reserve("project", run.fields["P"], None)
        run.acknowledge("project", run.fields["P"], "original")
        reopened = FixtureRun(FixtureLedger(run.ledger.path))
        with self.assertRaises(ValueError):
            reopened.ledger.owned("P")
        with self.assertRaisesRegex(ValueError, "disagree"):
            reopened.confirm("project", run.fields["P"], {
                "outcome": "verified", "id": "other", "project": {"id": "other"},
                "creation_acknowledged": True, "content_verified": True, "destination_verified": True})
        self.assertEqual(run.ledger.records()["fixtures"][0]["state"], "pending")

    def test_deadline_probe_stops_on_wrong_parent_even_with_optimized_python(self):
        self.create_task()
        call = AsyncMock(return_value={"parent_context": {"project_id": "other"}})
        with self.assertRaisesRegex(ValueError, "deadline parent"):
            anyio.run(check_deadline, self.run_state, call, self.project.url.ids)
        self.assertEqual(call.await_count, 1)

    def test_wrong_placement_blocks_task_and_parent_cleanup(self):
        with self.assertRaises(BridgeError) as error:
            self.create_task(wrong_parent=True)
        self.assertEqual(error.exception.code, "WRITE_UNVERIFIED")
        ledger = self.run_state.ledger
        with self.assertRaises(ValueError):
            ledger.owned("A")
        parent = ledger.owned("P")[0]
        capture = {**self.run_state.info, "capture_id": "after", "items": [item(parent)]}
        self.assertEqual({row["label"]: row["state"] for row in ledger.preview(capture)},
                         {"A": "unresolved", "P": "blocked"})

    def test_legacy_callback_only_ledger_cannot_authorize_trash(self):
        ledger = self.run_state.ledger
        ledger.prepare("P", "project")
        project = {"kind": "project", "native_id": "old-project"}
        ledger.receipt("P", "confirmed", {"method": "correlated_things_url_callback"}, ref=project)
        reopened = FixtureRun(FixtureLedger(ledger.path))
        capture = {**reopened.info, "capture_id": "after", "items": [item(project)]}
        self.assertEqual(ledger.preview(capture)[0]["state"], "unresolved")
        with self.assertRaises(ValueError):
            ledger.begin("P", REMOVE, capture)
        with self.assertRaises(ValueError):
            ledger.prepare("A", "task", parent=project)
        with self.assertRaises(ValueError):
            reopened.native("P", "trash")
        with patch.object(reopened, "native", side_effect=AssertionError("Callback-only ID accessed")), patch("builtins.print"):
            self.assertEqual(reopened.cleanup()[0]["state"], "unresolved")
        self.assertEqual(ledger.records()["fixtures"][0]["cleanup"], [])
