"""M5A over verified TLS, with independently restarted processes and disposable stores."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import asdict, replace
from http.client import HTTPSConnection, RemoteDisconnected
import json
import os
from pathlib import Path
from queue import Queue
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier, Thread
from time import monotonic, sleep
import unittest

from journal_crash_worker import CONTEXT, DAY, EXECUTOR, GRANT, INTENT, NOW, TARGET, native_record
from https_fixture_process import FakeBackend
from test_ingestion import MAC, PHONE, PHONE_SOURCE, payload, task
from things3_everywhere.command_intent import CommandContext
from things3_everywhere.command_journal import CommandJournal
from things3_everywhere.ingestion import IngestionStore
from things3_everywhere.loopback_credentials import CredentialStore, Principal
from things3_everywhere.loopback_https import CLAIM_LEASE, HOST, MAX_REQUEST, MAX_REPLICA_ENTITIES
from things3_everywhere.observation import NativeRef, ObservationSource
from things3_everywhere.outbound_agent import LinkFailure, LoopbackClient, RemoteProblem


CLIENT = Principal("client", CONTEXT.library_id, CONTEXT.principal_id, grant_id=GRANT, operations=("update_task",))
AGENT = Principal("agent", CONTEXT.library_id, EXECUTOR, MAC.source_id, MAC.epoch, "synthetic")
PHONE_BINDING = Principal("observer", CONTEXT.library_id, PHONE_SOURCE.source_id, PHONE_SOURCE.source_id,
                          PHONE_SOURCE.epoch, "shortcuts")
FIXTURE = Path(__file__).with_name("https_fixture_process.py")
SOURCE = str(FIXTURE.parent.parent / "src")
PROCESS_ENV = {**os.environ, "PYTHONPATH": SOURCE, "PYTHONDONTWRITEBYTECODE": "1"}


@unittest.skipUnless(shutil.which("openssl"), "Requires the OpenSSL CLI for disposable TLS certificates")
class LoopbackFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.certificates = Path(cls.enterClassContext(TemporaryDirectory()))
        for prefix, alternative in (("loopback", "IP:127.0.0.1"), ("wrong", "DNS:wrong.invalid")):
            config = cls.certificates / f"{prefix}.conf"
            config.write_text(f"""[req]
