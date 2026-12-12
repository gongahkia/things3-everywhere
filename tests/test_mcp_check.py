"""Diagnostic tests: synthetic transport or deliberately absent app fixture only."""

from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import anyio
from mcp import StdioServerParameters

from fake_server import FailOnWriteAdapter
from scripts import check_mcp
from scripts.check_mcp import CheckFailed, LIMIT, PageSamples, call, check_session, read_check_args
from test_service import sample
from things3_everywhere.server import tool_result
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import TOOL_DEFINITIONS, dispatch
from things3_everywhere.workspace import WorkspaceReads


ROOT = Path(__file__).resolve().parents[1]


class SyntheticSession:
    def __init__(self, page=None):
        self.page = page or {"tasks": [], "count": 0, "limit": LIMIT, "has_more": False}
        self.calls = []

    async def initialize(self):
        return SimpleNamespace(serverInfo=SimpleNamespace(name="things3-everywhere"))

    async def list_tools(self):
        return SimpleNamespace(tools=[SimpleNamespace(**t) for t in TOOL_DEFINITIONS])

    async def call_tool(self, name, arguments):
        if name not in {"things_today", "things_inbox", "things_search", "things_get_task", "things_server_info"}:
            raise AssertionError("Diagnostic attempted mutation")
        self.calls.append((name, arguments))
        body = ({"instance_id": "synthetic-instance", "writes_enabled": False,
                 "handoffs": {"ttl_seconds": 900}, "schema_version": "synthetic"}
                if name == "things_server_info" else deepcopy(self.page))
        return SimpleNamespace(structuredContent=body, isError=False,
                               content=[SimpleNamespace(type="text", text=json.dumps(body))])


class RecordingSession(SyntheticSession):
    """Exercise the live checker branches against an in-memory, synthetic service."""
    def __init__(self):
        super().__init__()
        self.service = ThingsService(FailOnWriteAdapter([sample()], enabled=False))

    async def call_tool(self, name, arguments):
        self.calls.append((name, deepcopy(arguments)))
        return tool_result(*dispatch(self.service, name, arguments))


class McpCheckUnitTests(unittest.IsolatedAsyncioTestCase):
    def test_live_note_reads_require_an_explicit_flag(self):
        self.assertEqual(read_check_args("", ["--live"]), (False, False))
        self.assertEqual(read_check_args("", ["--live", "--include-notes"]), (False, True))
        self.assertEqual(read_check_args("", ["--fake"]), (True, True))
        for flags in (["--live", "--include"], ["--include-notes"], ["--fake", "--include-notes"]):
            with patch("sys.stderr"), self.assertRaises(SystemExit) as error:
                read_check_args("", flags)
            self.assertEqual(error.exception.code, 2)

    async def test_checker_requests_and_reports_respect_note_selection(self):
        with patch.dict(sys.modules, {"check_mcp": check_mcp}):
            from scripts import check_batch, check_projections, check_workspace
        for checker, options, expected in (
            (check_session, {}, {"things_get_task"}),
            (check_workspace.check_workspace, {"fake": False}, {"things_query_tasks", "things_get_collection"}),
            (check_batch.check_session, {"fake": False}, {"things_get_task", "things_get_tasks"}),
            (check_projections.check_session, {}, {"things_today", "things_inbox", "things_search",
                                                    "things_get_task", "things_get_collection"}),
        ):
            for notes in (False, True):
                with self.subTest(checker=checker.__module__, notes=notes), patch("things3_everywhere.diagnostics.find_app"):
                    session, checks = RecordingSession(), {}
                    extra = AsyncMock(side_effect=AssertionError("Unexpected extra sample session"))
                    kwargs = dict(options)
                    if checker is check_workspace.check_workspace:
                        kwargs["pages"] = PageSamples(session, extra, checks)
                    await checker(session, checks, include_notes=notes, **kwargs)
                    requested = {name for name, args in session.calls
                                 if args.get("include_notes", name == "things_get_task")}
                    self.assertEqual(requested, expected if notes else set())
                    self.assertFalse(any("notes_contains" in args.get("filters", {}) for _, args in session.calls))
                    self.assertEqual(session.service.adapter.mutation_attempts, 0)
                    if not notes and checker in (check_batch.check_session, check_projections.check_session):
                        self.assertEqual(checks["note_comparisons"]["status"], "SKIPPED")
                    for secret in ("Original notes", "Explicit notes", "Synthetic project notes", "synthetic-a", "task-0000"):
                        self.assertNotIn(secret, json.dumps(checks))

    async def test_busy_checkers_keep_continuations_on_their_original_stdio_session(self):
        params = StdioServerParameters(
            command=sys.executable, args=[str(ROOT / "tests/fake_server.py")], cwd=str(ROOT),
            env={"THINGS_ALLOW_WRITES": "false", "TEST_ENABLE_FAKE_WRITES": "false"})
        checks = {}
        args = {"scope": {"kind": "builtin", "id": "Inbox"}, "page_size": 1}
        with anyio.fail_after(30), open(os.devnull, "w") as stderr:
            async with check_mcp.sampling_session(params, stderr, checks) as (session, pages):
                await session.initialize()
                initial = [await pages.read("things_query_tasks", args) for _ in range(WorkspaceReads.CAPACITY)]
                self.assertIsNone(pages.extra)
                additional = await pages.read("things_query_tasks", args)
                self.assertEqual(checks, {"sampling": {"read_only_sessions": 2}})
                for page in (initial[0], additional):
                    next_page = await pages.read("things_query_tasks", {**args, "cursor": page["next_cursor"]})
                    self.assertEqual(next_page["tasks"][0]["id"], "task-0001")

    async def test_extra_session_must_be_read_only_before_it_can_sample(self):
        primary, extra = RecordingSession(), RecordingSession()
        extra.service.approved_creation = True
        pages = PageSamples(primary, AsyncMock(return_value=extra), {})
        with patch("things3_everywhere.diagnostics.find_app"), patch.object(WorkspaceReads, "CAPACITY", 1):
            await pages.read("things_list_collections", {"kind": "builtin", "page_size": 1})
            with self.assertRaises(CheckFailed):
                await pages.read("things_list_collections", {"kind": "tag", "page_size": 1})
        self.assertEqual(extra.calls, [("things_server_info", {"compact": True})])

    async def test_empty_results_skip_lookup_and_format_digest_without_mutation(self):
        session, checks = SyntheticSession(), {}
        await check_session(session, checks)
        self.assertEqual(checks["things_get_task"]["status"], "SKIPPED")
        self.assertEqual(checks["digest"]["status"], "PASS")
        self.assertEqual([name for name, _ in session.calls],
                         ["things_server_info", "things_server_info", "things_today", "things_inbox", "things_search"])
        for name, arguments in session.calls:
            if name == "things_server_info":
                self.assertEqual(arguments, {"compact": True})
                continue
            self.assertEqual(arguments["limit"], 3)
            self.assertFalse(arguments["include_notes"])

    async def test_malformed_success_is_rejected(self):
        cases = [
            {"tasks": [], "count": 1, "limit": LIMIT, "has_more": False},
            {"tasks": [], "count": 0, "limit": True, "has_more": False},
            {"tasks": [{"title": "PRIVATE_SYNTHETIC_CONTENT"}], "count": 1,
             "limit": LIMIT, "has_more": False},
        ]
        for page in cases:
            with self.subTest(page_shape=list(page)):
                with self.assertRaises(CheckFailed) as caught:
                    await check_session(SyntheticSession(page), {})
                self.assertEqual(caught.exception.code, "INVALID_RESPONSE")
                self.assertNotIn("PRIVATE_SYNTHETIC_CONTENT", str(caught.exception))

    async def test_unknown_error_detail_cannot_enter_public_diagnostic(self):
        class ErrorSession:
            async def call_tool(self, name, arguments):
                body = {"error": {"code": "PRIVATE_SYNTHETIC_CODE", "message": "PRIVATE_NOTES"}}
                return SimpleNamespace(structuredContent=body, isError=True,
                                       content=[SimpleNamespace(type="text", text=json.dumps(body))])
        with self.assertRaises(CheckFailed) as caught:
            await call(ErrorSession(), "things_today", {"limit": 3})
        self.assertEqual(caught.exception.code, "TOOL_ERROR")
        self.assertNotIn("PRIVATE", str(caught.exception))


