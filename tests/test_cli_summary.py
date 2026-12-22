"""CLI summaries expose counters and outcomes, even for nested or evolving results."""

from contextlib import redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch

from things3_everywhere import cli
from things3_everywhere.service import ThingsService
from things3_everywhere.tools import METHODS
from workspace_fixture import WorkspaceFixture


class SummaryTests(unittest.TestCase):
    def test_scoped_query_and_collection_pages_through_cli(self):
        service = ThingsService(WorkspaceFixture(2))
        for tool, request in (
            ("things_query_tasks", {"scope": {"kind": "area", "id": "area-a"}, "include_notes": True}),
            ("things_list_collections", {"kind": "project"}),
        ):
            with self.subTest(tool=tool):
                with (patch.object(cli, "live_service", return_value=service),
                      patch("sys.argv", ["things", "call", tool, "--summary"]),
                      patch("sys.stdin", StringIO(json.dumps({**request, "page_size": 1}))),
                      redirect_stdout(StringIO()) as output, self.assertRaises(SystemExit) as status):
                    cli.main()
                self.assertEqual(status.exception.code, 0, output.getvalue())
                body = json.loads(output.getvalue())
                self.assertEqual(body, {"page_size": 1, "count": 1, "has_more": True,
                                        "matched_count": 2, "scanned_count": 2})

    def test_all_tool_shapes_exclude_private_fields_even_if_the_response_grows(self):
        private = {"id": "PRIVATE-ID", "title": "PRIVATE-TITLE", "notes": "PRIVATE-NOTES"}
        page = {"tasks": [private], "count": 1, "limit": 10, "has_more": False}
        preview = {"outcome": "preview", "expected_properties": private, "fields": private}
        cases = {
            "things_server_info": {"writes_enabled": False, "instance_id": "PRIVATE"},
            "things_today": page, "things_inbox": page, "things_search": page,
            "things_get_task": {"task": private, "parent_context": private},
            "things_get_tasks": {"results": [private], "requested_count": 1, "found_count": 1,
                                 "consistency": "bounded_non_atomic"},
            "things_query_tasks": {"tasks": [private], "count": 1, "page_size": 10, "has_more": False},
            "things_get_collection": {"collection": private},
            "things_list_collections": {"collections": [private], "count": 1, "next_cursor": "PRIVATE"},
            "things_tag_usage": {"tag_semantics": "observed_native_tag_set", "tag": private, "items": [private],
                                 "observations": {"matching_tasks": 1, "extra": private}, "coverage": {"extra": private},
                                 "notes_state": "not_accessed", "consistency": "bounded_non_atomic"},
            "things_get_selected_tasks": {"ui_dependent": True, "tasks": [private], "count": 1,
                                          "selection_state": "selected", "notes_state": "requested",
                                          "consistency": "bounded_non_atomic"},
            "things_show_item": {"target": private, "outcome": "shown", "mutated": False,
                                 "ui_action_attempted": True, "retry_safe": False},
            "things_prepare_manual_change": {"outcome": "prepared", "current": private, "proposed": private},
            "things_reveal_manual_change": {"outcome": "revealed", "session_id": "PRIVATE"},
            "things_verify_manual_change": {"outcome": "verified", "destination": private},
            "things_create_task": preview,
            "things_create_task_approved": {"error": {"code": "APPROVAL_UNAVAILABLE", "id": "PRIVATE",
                                                       "details": private}},
            "things_create_tasks": {"items": [{"normalized_request": private, "receipt": private}],
                                    "outcome": "stopped", "requested_count": 2, "verified_count": 1},
            "things_create_project": {"outcome": "verified", "project": private},
            "things_create_area": {"outcome": "verified", "area": private},
            "things_create_tag": {"outcome": "verified", "tag": private},
            "things_update_task": preview, "things_complete_task": preview,
            "things_update_project": preview, "things_update_area": preview, "things_update_tag": preview,
            "things_create_task_under_heading": preview,
            "things_create_project_with_headings": {"outcome": "verified", "project": private, "headings": [private],
                                                    "tasks": 1},
            "things_delete_task": {"outcome": "verified", "deleted": private},
            "things_delete_project": {"outcome": "verified", "deleted": private},
            "things_restore_task": {"outcome": "verified", "restored": private},
            "things_restore_project": {"outcome": "verified", "restored": private},
            "things_get_checklist": {"id": "PRIVATE-ID", "count": 1, "items": [private]},
            "things_get_headings": {"project_id": "PRIVATE-ID", "count": 1, "headings": [private]},
            "things_permissions": {"permissions": private, "outcome": "granted"},
        }
        self.assertEqual(set(cases), set(METHODS))
        for name, result in cases.items():
            with self.subTest(name=name):
                summary = cli.summarize({**result, "future_field": private})
                self.assertTrue(summary)
                self.assertNotIn("PRIVATE", json.dumps(summary))
        self.assertEqual(cli.summarize(cases["things_create_tasks"]),
                         {"outcome": "stopped", "requested_count": 2, "verified_count": 1})
        self.assertEqual(cli.summarize({"unknown": private}), {})
        self.assertEqual(cli.summarize({"task": private, "outcome": private}), {"count": 1, "outcome": "read"})