prompt = no
distinguished_name = name
x509_extensions = extensions
[name]
CN = Synthetic loopback
[extensions]
subjectAltName = {alternative}
basicConstraints = critical,CA:TRUE
keyUsage = critical,digitalSignature,keyEncipherment,keyCertSign
extendedKeyUsage = serverAuth
""")
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
                            "-config", str(config), "-keyout", str(cls.certificates / f"{prefix}.key"),
                            "-out", str(cls.certificates / f"{prefix}.pem")],
                           capture_output=True, check=True, timeout=20)

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        for path in self.certificates.iterdir():
            if path.suffix in (".pem", ".key"):
                shutil.copyfile(path, self.root / path.name)
        self.set_clock(NOW)
        second = replace(native_record(), ref=NativeRef("task", TARGET.native_id + "-second"))
        (self.root / "native-records.json").write_text(json.dumps([asdict(native_record()), asdict(second)]))
        self.journal = CommandJournal(self.root / "journal.sqlite", clock=lambda: self.now)
        self.journal.register_grant(CONTEXT, GRANT, NOW + 8 * DAY)
        self.journal.enroll_executor(CONTEXT.library_id, EXECUTOR)
        self.ingestion = IngestionStore(self.root / "replica.sqlite")
        self.ingestion.enroll(MAC)
        self.ingestion.enroll(PHONE_SOURCE)
        self.credentials = CredentialStore(self.root / "credentials.sqlite")
        self.client_token = self.issue(CLIENT)
        self.agent_token = self.issue(AGENT)
        self.phone_token = self.issue(PHONE_BINDING)
        self.server = None
        self.addCleanup(self.stop_server)
        self.start_server()

    def set_clock(self, now):
        self.now = now
        pending = self.root / "clock.new"
        pending.write_text(str(now))
        pending.replace(self.root / "clock")

    def issue(self, binding, expires_at=NOW + 8 * DAY):
        return self.credentials.issue(binding, expires_at=expires_at)

    def start_server(self, mode=""):
        self.server = subprocess.Popen([sys.executable, "-S", str(FIXTURE), "serve", str(self.root), mode],
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=PROCESS_ENV)
        ready = Queue()
        Thread(target=lambda: ready.put(self.server.stdout.readline()), daemon=True).start()
        line = ready.get(timeout=12)
        self.assertTrue(line.strip().isdigit(), "The local TLS fixture did not start.")
        self.port = int(line)

    def stop_server(self):
        if self.server is None:
            return
        process, self.server = self.server, None
        if process.poll() is None:
            process.terminate()
        try:
            _, self.server_stderr = process.communicate(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
            _, self.server_stderr = process.communicate(timeout=5)

    def client(self, token, cert="loopback.pem"):
        return LoopbackClient(self.port, token, ca_file=self.root / cert)

    def problem(self, client, method, path, status, code, body=None):
        with self.assertRaises(RemoteProblem) as caught:
            client.request(method, path, body)
        self.assertEqual((caught.exception.status, caught.exception.code), (status, code))

    def drop_next(self, path):
        (self.root / "drop").write_text(path)

    def command(self, key="queued", *, target=TARGET):
        return {"request_key": key, "intent": replace(INTENT, target=target).to_payload(), "expires_at": NOW + 7 * DAY}

    def submit(self, key="queued", *, target=TARGET):
        body = self.command(key, target=target)
        return self.client(self.client_token).request("POST", "/v1/commands", body)[1]["receipt"]["command_id"]

    def status(self, command_id):
        return self.client(self.client_token).request("GET", "/v1/commands/" + command_id)[1]

    def claim(self, token=None):
        client = self.client(token or self.agent_token)
        ticket = client.request("POST", "/v1/agent/reconcile", {})[1]
        if "recovery" in ticket:
            return None
        data = FakeBackend(self.root, "").capture(ticket)
        client.request("POST", "/v1/observations", {**data, "sync_ref": ticket["reference"]})
        return client.request("POST", "/v1/agent/claim", {"reference": ticket["reference"]})[1]["claim"]

    def reserve_payload(self, claim):
        with closing(sqlite3.connect(self.root / "replica.sqlite")) as db:
            reference = db.execute("SELECT id FROM sync_refs WHERE claim_token=?", (claim["token"],)).fetchone()[0]
        return {**claim, "reference": reference,
                "preflight": {"target": {"ref": INTENT.to_payload()["target"], "parent": INTENT.to_payload()["parent"],
                                                 "fields": INTENT.baseline, "recurrence": "none"}}}

    def spawn_agent(self, mode="", token=None):
        config = self.root / "agent.json"
        fd = os.open(config, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump({"token": token or self.agent_token, "port": self.port}, stream)
        process = subprocess.Popen([sys.executable, "-S", str(FIXTURE), "agent", str(self.root), mode],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=PROCESS_ENV)
        self.addCleanup(self.clean_process, process)
        return process

    @staticmethod
    def clean_process(process):
        if process.poll() is None:
            process.kill()
        process.communicate(timeout=5)

    def finish_agent(self, process):
        output, error = process.communicate(timeout=16)
        self.assertEqual(process.returncode, 0, error)
        return json.loads(output)

    def agent(self, mode="", token=None):
        return self.finish_agent(self.spawn_agent(mode, token))

    def wait_file(self, name):
        deadline = monotonic() + 8
        path = self.root / name
        while not path.exists() and monotonic() < deadline:
            sleep(0.01)
        self.assertTrue(path.exists(), name)

    def effects(self):
        log = self.root / "effects.sqlite"
        if not log.exists():
            return 0
        with closing(sqlite3.connect(log)) as db:
            return db.execute("SELECT COUNT(*) FROM effects").fetchone()[0]


class LoopbackNetworkTests(LoopbackFixture):
    def test_authentication_role_permissions_and_source_spoofing(self):
        self.assertEqual(self.client(None).request("GET", "/v1/health"), (200, {"status": "ok"}))
        revoked = self.issue(CLIENT)
        self.credentials.revoke(revoked)
        for token in (None, "invalid", "A" * 43, self.issue(CLIENT, NOW), revoked):
            self.problem(self.client(token), "GET", "/v1/replica", 401, "AUTHENTICATION_REQUIRED")
        phone = self.client(self.phone_token)
        for route in ("/v1/commands", "/v1/agent/claim", "/v1/agent/reserve", "/v1/agent/ack", "/v1/agent/verify"):
            self.problem(phone, "POST", route, 403, "ROLE_FORBIDDEN", {})
        for route in ("/v1/aliases", "/v1/epochs"):
            self.problem(phone, "POST", route, 404, "ROUTE_UNKNOWN", {})
        self.problem(phone, "GET", "/v1/replica", 403, "ROLE_FORBIDDEN")
        self.problem(self.client(self.client_token), "POST", "/v1/observations", 403, "ROLE_FORBIDDEN", PHONE)
        self.problem(self.client(self.agent_token), "POST", "/v1/commands", 403, "ROLE_FORBIDDEN", self.command())
        for field, value in (("source_id", MAC.source_id), ("library_id", "other"), ("epoch", "spoofed"),
                             ("producer_kind", "synthetic")):
            self.problem(phone, "POST", "/v1/observations", 403, "OBSERVATION_BINDING_MISMATCH",
                         {**PHONE, field: value})
        self.problem(self.client(self.agent_token), "POST", "/v1/agent/claim", 400, "INVALID_PAYLOAD",
                     {"executor_id": "other"})
        self.problem(self.client(self.client_token), "POST", "/v1/commands", 400, "INVALID_PAYLOAD",
                     {**self.command(), "principal_id": "other"})
        create = {"operation": "create_task", "changes": {"title": "Fake"}, "target": None,
                  "parent": None, "baseline": {}}
        self.problem(self.client(self.client_token), "POST", "/v1/commands", 403, "OPERATION_FORBIDDEN",
                     {**self.command(), "intent": create})

    def test_library_principal_and_header_isolation(self):
        other_context = CommandContext("other-library", CONTEXT.principal_id)
        self.journal.register_grant(other_context, GRANT, NOW + 8 * DAY)
        self.ingestion.enroll(ObservationSource("other-library", "other-source", "epoch"))
        other = self.client(self.issue(replace(CLIENT, library_id="other-library")))
        command_id = self.submit()
        self.client(self.phone_token).request("POST", "/v1/observations", PHONE)
        self.problem(other, "GET", "/v1/commands/" + command_id, 404, "COMMAND_UNKNOWN")
        page = other.request("GET", "/v1/replica")[1]
        self.assertEqual((page["revision"], page["entities"]), (0, []))
        with closing(HTTPSConnection(HOST, self.port, context=other.context, timeout=5)) as connection:
            connection.request("GET", "/v1/commands/" + command_id,
                               headers={"Authorization": f"Bearer {other.token}", "X-Library-ID": CONTEXT.library_id,
                                        "X-Principal-ID": CONTEXT.principal_id})
            self.assertEqual(connection.getresponse().status, 404)
        same_library = self.client(self.issue(replace(CLIENT, subject="another-user")))
        self.problem(same_library, "GET", "/v1/commands/" + command_id, 404, "COMMAND_UNKNOWN")
        alien_agent = self.client(self.issue(replace(AGENT, library_id="other-library")))
        self.journal.enroll_executor("other-library", EXECUTOR)
        claim = self.claim()
        self.problem(alien_agent, "POST", "/v1/agent/reserve", 404, "COMMAND_UNKNOWN", self.reserve_payload(claim))

    def test_duplicate_observation_and_bounded_replica_read(self):
        phone = self.client(self.phone_token)
        status, first = phone.request("POST", "/v1/observations", PHONE)
        self.assertEqual((status, first["replayed"]), (201, False))
        self.assertEqual(first["receipt"]["source"]["library_id"], CONTEXT.library_id)
        status, replay = phone.request("POST", "/v1/observations", PHONE)
        self.assertEqual((status, replay["replayed"], replay["receipt"]), (200, True, first["receipt"]))
        reader = self.client(self.client_token)
        self.assertEqual(reader.request("GET", "/v1/replica")[1]["revision"], 1)
        raw = payload(MAC, 1, *(dict(task(title="sample"), native_id=f"task-{i}") for i in range(MAX_REPLICA_ENTITIES)))
        self.client(self.agent_token).request("POST", "/v1/observations", raw)
        page = reader.request("GET", f"/v1/replica?limit={MAX_REPLICA_ENTITIES}")[1]
        self.assertEqual(len(page["entities"]), MAX_REPLICA_ENTITIES)
        self.assertIsNotNone(page["next_cursor"])

    def test_invalid_oversized_and_duplicate_json_inputs(self):
        client = self.client(self.client_token)
        for data in (b"{wrong", b'{"intent":{},"intent":{}}'):
            with closing(HTTPSConnection(HOST, self.port, context=client.context, timeout=5)) as connection:
                connection.request("POST", "/v1/commands", data,
                                   {"Authorization": f"Bearer {self.client_token}", "Content-Type": "application/json"})
                response = connection.getresponse()
                self.assertEqual(response.status, 400)
                self.assertNotIn(self.client_token.encode(), response.read())
        with closing(HTTPSConnection(HOST, self.port, context=client.context, timeout=5)) as connection:
            connection.putrequest("POST", "/v1/commands")
            connection.putheader("Authorization", f"Bearer {self.client_token}")
            connection.putheader("Content-Type", "application/json")
            connection.putheader("Content-Length", str(MAX_REQUEST + 1))
            connection.endheaders()
            response = connection.getresponse()
            self.assertEqual((response.status, json.loads(response.read())["error"]), (413, "REQUEST_TOO_LARGE"))
        invalid = {**self.command(), "expires_at": "soon"}
        self.problem(client, "POST", "/v1/commands", 400, "VALIDATION_FAILED", invalid)

    def test_tls_verifies_chain_and_ip_and_connection_refusal_is_not_sent(self):
        with self.assertRaises(LinkFailure) as wrong_ca:
            self.client(self.client_token, "wrong.pem").request("GET", "/v1/replica")
        self.assertEqual(wrong_ca.exception.delivery, "not_sent")
        self.stop_server()
        with self.assertRaises(LinkFailure) as refused:
            self.client(self.client_token).request("GET", "/v1/replica")
        self.assertEqual(refused.exception.delivery, "not_sent")
        self.start_server("wrong_certificate")
        with self.assertRaises(LinkFailure) as wrong_host:
            self.client(self.client_token, "wrong.pem").request("GET", "/v1/replica")
        self.assertEqual(wrong_host.exception.delivery, "not_sent")
        self.assertEqual(self.effects(), 0)

    def test_wire_deadline_closes_a_stalled_authenticated_body(self):
        client = self.client(self.client_token)
        with closing(HTTPSConnection(HOST, self.port, context=client.context, timeout=14)) as connection:
            connection.putrequest("POST", "/v1/commands")
            connection.putheader("Authorization", f"Bearer {self.client_token}")
            connection.putheader("Content-Type", "application/json")
            connection.putheader("Content-Length", "100")
            connection.endheaders(b"{")
            with self.assertRaises(RemoteDisconnected):
                connection.getresponse()
        self.assertEqual(client.request("GET", "/v1/health")[0], 200)

    def test_concurrent_duplicate_submission_and_lost_response_after_restart(self):
        gate = Barrier(4)
        def send(_):
            gate.wait(timeout=8)
            return self.client(self.client_token).request("POST", "/v1/commands", self.command())
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(send, range(4)))
        self.assertCountEqual([status for status, _ in results], [201, 200, 200, 200])
        self.assertEqual(len({body["receipt"]["command_id"] for _, body in results}), 1)
        self.drop_next("/v1/commands")
        with self.assertRaises(LinkFailure) as lost:
            self.client(self.client_token).request("POST", "/v1/commands", self.command("lost"))
        self.assertEqual(lost.exception.delivery, "outcome_unknown")
        self.stop_server()
        self.start_server()
        status, replay = self.client(self.client_token).request("POST", "/v1/commands", self.command("lost"))
        self.assertEqual((status, replay["replayed"]), (200, True))
        changed = {**self.command("lost"), "expires_at": NOW + 6 * DAY}
        self.problem(self.client(self.client_token), "POST", "/v1/commands", 409, "IDEMPOTENCY_CONFLICT", changed)
        self.assertEqual(self.effects(), 0)

    def test_lost_claim_recovers_undispatched_but_stale_attempt_is_fenced(self):
        command_id = self.submit()
        self.drop_next("/v1/agent/claim")
        self.assertEqual(self.agent(), {"delivery": "outcome_unknown"})
        self.assertEqual(self.status(command_id)["state"], "claimed")
        self.set_clock(NOW + CLAIM_LEASE + 1)
        old_claim = self.claim()  # Fresh claim after the lost one expires.
        self.set_clock(NOW + 2 * CLAIM_LEASE + 2)
        self.assertIsNotNone(self.claim())  # Fences this now-expired attempt.
        self.problem(self.client(self.agent_token), "POST", "/v1/agent/reserve", 409, "STALE_CLAIM",
                     self.reserve_payload(old_claim))
        self.set_clock(NOW + 3 * CLAIM_LEASE + 3)
        self.assertEqual(self.agent()["verification_status"], "locally_verified")
        self.assertEqual(self.agent(), {"claim": None})
        self.assertEqual(self.effects(), 1)

    def test_lost_reservation_holds_queue_and_never_authorizes_effect(self):
        command_id = self.submit()
        self.submit("next")
        self.drop_next("/v1/agent/reserve")
        self.assertEqual(self.agent(), {"delivery": "outcome_unknown"})
        with closing(sqlite3.connect(self.root / "outbox.sqlite")) as db:
            token, = db.execute("SELECT token FROM attempts WHERE phase='reservation_unknown'").fetchone()
        self.assertEqual(self.status(command_id)["state"], "reserved")
        self.problem(self.client(self.agent_token), "POST", "/v1/agent/reserve", 409, "INVALID_TRANSITION",
                     self.reserve_payload({"token": token, "command_id": command_id}))
        self.stop_server()
        self.start_server()
        self.set_clock(NOW + CLAIM_LEASE + 1)
        self.assertEqual(self.agent()["recovery"]["state"], "uncertain")
        self.assertEqual(self.agent(), {"claim": None})
        self.assertEqual(self.status(command_id)["retry_eligibility"], "reconcile_only")
        self.assertEqual(self.effects(), 0)

    def test_reservation_never_sent_can_reclaim_after_expiry(self):
        command_id = self.submit()
        process = self.spawn_agent("pause_preflight")
        self.wait_file("preflight-ready")
        self.stop_server()
        (self.root / "preflight-release").touch()
        self.assertEqual(self.finish_agent(process), {"delivery": "not_sent"})
        with closing(sqlite3.connect(self.root / "outbox.sqlite")) as db:
            self.assertEqual(db.execute("SELECT phase FROM attempts").fetchone()[0], "reservation_not_sent")
        self.start_server()
        self.assertEqual(self.status(command_id)["state"], "claimed")
        self.set_clock(NOW + CLAIM_LEASE + 1)
        self.assertEqual(self.agent()["verification_status"], "locally_verified")
        self.assertEqual(self.effects(), 1)

    def test_agent_crash_after_effect_before_local_receipt_holds_without_reexecution(self):
        command_id = self.submit()
        process = self.spawn_agent("pause_effect")
        self.wait_file("effect-ready")
        self.clean_process(process)
        self.assertEqual(self.effects(), 1)
        self.set_clock(NOW + CLAIM_LEASE + 1)
        self.assertEqual(self.agent()["recovery"]["state"], "uncertain")
        self.assertEqual(self.agent(), {"claim": None})
        self.assertIsNone(self.status(command_id)["acknowledgment"])
        self.assertEqual(self.effects(), 1)

    def test_lost_ack_and_verification_responses_replay_outbox_after_restart(self):
        for index, operation in enumerate(("ack", "verify"), start=1):
            with self.subTest(operation=operation):
                target = TARGET if operation == "ack" else NativeRef("task", TARGET.native_id + "-second")
                command_id = self.submit(operation, target=target)
                self.drop_next("/v1/agent/" + operation)
                self.assertEqual(self.agent(), {"delivery": "outcome_unknown"})
                self.assertEqual(self.effects(), index)
                self.assertEqual(self.status(command_id)["state"], "acknowledged" if operation == "ack" else "verified")
                self.set_clock(self.now + 1)
                self.stop_server()
                self.start_server()
                self.assertEqual(self.agent()["verification_status"], "locally_verified")
                self.assertEqual(self.agent(), {"claim": None})
                self.assertEqual(self.effects(), index)
                evidence = self.status(command_id)
                self.assertIsNone(evidence["visibility"])
                self.assertNotIn("observed_at", evidence["verification"])

    def test_offline_days_then_reconnect_and_current_preflight(self):
        command_id = self.submit()
        self.client(self.phone_token).request("POST", "/v1/observations", PHONE)
        self.stop_server()
        self.set_clock(NOW + 4 * DAY)
        self.start_server()
        self.assertEqual(self.status(command_id)["state"], "queued")
        self.assertEqual(self.submit(), command_id)
        self.assertEqual(self.effects(), 0)
        self.assertEqual(self.agent()["verification_status"], "locally_verified")
        self.assertEqual(self.status(command_id)["verification"]["recorded_at"], NOW + 4 * DAY)
        self.assertEqual(self.effects(), 1)

    def test_reconnect_observes_independent_changed_target_and_blocks_dispatch(self):
        command_id = self.submit()
        self.set_clock(NOW + 4 * DAY)
        (self.root / "native-records.json").write_text(json.dumps([asdict(native_record("Changed while offline"))]))
        result = self.agent()
        self.assertEqual((result["state"], result["dispatch_authorized"]), ("conflicted", False))
        self.assertEqual(self.status(command_id)["reason"], "baseline_changed_or_unavailable")
        self.assertEqual(self.effects(), 0)

    def test_expiry_while_agent_prepares_prevents_reservation(self):
        command_id = self.submit()
        expiring = self.issue(AGENT, NOW + 1)
        process = self.spawn_agent("pause_preflight", expiring)
        self.wait_file("preflight-ready")
        self.set_clock(NOW + 1)
        (self.root / "preflight-release").touch()
        self.assertEqual(self.finish_agent(process)["status"], 401)
        self.assertEqual(self.status(command_id)["state"], "claimed")
        self.assertEqual(self.effects(), 0)
        self.set_clock(NOW + CLAIM_LEASE + 1)
        self.assertEqual(self.agent()["verification_status"], "locally_verified")
        self.assertEqual(self.effects(), 1)

    def test_revoked_command_grant_prevents_dispatch_with_a_valid_agent_credential(self):
        command_id = self.submit()
        process = self.spawn_agent("pause_preflight")
        self.wait_file("preflight-ready")
        self.journal.revoke_grant(CONTEXT, GRANT)
        (self.root / "preflight-release").touch()
        result = self.finish_agent(process)
        self.assertEqual((result["state"], result["dispatch_authorized"]), ("rejected", False))
        self.assertEqual(self.status(command_id)["reason"], "authorization_unavailable")
        self.assertEqual(self.effects(), 0)

    def test_revocation_after_effect_cannot_undo_it_and_reenrolled_token_delivers_evidence(self):
        command_id = self.submit()
        process = self.spawn_agent("pause_effect")
        self.wait_file("effect-ready")
        self.assertEqual(self.effects(), 1)
        self.credentials.revoke(self.agent_token)
        (self.root / "effect-release").touch()
        self.assertEqual(self.finish_agent(process)["status"], 401)
        self.assertEqual(self.status(command_id)["state"], "reserved")
        self.set_clock(NOW + CLAIM_LEASE + 1)
        replacement = self.issue(AGENT)
        self.assertIsNone(self.claim(replacement))
        self.assertEqual(self.status(command_id)["state"], "uncertain")
        self.assertEqual(self.agent(token=replacement)["verification_status"], "locally_verified")
        self.assertEqual(self.effects(), 1)
        self.stop_server()
        self.assertNotIn(self.agent_token, self.server_stderr)