class McpCheckCliTests(unittest.TestCase):
    def run_check(self, *args, app_path=None):
        env = {**os.environ, "THINGS_ALLOW_WRITES": "false", "TEST_ENABLE_FAKE_WRITES": "false"}
        if app_path:
            env["THINGS_APP_PATH"] = str(app_path)
        return subprocess.run([sys.executable, str(ROOT / "scripts/check_mcp.py"), *args],
                              cwd=ROOT, env=env, capture_output=True, text=True, timeout=30)

    def test_fake_counts_only_through_production_main(self):
        result = self.run_check("--fake")
        self.assertEqual(result.returncode, 0)
        body = json.loads(result.stdout)
        self.assertEqual(body["source"], "synthetic")
        self.assertEqual(body["status"], "PASS")
        self.assertEqual(body["checks"]["things_today"]["count"], 2)
        self.assertEqual(body["checks"]["things_get_task"]["status"], "PASS")
        self.assertTrue(body["checks"]["things_get_task"]["notes_requested"])
        self.assertEqual(body["telegram_requests"], 0)
        self.assertFalse(body["writes_enabled"])
        for private in ("synthetic-a", "Duplicate title", "Original notes", "PRIVATE_LOG_SENTINEL"):
            self.assertNotIn(private, result.stdout + result.stderr)
        self.assertEqual(result.stderr, "")

    @unittest.skipUnless(sys.platform == "darwin", "Missing-app preflight requires macOS")
    def test_live_backend_absent_fixture_is_blocked_without_fake_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.run_check("--live", app_path=Path(directory) / "AbsentFixture.app")
        self.assertEqual(result.returncode, 1)
        body = json.loads(result.stdout)
        self.assertEqual(body["source"], "live_read_only")
        self.assertEqual(body["status"], "BLOCKED")
        self.assertEqual(body["error_code"], "APP_NOT_FOUND")
        self.assertEqual(set(body["checks"]), {"transport", "server_info"})
        self.assertNotIn("AbsentFixture", result.stdout + result.stderr)
        self.assertEqual(result.stderr, "")

    def test_mode_must_be_explicit(self):
        for args in ((), ("--fake", "--live")):
            result = self.run_check(*args)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
