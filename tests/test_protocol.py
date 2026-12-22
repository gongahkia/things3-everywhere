import json
import os
from pathlib import Path
import selectors
import shutil
import subprocess
import sys
import tempfile
import unittest

from things3_everywhere.cli import summarize
from things3_everywhere.errors import BridgeError
from things3_everywhere.safety import WritePolicy
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import TOOL_DEFINITIONS, dispatch
from test_service import FakeAdapter, sample


class ProtocolTests(unittest.TestCase):
    def start(self, enabled=False, missing_app=False, source_root=None):
        env = {**os.environ, "TEST_ENABLE_FAKE_WRITES": "true" if enabled else "false"}
        env["THINGS_ALLOW_WRITES"] = "false"
        env["THINGS_TOOLSET"] = "detailed"
        self.synthetic = not missing_app
        command = [sys.executable, str(Path(__file__).with_name("fake_server.py"))]
        if source_root is not None:
            self.synthetic = False
            env['PYTHONPATH'] = str(source_root)
            command = [sys.executable, '-m', 'things3_everywhere.server']
        if missing_app:
            # The live backend checks only this deliberately absent fixture path.
            # No installed-app search, launch, sdef, or permission prompt is needed.
            directory = tempfile.TemporaryDirectory()
            self.addCleanup(directory.cleanup)
            env["THINGS_APP_PATH"] = str(Path(directory.name) / "AbsentFixture.app")
            command = [sys.executable, "-m", "things3_everywhere.server"]
        self.process = subprocess.Popen(command,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                        text=True, env=env)
        self.sequence = 0
        self.addCleanup(self.stop)
        result = self.request("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                                            "clientInfo": {"name": "synthetic-test", "version": "1"}})
        self.assertIn("serverInfo", result["result"])
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def stop(self):
        process = getattr(self, "process", None)
        if process is None:
            return
        if process.poll() is None:
            process.stdin.close()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
                self.fail("Fake MCP server failed to stop on stdin EOF")
        stderr = process.stderr.read()
        stdout = process.stdout.read()
        process.stdout.close()
        process.stderr.close()
        self.process = None
        self.assertEqual(process.returncode, 0)
        self.assertEqual(stdout, "", "Unexpected stdout outside requested protocol replies")
        if self.synthetic:
            self.assertIn("details suppressed", stderr)
            self.assertIn("Synthetic MCP fixture", stderr)
        self.assertNotIn("PRIVATE_LOG_SENTINEL", stderr)
        self.assertNotIn("secret synthetic notes", stderr)

    @unittest.skipUnless(sys.platform == "darwin", "Missing-app production preflight requires macOS")
    def test_production_live_backend_missing_app_is_structured_without_fallback(self):
        self.start(missing_app=True)
        self.assertEqual(len(self.request("tools/list", {})["result"]["tools"]), len(TOOL_DEFINITIONS))
        for name, arguments in [
            ("things_today", {"limit": 2}), ("things_inbox", {"limit": 2}),
            ("things_search", {"query": "synthetic-absent-marker", "limit": 2}),
            ("things_get_task", {"id": "synthetic-absent-id"}),
            ("things_get_tasks", {"ids": ["synthetic-absent-id"]}),
        ]:
            result = self.call(name, arguments)
            self.assertTrue(result["isError"])
            body = result["structuredContent"]
            self.assertEqual(set(body), {"error"})
            self.assertEqual(body["error"]["code"], "APP_NOT_FOUND")
            self.assertEqual(body["error"]["outcome"], "not_attempted")
            self.assertIn("THINGS_APP_PATH", body["error"]["message"])
            self.assertNotIn("AbsentFixture", json.dumps(body))
        # The same process still responds after the dependency errors.
        self.assertEqual(len(self.request("tools/list", {})["result"]["tools"]), len(TOOL_DEFINITIONS))

    def send(self, message):
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()

    def request(self, method, params):
        self.sequence += 1
        self.send({"jsonrpc": "2.0", "id": self.sequence, "method": method, "params": params})
        with selectors.DefaultSelector() as selector:
            selector.register(self.process.stdout, selectors.EVENT_READ)
            self.assertTrue(selector.select(timeout=15), "MCP response timed out")
            line = self.process.stdout.readline()
        result = json.loads(line)
        self.assertEqual(result["jsonrpc"], "2.0")
        self.assertEqual(result["id"], self.sequence)
        return result

    def call(self, name, arguments):
        result = self.request("tools/call", {"name": name, "arguments": arguments})["result"]
        self.assertEqual(json.loads(result["content"][0]["text"]), result["structuredContent"])
        return result

    def test_stdio_handshake_reads_defaults_and_all_mutation_gates(self):
        self.start()
        tools = self.request("tools/list", {})["result"]["tools"]
        self.assertEqual(len(tools), len(TOOL_DEFINITIONS))
        self.assertEqual({t["name"] for t in tools}, {t["name"] for t in TOOL_DEFINITIONS})
        for name in ("things_today", "things_inbox"):
            self.assertFalse(self.call(name, {})["isError"])
        self.assertEqual(self.call("things_search", {"query": "not present"})["structuredContent"]["count"], 0)
        self.assertEqual(self.call("things_get_task", {"id": "missing"})["structuredContent"]["error"]["code"], "NOT_FOUND")
        self.assertEqual(self.call("things_get_task", {"id": "synthetic-a"})["structuredContent"]["task"]["id"], "synthetic-a")
        for name, arguments in [("things_create_task", {"fields": {"title": "T"}}),
                                ("things_update_task", {"id": "synthetic-a", "fields": {"notes": "New"}}),
                                ("things_complete_task", {"id": "synthetic-a"})]:
            preview = self.call(name, arguments)
            self.assertEqual(preview["structuredContent"]["outcome"], "preview")
            denied = self.call(name, {**arguments, "execution": "execute"})
            self.assertTrue(denied["isError"])
            self.assertEqual(denied["structuredContent"]["error"]["code"], "READ_ONLY")
        denied = self.call("things_delete_task", {"id": "synthetic-a", "execution": "execute"})
        self.assertEqual(denied["structuredContent"]["error"]["code"], "READ_ONLY")
        unknown = self.call("things_empty_trash", {})
        self.assertEqual(unknown["structuredContent"]["error"]["code"], "UNKNOWN_TOOL")
        invalid = self.call("things_get_task", {"id": "PRIVATE_INPUT_SENTINEL ", "extra": "private notes"})
        self.assertNotIn("PRIVATE_INPUT_SENTINEL", json.dumps(invalid))
        self.assertNotIn("private notes", json.dumps(invalid))
        malformed = self.request("tools/call", {"name": "things_get_task", "arguments": ["PRIVATE_INPUT_SENTINEL"]})
        self.assertEqual(malformed["error"]["code"], -32602)
        self.assertNotIn("PRIVATE_INPUT_SENTINEL", json.dumps(malformed))

    def test_fake_execution_and_preview_even_with_opt_in(self):
        self.start(enabled=True)
        preview = self.call("things_update_task", {"id": "synthetic-a", "fields": {"notes": "Changed"}})
        self.assertEqual(preview["structuredContent"]["outcome"], "preview")
        before = self.call("things_get_task", {"id": "synthetic-a"})["structuredContent"]["task"]
        self.assertEqual(before["notes"], "Original notes")
        changed = self.call("things_update_task", {"id": "synthetic-a", "fields": {"notes": ""}, "execution": "execute"})
        self.assertEqual(changed["structuredContent"]["outcome"], "verified")
        self.assertEqual(changed["structuredContent"]["task"]["notes"], "")
        self.assertEqual(changed["structuredContent"]["task"]["deadline"], "2030-04-05")
        completed = self.call("things_complete_task", {"id": "synthetic-a", "execution": "execute"})
        self.assertEqual(completed["structuredContent"]["task"]["status"], "completed")
        created = self.call("things_create_task", {"fields": {"title": "Synthetic 雪", "notes": '"\\\nUnicode 🐢'}, "execution": "execute"})
        self.assertEqual(created["structuredContent"]["outcome"], "verified")

    def test_destination_creation_preview_and_execute_over_stdio(self):
        self.start(enabled=True)
        for destination in ({"kind": "builtin", "id": "Inbox"},
                            {"kind": "project", "id": "synthetic-project"},
                            {"kind": "area", "id": "synthetic-area"}):
            args = {"fields": {"title": "Synthetic destination task"}, "destination": destination}
            preview = self.call("things_create_task", args)
            self.assertFalse(preview["isError"])
            self.assertEqual(preview["structuredContent"]["normalized_request"], args)
            self.assertEqual(preview["structuredContent"]["creation_backend"],
                             {"builtin": "applescript", "project": "things_url", "area": "things_url"}[destination["kind"]])
            result = self.call("things_create_task", {**args, "execution": "execute"})
            self.assertFalse(result["isError"])
            self.assertEqual(result["structuredContent"]["destination"], destination)
        for args in ({"fields": {"title": "T"}, "destination": {"kind": "builtin", "id": "Today"}},
                     {"fields": {"title": "T"}, "destination": {"kind": "project", "id": "p", "name": "conflict"}}):
            self.assertTrue(self.call("things_create_task", args)["isError"])

    def test_area_optional_fields_remain_blocked_over_stdio(self):
        self.start(enabled=True)
        for extra in ({"notes": ""}, {"tags": []}, {"deadline": "2032-02-29"}):
            args = {"fields": {"title": "Synthetic", **extra},
                    "destination": {"kind": "area", "id": "synthetic-area"}}
            preview = self.call("things_create_task", args)["structuredContent"]
            self.assertEqual(preview["creation_backend"], "things_url")
            self.assertEqual(preview["execution_blockers"], ["AREA_FIELDS_UNVERIFIED"])
            self.assertEqual(preview["normalized_request"]["fields"], args["fields"])
            rejected = self.call("things_create_task", {**args, "execution": "execute"})
            self.assertEqual(rejected["structuredContent"]["error"]["code"], "UNSUPPORTED_CREATION_COMBINATION")

    def test_project_optional_fields_over_stdio(self):
        self.start(enabled=True)
        for optional in ({"notes": ""}, {"tags": []}, {"deadline": "2032-02-29"},
                         {"notes": "雪\nSecond & %", "tags": ["Example"], "deadline": "2032-02-29"}):
            args = {"fields": {"title": "Synthetic", **optional},
                    "destination": {"kind": "project", "id": "synthetic-project"}}
            preview = self.call("things_create_task", args)["structuredContent"]
            self.assertEqual(preview["execution_blockers"], [])
            self.assertEqual(preview["normalized_request"]["fields"], args["fields"])
            result = self.call("things_create_task", {**args, "execution": "execute"})
            self.assertFalse(result["isError"])
            self.assertTrue(result["structuredContent"]["content_verified"])

    def test_project_notes_limit_reports_selected_backend_over_stdio(self):
        self.start(enabled=True)
        for size in (10001, 20001):
            result = self.call("things_create_task", {"fields": {"title": "T", "notes": "x"*size},
                "destination": {"kind": "project", "id": "synthetic-project"}, "execution": "execute"})
            self.assertEqual(result["structuredContent"]["error"]["code"], "URL_NOTES_LIMIT")
            self.assertIn("10000", result["structuredContent"]["error"]["message"])
        preview = self.call("things_create_task", {"fields": {"title": "T", "notes": "x"*20000}})["structuredContent"]
        self.assertEqual(preview["backend_limits"]["notes_characters"], 20000)

    def test_destination_preview_readonly_over_stdio(self):
        self.start()
        for kind in ("project", "area"):
            args = {"fields": {"title": "Synthetic"}, "destination": {"kind": kind, "id": "synthetic-container"}}
            result = self.call("things_create_task", args)
            self.assertIn("READ_ONLY", result["structuredContent"]["execution_blockers"])
            rejected = self.call("things_create_task", {**args, "execution": "execute"})
            self.assertEqual(rejected["structuredContent"]["error"]["code"], "READ_ONLY")

    def test_workspace_pagination_and_filters_over_stdio(self):
        self.start()
        first = self.call('things_query_tasks', {'scope': {'kind': 'builtin', 'id': 'Inbox'}, 'page_size': 100})
        self.assertFalse(first['isError'])
        self.assertEqual(first['structuredContent']['count'], 100)
        second = self.call('things_query_tasks', {'scope': {'kind': 'builtin', 'id': 'Inbox'}, 'page_size': 100,
                                                'cursor': first['structuredContent']['next_cursor']})
        self.assertFalse(second['isError'])
        self.assertNotEqual(first['structuredContent']['tasks'][0]['id'], second['structuredContent']['tasks'][0]['id'])
        for kind in ('builtin', 'project', 'area', 'tag'):
            self.assertFalse(self.call('things_list_collections', {'kind': kind})['isError'])
        self.assertEqual(self.call('things_query_tasks', {'scope': {'kind': 'builtin', 'id': 'Logbook'}})[
            'structuredContent']['count'], 0)
        position = second['structuredContent']['next_cursor']
        self.stop()
        self.start()
        restarted = self.call('things_query_tasks', {'scope': {'kind': 'builtin', 'id': 'Inbox'},
                                                    'page_size': 100, 'cursor': position})
        self.assertEqual(restarted['structuredContent']['error']['code'], 'CURSOR_INSTANCE_MISMATCH')

    def test_manual_clear_deadline_over_stdio_without_writes(self):
        self.start()
        arguments = {'id': 'synthetic-a', 'operation': 'clear_deadline'}
        for value in (None, '', '2030-04-05'):
            rejected = self.call('things_prepare_manual_change', {**arguments, 'value': value})
            self.assertTrue(rejected['isError'])
            self.assertEqual(rejected['structuredContent']['error']['code'], 'INVALID_INPUT')
        proposal = self.call('things_prepare_manual_change', arguments)
        self.assertFalse(proposal['isError'])
        body = proposal['structuredContent']
        self.assertEqual(body['current'], {'deadline': '2030-04-05'})
        self.assertEqual(body['proposed'], {'deadline': None})
        self.assertFalse(body['mutated'])
        self.assertFalse(body['automatic_execution'])
        token = body['session_id']
        result = self.call('things_verify_manual_change', {'session_id': token})['structuredContent']
        self.assertEqual(result['reason'], 'PROPOSED_VALUE_NOT_OBSERVED')
        self.assertEqual(self.call('things_verify_manual_change', {'session_id': token})[
            'structuredContent']['reason'], 'SESSION_CONSUMED')
        self.assertFalse(self.call('things_server_info', {})['structuredContent']['writes_enabled'])

    def test_manual_cancel_over_stdio_without_writes_or_reveal(self):
        self.start()
        arguments = {'id': 'synthetic-a', 'operation': 'cancel'}
        for value in (None, '', 'canceled'):
            rejected = self.call('things_prepare_manual_change', {**arguments, 'value': value})
            self.assertTrue(rejected['isError'])
            self.assertEqual(rejected['structuredContent']['error']['code'], 'INVALID_INPUT')
        body = self.call('things_prepare_manual_change', arguments)['structuredContent']
        self.assertEqual(body['outcome'], 'prepared')
        self.assertEqual(body['current'], {'status': 'open'})
        self.assertEqual(body['proposed'], {'status': 'canceled'})
        self.assertEqual(body['preserve_fields'], ['title', 'notes', 'tags', 'deadline'])
        self.assertFalse(body['mutated'])
        self.assertFalse(body['automatic_execution'])
        result = self.call('things_verify_manual_change', {'session_id': body['session_id']})['structuredContent']
        self.assertEqual(result['reason'], 'PROPOSED_VALUE_NOT_OBSERVED')
        self.assertEqual(self.call('things_verify_manual_change', {'session_id': body['session_id']})[
            'structuredContent']['reason'], 'SESSION_CONSUMED')
        info = self.call('things_server_info', {})['structuredContent']
        self.assertEqual(info['schema_version'], 'tranche39.2')
        self.assertFalse(info['writes_enabled'])
        self.assertEqual(info['handoffs']['active_sessions'], 0)

    def test_manual_movement_over_stdio_is_typed_readonly_and_consumed(self):
        self.start()
        arguments = {'id': 'synthetic-a', 'operation': 'move',
                     'destination': {'kind': 'project', 'id': 'project-a'}}
        for changes in ({'destination': None}, {'value': None}, {'value': 'project-a'},
                        {'destination': {'kind': 'builtin', 'id': 'Inbox'}}):
            rejected = self.call('things_prepare_manual_change', {**arguments, **changes})
            self.assertTrue(rejected['isError'])
            self.assertEqual(rejected['structuredContent']['error']['code'], 'INVALID_INPUT')
        prepared = self.call('things_prepare_manual_change', arguments)
        self.assertFalse(prepared['isError'])
        body = prepared['structuredContent']
        self.assertEqual(body['outcome'], 'prepared')
        self.assertEqual(body['current'], {'project_id': None, 'area_id': None})
        self.assertEqual(body['proposed'], {'project_id': 'project-a', 'area_id': None})
        self.assertEqual(body['destination']['kind'], 'project')
        self.assertFalse(body['automatic_execution'])
        self.assertFalse(body['mutated'])
        self.assertNotIn('notes', body['destination'])
        result = self.call('things_verify_manual_change', {'session_id': body['session_id']})['structuredContent']
        self.assertEqual(result['outcome'], 'mismatched')
        self.assertFalse(result['placement_verified'])
        self.assertTrue(result['content_fields_preserved'])
        self.assertFalse(result['observed_tags_changed'])
        self.assertEqual(self.call('things_verify_manual_change', {'session_id': body['session_id']})[
            'structuredContent']['reason'], 'SESSION_CONSUMED')
        info = self.call('things_server_info', {})['structuredContent']
        self.assertEqual(info['schema_version'], 'tranche39.2')
        self.assertFalse(info['writes_enabled'])
        self.assertEqual(info['handoffs']['active_sessions'], 0)

    def test_manual_handoff_over_stdio_without_writes(self):
        self.start()
        proposal = self.call("things_prepare_manual_change", {
            "id": "synthetic-a", "operation": "rename", "value": "New"})
        self.assertFalse(proposal["isError"])
        token = proposal["structuredContent"]["session_id"]
        self.assertEqual(self.call("things_reveal_manual_change", {"session_id": token})[
            "structuredContent"]["outcome"], "revealed")
        self.assertEqual(self.call("things_verify_manual_change", {"session_id": token})[
            "structuredContent"]["outcome"], "mismatched")
        self.assertEqual(self.call("things_verify_manual_change", {"session_id": token})[
            "structuredContent"]["outcome"], "inconclusive")

    def test_manual_handoff_observes_synthetic_external_edit(self):
        self.start(enabled=True)
        token = self.call("things_prepare_manual_change", {
            "id": "synthetic-a", "operation": "rename", "value": "New"})["structuredContent"]["session_id"]
        self.call("things_update_task", {"id": "synthetic-a", "fields": {"title": "New"}, "execution": "execute"})
        self.assertEqual(self.call("things_verify_manual_change", {"session_id": token})[
            "structuredContent"]["outcome"], "verified")

    def test_runtime_identity_across_stdio_restart(self):
        self.start()
        first = self.call('things_server_info', {})['structuredContent']
        second = self.call('things_server_info', {})['structuredContent']
        compact = self.call('things_server_info', {'compact': True})
        self.assertEqual(compact['structuredContent']['instance_id'], first['instance_id'])
        self.assertNotIn('capabilities', compact['structuredContent'])
        self.assertEqual(first['instance_id'], second['instance_id'])
        self.assertFalse(first['writes_enabled'])
        self.stop()
        self.start()
        third = self.call('things_server_info', {})['structuredContent']
        self.assertNotEqual(first['instance_id'], third['instance_id'])
        self.assertEqual(third['handoffs']['active_sessions'], 0)

    def test_source_drift_and_reconnection_in_isolated_production_process(self):
        from things3_everywhere import diagnostics
        with tempfile.TemporaryDirectory() as folder:
            package = Path(folder) / 'things3_everywhere'
            shutil.copytree(Path(diagnostics.__file__).parent, package,
                            ignore=shutil.ignore_patterns('__pycache__'))
            self.start(source_root=folder)
            tools = self.request('tools/list', {})['result']['tools']
            self.assertEqual(len(tools), len(TOOL_DEFINITIONS))
            first = self.call('things_server_info', {})['structuredContent']
            self.assertEqual(first['schema_version'], 'tranche39.2')
            self.assertFalse(first['source']['disk_changed_since_start'])
            source = package / 'diagnostics.py'
            source.write_text(source.read_text().replace("'tranche39.2'", "'synthetic-reconnected-schema'"))
            stale = self.call('things_server_info', {})['structuredContent']
            self.assertEqual(first['instance_id'], stale['instance_id'])
            self.assertEqual(first['schema_version'], stale['schema_version'])
            self.assertEqual(first['source']['disk_hash_at_start'], stale['source']['disk_hash_at_start'])
            self.assertTrue(stale['source']['disk_changed_since_start'])
            self.assertEqual(stale['source']['evidence'], 'startup_disk_only_not_loaded_code')
            self.stop()
            self.start(source_root=folder)
            fresh = self.call('things_server_info', {})['structuredContent']
            self.assertNotEqual(first['instance_id'], fresh['instance_id'])
            self.assertEqual(fresh['schema_version'], 'synthetic-reconnected-schema')
            self.assertNotEqual(first['source']['disk_hash_at_start'], fresh['source']['disk_hash_at_start'])
            self.assertFalse(fresh['source']['disk_changed_since_start'])
            self.assertFalse(fresh['writes_enabled'])
            self.assertEqual(fresh['handoffs']['active_sessions'], 0)
            self.stop()

    def test_manual_completion_of_synthetic_logged_task(self):
        self.start(enabled=True)
        token = self.call('things_prepare_manual_change', {
            'id': 'synthetic-a', 'operation': 'complete'})['structuredContent']['session_id']
        self.assertEqual(self.call('things_reveal_manual_change', {'session_id': token})[
            'structuredContent']['outcome'], 'revealed')
        # this fixture-only write simulates the external human completion.
        self.call('things_complete_task', {'id': 'synthetic-a', 'execution': 'execute'})
        result = self.call('things_verify_manual_change', {'session_id': token})['structuredContent']
        self.assertEqual(result['outcome'], 'verified')
        self.assertEqual(result['changed_fields'], ['status'])
        self.assertEqual(result['unexpected_fields'], [])
        self.assertFalse(result['mutated'])
        self.assertEqual(self.call('things_verify_manual_change', {'session_id': token})[
            'structuredContent']['reason'], 'SESSION_CONSUMED')

    def test_dispatch_sanitizes_failures_and_rejects_unknown_fields(self):
        adapter = FakeAdapter([sample()])
        service = ThingsService(adapter, WritePolicy(True))
        for code in ("PERMISSION_DENIED", "TIMEOUT"):
            def fail(*args):
                raise BridgeError(code, "Synthetic failure.")
            adapter.get_task = fail
            result, is_error = dispatch(service, "things_get_task", {"id": "synthetic-a"})
            self.assertTrue(is_error)
            self.assertEqual(result["error"]["code"], code)
        def unexpected(*args):
            raise RuntimeError("PRIVATE_SENTINEL")
        adapter.get_task = unexpected
        result, is_error = dispatch(service, "things_get_task", {"id": "synthetic-a"})
        self.assertTrue(is_error)
        self.assertNotIn("PRIVATE_SENTINEL", json.dumps(result))
        result, _ = dispatch(service, "things_create_task", {"fields": {"title": "T", "start_date": "2030-01-01"}})
        self.assertEqual(result["error"]["code"], "UNSUPPORTED_FIELD")

    def test_cli_summary_omits_personal_content(self):
        task = sample().public()
        result = summarize({"tasks": [task], "count": 1, "limit": 5, "has_more": False})
        self.assertEqual(result, {"count": 1, "limit": 5, "has_more": False})
        self.assertEqual(summarize({"task": task}), {"count": 1, "outcome": "read"})


    def test_handoff_instance_changes_after_stdio_process_replacement(self):
        self.start()
        token = self.call('things_prepare_manual_change', {
            'id': 'synthetic-a', 'operation': 'replace_notes', 'value': 'Synthetic\n雪'})['structuredContent']['session_id']
        self.stop()
        self.start()
        result = self.call('things_verify_manual_change', {'session_id': token})['structuredContent']
        self.assertEqual(result['outcome'], 'inconclusive')
        self.assertEqual(result['reason'], 'SESSION_INSTANCE_MISMATCH')
        self.assertFalse(result['mutated'])

if __name__ == "__main__":
    unittest.main()
