"""One-shot CLI pagination uses the regular workspace contract and synthetic data."""

from contextlib import redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import Mock, patch

from things3_everywhere import cli
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import METHODS
from tag_usage_fixture import TagUsageFixture
from workspace_fixture import WorkspaceFixture


SCOPE = {"kind": "builtin", "id": "Inbox"}


class CliPaginationTests(unittest.TestCase):
    def call(self, service, tool, arguments, *, summary=False, status=0):
        argv = ["things", "call", tool, "--all-pages"]
        if summary:
            argv.append("--summary")
        with (patch.object(cli, "live_service", return_value=service) as factory,
              patch("sys.argv", argv), patch("sys.stdin", StringIO(json.dumps(arguments))),
              redirect_stdout(StringIO()) as output, self.assertRaises(SystemExit) as exit_status):
            cli.main()
        if service is None:
            factory.assert_not_called()
        else:
            factory.assert_called_once_with(read_only=True)
        self.assertEqual(exit_status.exception.code, status, output.getvalue())
        return json.loads(output.getvalue())

    def test_complete_walk_and_empty_result(self):
        for count, pages in ((0, 1), (1, 1), (100, 1), (205, 3), (500, 5)):
            with self.subTest(count=count):
                adapter = WorkspaceFixture(count)
                service = ThingsService(adapter)
                body = self.call(service, "things_query_tasks", {"scope": SCOPE})
                self.assertEqual([r["id"] for r in body["tasks"]], [r[0] for r in adapter.rows])
                self.assertEqual(body["count"], count)
                self.assertEqual(body["page_size"], 100)
                self.assertEqual(body["pages_read"], pages)
                self.assertEqual(len(adapter.scan_calls), pages)
                self.assertEqual(body["consistency"], "bounded_rescan_non_atomic")
                self.assertFalse(body["has_more"])
                self.assertIsNone(body["next_cursor"])
                self.assertEqual(service.workspace._cursors, {})
                self.assertEqual(adapter.notes_calls, [])

    def test_sort_filters_and_notes_preserved_on_continuation(self):
        adapter = WorkspaceFixture(4)
        for row, title in zip(adapter.rows, ("Match B", "Other", "Match C", "Match A"), strict=True):
            row[1] = title
        request = {"scope": SCOPE, "filters": {"title_contains": "Match"}, "sort": "title_desc",
                   "include_notes": True, "page_size": 2}
        body = self.call(ThingsService(adapter), "things_query_tasks", request)
        self.assertEqual([t["title"] for t in body["tasks"]], ["Match C", "Match B", "Match A"])
        self.assertTrue(all(t["notes"] for t in body["tasks"]))
        self.assertEqual(adapter.notes_calls, [["task-0002", "task-0000"], ["task-0003"]])
        summary = self.call(ThingsService(adapter), "things_query_tasks", request, summary=True)
        self.assertEqual(summary, {"count": 3, "page_size": 2, "pages_read": 2, "has_more": False,
                                   "matched_count": 3, "scanned_count": 4})

    def test_project_counts_and_tag_observations_are_not_summed_across_pages(self):
        adapter = WorkspaceFixture(1)
        adapter.rows[0][5:7] = ["project-a", None]
        projects = self.call(ThingsService(adapter), "things_list_collections",
                             {"kind": "project", "page_size": 1, "include_open_counts": True})
        self.assertEqual([p["open_task_count"] for p in projects["collections"]], [1, 0])
        self.assertEqual(projects["open_counts"]["candidate_tasks"], 1)
        self.assertEqual(projects["pages_read"], 2)
        service = ThingsService(TagUsageFixture(5))
        request = {"tag_id": "tag-a", "scope": SCOPE, "include_items": True, "page_size": 2}
        usage = self.call(service, "things_tag_usage", request)
        self.assertEqual(usage["items"], [{"id": f"task-{i:04}", "status": "open"} for i in range(5)])
        self.assertEqual(usage["count"], 5)
        self.assertEqual(usage["pages_read"], 3)
        self.assertFalse(usage["coverage"]["global_complete"])
        self.assertEqual(usage["observations"]["returned_items"], 5)
        self.assertEqual(usage["observations"]["matching_by_status"]["open"], 5)
        summary = self.call(service, "things_tag_usage", request, summary=True)
        self.assertEqual(summary["observations"], usage["observations"])
        self.assertEqual(summary["pages_read"], 3)
        for private in ("tag-a", "Direct", "task-"):
            self.assertNotIn(private, json.dumps(summary))

    def test_rejected_inputs_never_open_a_service_or_dispatch_a_write(self):
        reads = {"things_query_tasks", "things_list_collections", "things_tag_usage"}
        for tool in set(METHODS) - reads:
            with self.subTest(tool=tool):
                body = self.call(None, tool, {"execution": "execute"}, status=1)
                self.assertEqual(body["error"]["code"], "INVALID_INPUT")
        for args in ([], {"cursor": None}, {"cursor": "PRIVATE"}):
            body = self.call(None, "things_query_tasks", args, summary=True, status=1)
            self.assertEqual(body["error"]["code"], "INVALID_INPUT")
            self.assertNotIn("message", body["error"])
        body = self.call(None, "things_tag_usage", {"scope": SCOPE, "tag_id": "tag-a"}, status=1)
        self.assertEqual(body["error"]["code"], "INVALID_INPUT")

    def test_changed_scope_fails_without_emitting_a_first_page_or_retrying(self):
        class Changed(WorkspaceFixture):
            def workspace_scan(self, request):
                if self.scan_calls:
                    self.rows[0][1] = "Changed"
                return super().workspace_scan(request)

        for summary in (False, True):
            service = ThingsService(Changed(3))
            body = self.call(service, "things_query_tasks", {"scope": SCOPE, "page_size": 1},
                             summary=summary, status=1)
            self.assertEqual(set(body), {"error"})
            self.assertEqual(body["error"]["code"], "COLLECTION_CHANGED")
            self.assertNotIn("task-0000", json.dumps(body))
            self.assertEqual(len(service.adapter.scan_calls), 2)
            self.assertEqual(service.workspace._cursors, {})

    def test_aggregate_budget_aborts_and_releases_the_unfinished_walk(self):
        service = ThingsService(WorkspaceFixture(4))
        request = {"scope": SCOPE, "page_size": 1}
        row_bytes = len(json.dumps(service.query_tasks(SCOPE)["tasks"][:1], ensure_ascii=True))
        with patch.object(cli, "MAX_BYTES", row_bytes):
            body = self.call(service, "things_query_tasks", request, status=1)
            self.assertEqual(body["error"]["code"], "SNAPSHOT_LIMIT")
            self.assertEqual(service.workspace._cursors, {})
            summary = self.call(service, "things_query_tasks", request, summary=True)
            self.assertEqual(summary["count"], 4)

    def test_inconsistent_continuations_fail_closed(self):
        first = {"tasks": [{"id": "PRIVATE"}], "page_size": 1, "count": 1, "matched_count": 3,
                 "scanned_count": 3, "has_more": True, "next_cursor": "one", "truncated": False}
        second = {**first, "tasks": [{"id": "another"}], "next_cursor": "two"}
        for change in ({"next_cursor": "one"}, {"tasks": first["tasks"]}, {"has_more": False},
                       {"matched_count": 2}, {"truncated": True}, {"tasks": [], "count": 0}):
            with patch.object(cli, "dispatch", side_effect=[(dict(first), False), ({**second, **change}, False)]):
                body = self.call(Mock(), "things_query_tasks", {"scope": SCOPE, "page_size": 1}, status=1)
            self.assertEqual(body["error"]["code"], "INVALID_RESPONSE")
            self.assertNotIn("PRIVATE", json.dumps(body))
